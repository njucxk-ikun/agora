import asyncio
import pytest
from backend.routing import narrow_plan
from .test_core import create, spec


def test_narrow_plan():
    t = dict(route="auto", demo=False, workers=["deepseek", "kimi"])
    assert narrow_plan(t, "ROUTE=kimi\n只需核实材料") == "只需核实材料"
    assert t["workers"] == ["kimi"]
    narrow_plan(t, "ROUTE=deepseek\n不得扩大")
    assert t["workers"] == ["kimi"]
    t["route"] = "kimi"
    narrow_plan(t, "ROUTE=none\n保持显式选择")
    assert t["workers"] == ["kimi"]


def test_no_worker_still_requires_final(tmp_path):
    async def run():
        e = create(tmp_path)
        original = e.providers.call

        async def fewer(provider, role, *args):
            text, model, u = await original(provider, role, *args)
            if role == "plan":
                text = "ROUTE=none\n自行验收"
            return text, model, u

        e.providers.call = fewer
        t = e.start(spec(e, policy="deep", confirm=True))
        await e.jobs[t["id"]]
        assert [s["role"] for s in t["steps"]] == ["plan", "final"]
        assert t["workers"] == [] and t["status"] == "done"

    asyncio.run(run())


def test_credential_guard(tmp_path):
    e = create(tmp_path)
    for demo in (True, False):
        s = spec(e, demo=demo)
        s.question = "fake"
        with pytest.raises(ValueError):
            e.start(s)
    assert e.store.all() == []
