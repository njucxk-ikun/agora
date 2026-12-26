from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse, Response
from urllib.parse import quote
from .mission_contracts import DashboardAction
from . import mission_views
from fastapi.staticfiles import StaticFiles
from .contracts import Project, Task, Settings, Credential
from .engine import Engine
from .store import ROOT, Store, now
from .instance import BridgeFile, exclusive
from .service import Service
from .workspace import clean
from .default_workspace import ensure as ensure_workspace
from secrets import token_urlsafe, compare_digest
from .catalog import TOOLS, Bind, Root, Adoption, Brief, AllowWeb

VERSION = "1.2.1"


def create_app(path=None, port=8756):
    engine = Engine(Store(path or ROOT / "data/agora.sqlite"))
    token_path = engine.store.path.parent / f"bridge-{port}.token"
    service = Service(engine)
    token = token_urlsafe(36)
    bridge = BridgeFile(token_path, token)

    @asynccontextmanager
    async def lifespan(app):
        # Also protect embedded ASGI instances that did not use run.py.
        with exclusive(token_path.with_suffix(".lock")):
            bridge.publish()
            watcher = asyncio.create_task(bridge.watch(engine))
            try:
                yield
            finally:
                tasks = [
                    watcher,
                    *engine.jobs.values(),
                    *engine.asides.values(),
                    *service.runtime.jobs.values(),
                ]
                for job in tasks:
                    job.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                bridge.cleanup()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine
    app.state.service = service

    @app.middleware("http")
    async def local_only(req: Request, call_next):
        host = req.headers.get("host", "")
        origin = req.headers.get("origin")
        if req.url.path.startswith("/api/bridge/") and not compare_digest(
            req.headers.get("authorization", "").encode(),
            f"Bearer {app.state.bridge_token}".encode(),
        ):
            return JSONResponse({"detail": "MCP 本地验证失败。"}, 403)
        if (
            host.split(":")[0] != "127.0.0.1"
            or (origin and origin != f"http://{host}")
            or req.headers.get("sec-fetch-site") == "cross-site"
            or (req.method != "GET" and req.headers.get("x-agora") != "1")
        ):
            return JSONResponse({"detail": "仅允许本机同源请求"}, 403)
        size = req.headers.get("content-length", "0")
        if not size.isdecimal() or len(size) > 9 or int(size) > 512000:
            return JSONResponse({"detail": "请求过长"}, 413)
        response = await call_next(req)
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; img-src 'self' data:; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse({"detail": "输入无效，请检查长度、模型和预算设置。"}, 422)

    @app.exception_handler(ValueError)
    async def rejected(req, exc):
        return JSONResponse({"detail": str(exc)}, 400)

    @app.get("/api/state")
    async def state():
        return dict(
            projects=engine.store.projects(),
            tasks=sorted(
                engine.tasks.values(), key=lambda t: t["created"], reverse=True
            ),
            settings=engine.cfg,
            missions=mission_views.listing(service.runtime),
            status=engine.providers.status(),
            rev=engine.rev,
            version=VERSION,
            bridge_status=bridge.status(),
            bridge_last=bridge.last,
        )

    @app.get("/api/events")
    async def events(request: Request):
        async def stream():
            last = -1
            ping = 0
            while not await request.is_disconnected():
                if last != engine.rev:
                    last = engine.rev
                    yield f"data: {last}\n\n"
                elif ping % 40 == 0:
                    yield ": ping\n\n"
                ping += 1
                await asyncio.sleep(0.35)

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.post("/api/projects")
    async def project(spec: Project):
        key = engine.store.project(clean(spec.name, engine.providers))
        engine.rev += 1
        return {"id": key}

    @app.post("/api/tasks")
    async def start(spec: Task):
        return {"id": engine.start(spec)["id"]}

    @app.get("/api/bridge/health")
    async def bridge_health():
        # The normal bearer middleware applies. This probe creates no activity.
        return dict(ready=bridge.status() == "ready")

    @app.post("/api/bridge/{name}")
    async def bridge_call(name: str, request: Request):
        if name not in TOOLS:
            raise HTTPException(404, "未找到此工具")
        result = await service.call(name, await request.json())
        bridge.last = now()
        engine.rev += 1
        return result

    @app.get("/api/diagnostics")
    async def diagnostics():
        return dict(
            tools=list(TOOLS),
            active=len(engine.jobs) + len(service.runtime.jobs) + len(engine.asides),
            last=bridge.last,
            bridge_status=bridge.status(),
            bridge_repairs=bridge.repairs,
            version=VERSION,
            service="loopback",
        )

    @app.get("/api/memory/{project}")
    async def memory(project: str, query: str = ""):
        return await service.call("memory_get", {"project": project, "query": query})

    @app.get("/api/workspace/{project}")
    async def workspace_info(project: str):
        return await service.call("workspace_get", {"project": project, "ensure": True})

    @app.get("/api/missions/{project}/{mid}")
    async def mission(project: str, mid: str, before: int | None = None):
        rt = service.runtime
        return mission_views.detail(rt, rt.get(project, mid), 50, before, full=True)

    @app.post("/api/missions/control")
    async def manage(spec: DashboardAction):
        return mission_views.overview(service.runtime.control(spec))

    @app.get("/api/missions/{project}/{mid}/files/{aid}")
    async def download(project: str, mid: str, aid: str):
        rt = service.runtime
        meta, text = rt.ledger.read(rt.get(project, mid), aid)
        name = quote(meta["name"], safe="")
        return Response(
            text.encode(),
            media_type="application/octet-stream",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"},
        )

    @app.get("/api/activity/{project}")
    async def activity(project: str, offset: int = 0):
        service.archive.project(project)
        return service.archive.history(project, max(0, min(offset, 100000)))

    @app.get("/api/dashboard/{project}")
    async def dashboard(project: str, offset: int = 0):
        service.archive.project(project)
        return service.dashboard(project, max(0, min(offset, 100000)))

    @app.post("/api/dashboard/bind")
    async def bind_workspace(spec: Bind):
        key = service.archive.bind(spec.project, clean(spec.path, engine.providers))
        engine.rev += 1
        return dict(id=key)

    @app.post("/api/dashboard/revoke")
    async def revoke_workspace(spec: Root):
        service.archive.revoke(spec.project, spec.root)
        engine.rev += 1
        return {"ok": True}

    @app.post("/api/dashboard/brief")
    async def save_brief(spec: Brief):
        service.archive.brief(spec.project, clean(spec.text, engine.providers))
        engine.rev += 1
        return {"ok": True}

    @app.post("/api/dashboard/allow-web")
    async def allow_web(spec: AllowWeb):
        service.archive.set_web_allowance(spec.project, spec.calls)
        engine.rev += 1
        return {"remaining": spec.calls}

    @app.post("/api/dashboard/adopt")
    async def adopt(spec: Adoption):
        item = engine.tasks.get(spec.task)
        if not item or item["project"] != spec.project:
            raise HTTPException(404, "任务不存在")
        engine.adopt(item, spec.note)
        return {"ok": True}

    @app.post("/api/tasks/{key}/{action}")
    async def control(key: str, action: str):
        if key not in engine.tasks:
            raise HTTPException(404, "未找到该任务")
        engine.control(engine.tasks[key], action)
        return {"id": key}

    @app.post("/api/settings")
    async def settings(spec: Settings):
        engine.cfg = spec.model_dump()
        engine.store.configure(engine.cfg)
        if spec.default_workspace:
            service.default_workspace = ensure_workspace(spec.default_workspace)
        engine.rev += 1
        return {"ok": True}

    @app.post("/api/credential")
    async def credentials(spec: Credential):
        engine.providers.session[spec.provider] = spec.value
        engine.rev += 1
        return {"ok": True}

    app.state.bridge_token = token
    dist = ROOT / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    return app
