"""A single event loop owns state. Persist every transition before the next await."""

import asyncio
import random
import json
from .archive import Archive
from .catalog import Read
from .routing import RULE, SKILLS
from .workspace import clean, search, read

from .contracts import Settings
from .providers import Providers, ServiceError
from .routing import route, prompts, IDLE, narrow_plan
from .store import now, uid

ACTIVE = {"running", "planning", "checking", "pausing"}
END = {"done", "cancelled"}


class Engine:
    def __init__(self, store, providers=None):
        self.store = store
        self.archive = Archive(store)
        self.providers = providers or Providers()
        self.cfg = Settings(**store.settings()).model_dump()
        self.jobs, self.asides = {}, {}
        self.rev = 0
        self.tasks = {t["id"]: t for t in store.all()}
        for t in self.tasks.values():
            changed = False
            if t["status"] in ACTIVE:
                t.update(status="paused", error="进程中断。恢复前请检查服务端用量。")
                changed = True
            for s in t["steps"]:
                if s["state"] == "running":
                    s.update(state="interrupted", end=now())
                    changed = True
            if changed:
                self.save(t)

    def save(self, t):
        self.store.save(t)
        self.rev += 1

    def start(self, spec):
        if spec.project not in {p["id"] for p in self.store.projects()}:
            raise ValueError("项目不存在")
        t = spec.model_dump()
        available = self.providers.status()
        clean(spec.model_dump_json(), self.providers)
        workers, reason = route(
            t, {"deepseek": True, "kimi": True} if spec.demo else available
        )
        if workers and len(workers) + 2 > self.cfg["limit"]:
            raise ValueError("委派预算不足。请为规划、执行和验收保留足够次数。")
        if not spec.demo and not all(available[k] for k in ["codex", *workers]):
            raise ValueError("提供方尚未配置，请先打开模型设置。")
        t.update(
            id=uid(),
            status="planning",
            created=now(),
            workers=workers,
            reason=reason,
            steps=[],
            approved=not spec.confirm,
            error="",
            events=[],
            cfg=self.cfg.copy(),
        )
        self.tasks[t["id"]] = t
        self.save(t)
        self.launch(t)
        return t

    def dispatch(self, spec):
        # The existing Codex conversation owns planning and review. Never spawn another CLI.
        clean(spec.model_dump_json(), self.providers)
        for t in self.tasks.values():
            if t["project"] == spec.project and t.get("request_id") == spec.request_id:
                if t["dispatch"] != spec.model_dump():
                    raise ValueError("该请求 ID 已用于不同的委派。")
                return t
        self.archive.project(spec.project)
        if not self.providers.key(spec.worker):
            raise ValueError("所选执行者未配置。")
        if sum(t["status"] in ACTIVE | {"confirm"} for t in self.tasks.values()) >= 4:
            raise ValueError("请先处理现有任务，再发起委派。")
        materials = []
        for key in dict.fromkeys(spec.sources):
            evidence = self.archive.source(spec.project, key)
            materials.append(
                dict(
                    name=key
                    + " · "
                    + evidence["title"][:90]
                    + (
                        (" · " + evidence["locator"]) if evidence.get("locator") else ""
                    ),
                    text=evidence["excerpt"],
                )
            )
        clean(json.dumps(materials, ensure_ascii=False), self.providers)
        confirm = spec.confirm or self.cfg["require_approval"]
        t = dict(
            id=uid(),
            project=spec.project,
            created=now(),
            status="confirm" if confirm else "running",
            dispatch=spec.model_dump(),
            request_id=spec.request_id,
            question=spec.goal,
            materials=materials,
            skill=spec.skill,
            route=spec.worker,
            workers=[spec.worker],
            reason=spec.reason,
            cfg=dict(self.cfg, max_tokens=spec.max_tokens),
            demo=False,
            policy="balanced",
            approved=not confirm,
            confirm=confirm,
            steps=[],
            events=[],
            error="",
        )
        self.tasks[t["id"]] = t
        self.save(t)
        if not confirm:
            self.launch(t)
        return t

    def adopt(self, t, note):
        for s in t["steps"]:
            if (
                s["id"] == note
                and s["role"] == "idle"
                and s["state"] == "done"
                and s["text"]
            ):
                s["adopted"] = True
                self.save(t)
                return
        raise ValueError("此评论不可采纳。")

    def launch(self, t):
        key = t["id"]
        t.update(status="running", error="")
        self.save(t)
        self.jobs[key] = asyncio.create_task(self.run(t))
        self.jobs[key].add_done_callback(
            lambda j: self.jobs.pop(key, None) if self.jobs.get(key) is j else None
        )

    def control(self, t, action):
        key = t["id"]
        state = t["status"]
        if action == "cancel" and state not in END:
            t["status"] = "cancelled"
            for jobs in (self.jobs, self.asides):
                if key in jobs:
                    jobs[key].cancel()
        elif action == "pause" and state in ACTIVE and state != "pausing":
            t["status"] = "pausing"
        elif (action, state) in [
            ("approve", "confirm"),
            ("resume", "paused"),
            ("retry", "failed"),
        ]:
            if key in self.jobs and not self.jobs[key].done():
                raise ValueError("上一阶段仍在收尾，请稍后再试。")
            if t.get("dispatch"):
                for source in t["dispatch"]["sources"]:
                    self.archive.source(t["project"], source)
            if action == "approve":
                t["approved"] = True
            if action in ("resume", "retry"):
                t["cfg"]["limit"] = self.cfg["limit"]
                for field in ("deepseek", "kimi"):
                    t["cfg"][field] = self.cfg[field]
            self.launch(t)
            return
        else:
            raise ValueError("当前状态无法执行该操作")
        self.save(t)

    @staticmethod
    def results(t):
        return {
            s["role"]: s["text"]
            for s in t["steps"]
            if s["state"] == "done" and s["role"] != "idle"
        }

    async def invoke(self, t, role, sys, msg):
        cfg = t["cfg"]
        who = (
            cfg["observer"]
            if role == "idle"
            else role
            if role in ("kimi", "deepseek")
            else "codex"
        )
        step = dict(
            id=uid(),
            role=role,
            provider=who,
            start=now(),
            state="running",
            text="",
            tokens={},
            model="本地演示" if t["demo"] else cfg.get(who, "Codex CLI"),
        )
        t["steps"].append(step)
        self.save(t)
        try:
            body, model, tokens = await self.providers.call(
                who, role, sys, msg, cfg, t["demo"]
            )
            clean(body, self.providers)
            clean(model, self.providers)
            rate = cfg["rates"].get(who)
            if tokens and rate:
                step["cost"] = round(
                    (tokens["input"] * rate[0] + tokens["output"] * rate[1])
                    / 1_000_000,
                    6,
                )
            if role == "plan":
                body = narrow_plan(t, body)
            if role == "idle" and "沉默" in body[:5]:
                body = ""
            step.update(text=body, model=model, tokens=tokens, state="done")
        except asyncio.CancelledError:
            step.update(state="interrupted")
            raise
        except ServiceError as exc:
            step.update(state="failed", error=str(exc))
        except asyncio.TimeoutError:
            step.update(state="failed", error="请求超时，请核对用量再重试。")
        except Exception:
            step.update(state="failed", error="本地调用异常，请检查配置。")
        finally:
            step["end"] = now()
            self.save(t)

    def wander(self, t, event):
        cfg = t["cfg"]
        if event in t["events"] or cfg["observer"] == "off":
            return
        t["events"].append(event)
        key = t["id"]
        used = sum(1 for s in t["steps"] if s["role"] == "idle")
        if used >= cfg["idle_limit"] or (
            key in self.asides and not self.asides[key].done()
        ):
            return
        if not t["demo"] and (
            random.random() * 100 >= cfg["chance"]
            or not self.providers.key(cfg["observer"])
        ):
            return
        if t["demo"] and (used or cfg["chance"] == 0):
            return
        # Many visits read no task data at all. Never forward another private comment.
        msg = random.choice(
            [
                "随便坐坐。",
                "阳光不错。",
                t["question"][:350],
                (list(self.results(t).values()) or ["发会儿呆。"])[-1][:500],
            ]
        )
        self.asides[key] = asyncio.create_task(self.observe(t, msg))

    async def observe(self, t, msg):
        # Local sampling can pick any explicitly granted research root, or no material.
        if not t["demo"] and random.random() < 0.2:
            try:
                root = random.choice(self.archive.roots())
                paths = (await asyncio.to_thread(search, root, "", 0))["files"]
                spec = Read(
                    project=root["project"],
                    root=root["id"],
                    path=random.choice(paths),
                    count=5,
                )
                fragment = await asyncio.to_thread(read, root, spec, self.providers)
                self.archive.root(root["project"], root["id"])
                msg = "路过的一小段材料（可忽略）：" + fragment["excerpt"][:300]
            except (ValueError, OSError, IndexError):
                msg = "随便坐坐。"
        await self.invoke(t, "idle", IDLE, msg[:500])

    async def run(self, t):
        try:
            await self.pipeline(t)
        except asyncio.CancelledError:
            if t["status"] != "cancelled":
                t["status"] = "paused"
            self.save(t)
            raise
        except Exception:
            t.update(status="failed", error="本地编排中断，已保留完成的步骤。")
            self.save(t)

    async def delegated(self, t):
        spec = t["dispatch"]
        worker = spec["worker"]
        if worker in self.results(t):
            t["status"] = "done"
        elif not t["approved"]:
            t["status"] = "confirm"
        elif t["status"] == "pausing":
            t["status"] = "paused"
        elif sum(s["role"] != "idle" for s in t["steps"]) >= t["cfg"]["limit"]:
            t.update(status="paused", error="已达到调用上限，请先检查费用和预算。")
        else:
            for source in spec["sources"]:
                self.archive.source(t["project"], source)
            prompt = json.dumps(
                {
                    "目标": spec["goal"],
                    "验收": spec["acceptance"],
                    "摘录": t["materials"],
                },
                ensure_ascii=False,
            )
            clean(prompt, self.providers)
            self.wander(t, "start")
            system = (
                RULE
                + " 按目标与验收标准交付短报告，标明局限和证据强度。"
                + SKILLS[spec["skill"]].output
                + " 使用提供的来源 ID 替代材料序号，不编造引用。"
            )
            await self.invoke(t, worker, system, prompt)
            if t["status"] == "pausing":
                t.update(
                    status="paused", error="已完成当前调用。继续前请核对本次用量。"
                )
            elif worker in self.results(t):
                t["status"] = "done"
                self.wander(t, "finish")
            else:
                failed = next(s for s in reversed(t["steps"]) if s["role"] == worker)
                t.update(status="failed", error=failed.get("error", "调用失败"))
        self.save(t)

    async def pipeline(self, t):
        if t.get("dispatch"):
            return await self.delegated(t)
        groups = (
            [["plan"], t["workers"], ["final"]]
            if t["workers"]
            else (
                [["plan"], [], ["final"]] if "plan" in self.results(t) else [["solo"]]
            )
        )
        self.wander(t, "start")
        for index, group in enumerate(groups):
            done = self.results(t)
            missing = [role for role in group if role not in done]
            if not missing:
                continue
            if t["status"] == "pausing":
                t["status"] = "paused"
                self.save(t)
                return
            if index == 1 and not t["approved"]:
                t["status"] = "confirm"
                self.save(t)
                return
            used = sum(s["role"] != "idle" for s in t["steps"])
            remaining = sum(role not in done for g in groups[index:] for role in g)
            if used + remaining > t["cfg"]["limit"]:
                t.update(
                    status="paused",
                    error="剩余调用次数不足，请在设置中提高上限后再继续。",
                )
                self.save(t)
                return
            t["status"] = {"plan": "planning", "final": "checking"}.get(
                missing[0], "running"
            )
            self.save(t)
            await asyncio.gather(
                *(self.invoke(t, r, *prompts(t, r, done)) for r in missing)
            )
            if t["status"] == "cancelled":
                return
            if any(r not in self.results(t) for r in missing):
                s = next(
                    s
                    for s in reversed(t["steps"])
                    if s["role"] in missing and s["state"] == "failed"
                )
                t.update(status="failed", error=s.get("error", "调用失败"))
                self.save(t)
                return
            self.wander(t, group[0])
        t["status"] = "done"
        self.save(t)
