import asyncio
import json
import os
import tempfile
import subprocess
import threading
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uvicorn
from backend.app import create_app

with tempfile.TemporaryDirectory() as d:
    root = Path(d) / "literature"
    root.mkdir()
    (root / "study.txt").write_text(
        "Fictional interview. Managers coordinate through weekly meetings.",
        encoding="utf-8",
    )
    app = create_app(Path(d) / "ui.sqlite", port=8767)

    from backend.catalog import Dispatch

    engine = app.state.engine
    engine.providers.session["deepseek"] = "offline-stand-in"
    project = engine.store.projects()[0]["id"]
    engine.cfg["observer"] = "off"
    source = engine.archive.record(
        project,
        dict(
            title="虚构访谈",
            kind="text",
            locator="L1–L1",
            excerpt="虚构经理下属人数由5人增加到7人",
        ),
    )
    engine.dispatch(
        Dispatch(
            project=project,
            worker="deepseek",
            request_id="browser-approval",
            goal="复核访谈中的混淆变量",
            reason="独立核查",
            acceptance="标记反例",
            sources=[source["id"]],
            confirm=True,
        )
    )
    engine.cfg["observer"] = "deepseek"

    async def offline(provider, role, sys, msg, cfg, demo):
        if not demo:
            assert provider == "deepseek" and role == "deepseek"
            assert "虚构经理" in msg
            return "同期扩招是另一种解释", "fixture", {"input": 88, "output": 9}
        from backend.providers import Providers

        return await Providers().call(provider, role, sys, msg, cfg, True)

    app.state.engine.providers.call = offline

    async def mission_turn(provider, model, payload, limit):
        feedback = json.loads(payload["messages"][1]["content"])["contract"]["feedback"]
        if feedback == "请补充年份":
            return dict(
                tokens=dict(input_tokens=100, output_tokens=10),
                error="",
                actions=[dict(name="ask", args=dict(question="请指定年份"))],
            )
        if feedback == "2024":
            return dict(
                tokens=dict(input_tokens=100, output_tokens=10),
                error="",
                actions=[dict(name="ask", args=dict(question="请指定地区"))],
            )
        if feedback == "西部":
            assert json.loads(payload["messages"][1]["content"])["contract"][
                "clarifications"
            ] == [
                dict(question="请指定年份", answer="2024"),
                dict(question="请指定地区", answer="西部"),
            ]
            return dict(
                tokens=dict(input_tokens=100, output_tokens=20),
                error="",
                actions=[
                    dict(
                        name="finish",
                        args=dict(content="已按要求补充 2024 年数据说明。"),
                    )
                ],
            )
        return {
            "tokens": {"input_tokens": 110, "output_tokens": 70},
            "error": "",
            "actions": [
                {
                    "name": "submit",
                    "args": {
                        "summary": "A second cause is plausible.",
                        "method_summary": [
                            "Compare adoption timing with staffing changes."
                        ],
                        "findings": ["Hiring can precede tool adoption."],
                        "counterpoints": [
                            "Adoption may still reduce coordination cost."
                        ],
                        "uncertainties": ["No real company data were supplied."],
                        "sources": [],
                        "acceptance": [
                            {"criterion": "identify alternative cause", "state": "pass"}
                        ],
                        "files": [
                            {
                                "name": "report.md",
                                "content": "A fictional test report with an alternative cause.",
                            }
                        ],
                    },
                }
            ],
        }

    app.state.engine.providers.turn = mission_turn

    async def seed_mission():
        service = app.state.service
        partial = await service.call(
            "mission_start",
            dict(
                project=project,
                request_id="partial-cancel",
                goal="部分取消示例",
                acceptance=["identify alternative cause"],
                confirm=True,
                packages=[
                    dict(worker="deepseek", goal=goal) for goal in ("分析", "复核")
                ],
            ),
        )
        key = dict(project=project, mission_id=partial["mission_id"])
        await service.call(
            "mission_control",
            dict(key, action="approve", run_id=partial["packages"][0]["run_id"]),
        )
        await asyncio.gather(*service.runtime.jobs.values())
        await service.call("mission_control", dict(key, action="cancel"))
        await asyncio.sleep(0.01)
        await app.state.service.call(
            "mission_start",
            {
                "project": project,
                "request_id": "browser-mission",
                "goal": (
                    "Synthetic mission UI verification task "
                    + "为客户关系管理课程寻找一个公开可核查、规模适中的真实客户服务案例。整理事件经过、关键客户接触点、企业回应、客户关系管理问题、可行改进方向，并提供原始链接与事实边界。"
                    * 8
                    + "LongUnbrokenTitle" * 30
                ),
                "acceptance": ["identify alternative cause"],
                "packages": [
                    {
                        "worker": "deepseek",
                        "goal": "Check whether hiring could precede AI adoption. "
                        + "LongUnbrokenPackageGoal" * 30,
                    }
                ],
            },
        )
        await asyncio.gather(*app.state.service.runtime.jobs.values())

    asyncio.run(seed_mission())
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=8767, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(80):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started
        Path(".work").mkdir(exist_ok=True)
        env = os.environ.copy()
        env["AGORA_TEST_ROOT"] = str(root)
        subprocess.run(["node", "frontend/browser-test.mjs"], check=True, env=env)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
