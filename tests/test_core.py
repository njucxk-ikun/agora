import asyncio
import pytest
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.contracts import Task
from backend.engine import Engine
from backend.providers import ServiceError
from backend.store import Store
from backend.routing import route


class Mock:
    def __init__(self):
        self.seen = []
        self.fail = False

    def status(self):
        return {"codex": True, "deepseek": True, "kimi": True}

    def key(self, k):
        return "fake"

    async def call(self, provider, role, sys, msg, cfg, demo):
        self.seen.append((role, msg))
        await asyncio.sleep(0.018)
        if self.fail and role == "kimi":
            raise ServiceError("simulated outage")
        return (
            "private-text" if role == "idle" else "output-" + role,
            provider,
            {"input": 40, "output": 3},
        )


def create(path):
    engine = Engine(Store(path / "sandbox.db"), Mock())
    engine.cfg["chance"] = 0
    return engine


def spec(e, **kwargs):
    return Task(
        project=e.store.projects()[0]["id"], question="研究问题：如何评价？", **kwargs
    )


def test_partial_retry_and_isolation(tmp_path):
    async def run():
        e = create(tmp_path)
        e.providers.fail = True
        t = e.start(spec(e, route="both"))
        await e.jobs[t["id"]]
        assert t["status"] == "failed"
        e.providers.fail = False
        e.control(t, "retry")
        await e.jobs[t["id"]]
        assert t["status"] == "done"
        assert [x[0] for x in e.providers.seen] == [
            "plan",
            "deepseek",
            "kimi",
            "kimi",
            "final",
        ]
        assert "output-deepseek" not in e.providers.seen[2][1]
        assert "output-deepseek" in e.providers.seen[-1][1]
        assert create(tmp_path).tasks[t["id"]]["status"] == "done"

    asyncio.run(run())


def test_idle_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.engine.random.random", lambda: 0)

    async def run():
        e = create(tmp_path)
        e.cfg.update(chance=9, idle_limit=2)
        t = e.start(spec(e, route="both"))
        await e.jobs[t["id"]]
        await e.asides[t["id"]]
        assert sum(r == "idle" for r, _ in e.providers.seen) == 2
        assert "private-text" not in str(e.providers.seen)
        assert t["status"] == "done"

    asyncio.run(run())


def test_confirm_and_budget(tmp_path):
    async def run():
        e = create(tmp_path)
        e.cfg["limit"] = 3
        with pytest.raises(ValueError):
            e.start(spec(e, route="both"))
        t = e.start(spec(e, route="kimi", confirm=True))
        await e.jobs[t["id"]]
        assert len(t["steps"]) == 1 and t["status"] == "confirm"
        e.providers.fail = True
        e.control(t, "approve")
        await e.jobs[t["id"]]
        assert t["status"] == "failed"
        e.control(t, "retry")
        await e.jobs[t["id"]]
        assert t["status"] == "paused" and len(t["steps"]) == 2
        e.cfg["limit"] = 4
        e.providers.fail = False
        e.control(t, "resume")
        await e.jobs[t["id"]]
        assert t["status"] == "done"

    asyncio.run(run())


def test_pause_cancel_recover(tmp_path):
    async def run():
        e = create(tmp_path)
        t = e.start(spec(e, route="both"))
        await asyncio.sleep(0.005)
        e.control(t, "pause")
        await e.jobs[t["id"]]
        assert t["status"] == "paused"
        e.control(t, "resume")
        await asyncio.sleep(0.005)
        assert create(tmp_path).tasks[t["id"]]["status"] == "paused"
        e.control(t, "cancel")
        await asyncio.gather(e.jobs[t["id"]], return_exceptions=True)
        assert t["status"] == "cancelled"
        assert all(s["state"] != "running" for s in t["steps"])

    asyncio.run(run())


def test_api_is_local_and_no_key_in_response(tmp_path):
    app = create_app(tmp_path / "web.db")
    with TestClient(app, base_url="http://127.0.0.1:8756") as client:
        assert (
            client.get("/api/state", headers={"host": "other.com"}).status_code == 403
        )
        assert client.post("/api/projects", json={"name": "x"}).status_code == 403
        assert (
            client.get(
                "/api/state", headers={"origin": "https://external.com"}
            ).status_code
            == 403
        )
        header = {"x-agora": "1"}
        sample = "fake-credential-123"
        assert (
            sample
            not in client.post(
                "/api/credential", headers=header, json={"value": sample}
            ).text
        )
        client.post(
            "/api/credential",
            headers=header,
            json={"value": sample, "provider": "kimi"},
        )
        assert sample not in client.get("/api/state").text
        key = client.post("/api/projects", headers=header, json={"name": "A"}).json()[
            "id"
        ]
        assert any(p["id"] == key for p in client.get("/api/state").json()["projects"])


def test_auto_rules(tmp_path):
    e = create(tmp_path)
    for policy, number in [("economy", 0), ("balanced", 1), ("deep", 2)]:
        t = spec(e, policy=policy).model_dump()
        assert len(route(t, e.providers.status())[0]) == number
    t["question"] = "hi"
    t["policy"] = "balanced"
    assert route(t, e.providers.status())[0] == []
