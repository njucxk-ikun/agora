import asyncio
import json
from pathlib import Path

from backend.mission_contracts import Package
from backend.providers import (
    Providers,
    ServiceError,
    _codex_failure,
    codex_action_schema,
    codex_turn,
)
from backend.work_order import WorkOrder


def finish_tool():
    return {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Submit a candidate report",
            "parameters": {
                "type": "object",
                "properties": {"content": {"type": "string"}},
                "required": ["content"],
                "additionalProperties": False,
            },
        },
    }


def test_codex_output_schema_carries_only_authorized_actions():
    tool = finish_tool()
    schema = codex_action_schema([tool])
    action = schema["properties"]["actions"]["items"]["anyOf"][0]
    assert action["properties"]["name"]["enum"] == ["finish"]
    assert action["properties"]["args"] == tool["function"]["parameters"]
    assert schema["additionalProperties"] is False


def test_codex_turn_returns_authorized_actions_and_usage(monkeypatch):
    async def fake_codex(prompt, timeout=240):
        assert "不要尝试运行 shell" in prompt
        assert '"actions"' in prompt
        assert '"minItems":1' in prompt
        assert timeout is None
        return (
            json.dumps(
                {"actions": [{"name": "finish", "args": {"content": "Candidate"}}]}
            ),
            "Codex CLI · example.invalid",
            {"input": 47, "output": 18},
        )

    monkeypatch.setattr("backend.providers.codex", fake_codex)

    async def run():
        return await codex_turn(
            {
                "messages": [
                    {"role": "system", "content": "Worker rules"},
                    {"role": "user", "content": "Task and observations"},
                ],
                "tools": [finish_tool()],
            },
            256,
        )

    result = asyncio.run(run())
    assert result["actions"] == [{"name": "finish", "args": {"content": "Candidate"}}]
    assert result["tokens"] == {"input_tokens": 47, "output_tokens": 18}
    assert result["error"] == ""


def test_codex_turn_rejects_unlisted_action(monkeypatch):
    async def fake_codex(prompt, timeout=240):
        return (
            json.dumps({"actions": [{"name": "shell", "args": {"command": "whoami"}}]}),
            "Codex CLI · example.invalid",
            {"input": 30, "output": 5},
        )

    monkeypatch.setattr("backend.providers.codex", fake_codex)

    async def run():
        return await codex_turn(
            {
                "messages": [
                    {"role": "system", "content": "Worker rules"},
                    {"role": "user", "content": "Task"},
                ],
                "tools": [finish_tool()],
            },
            None,
        )

    result = asyncio.run(run())
    assert result["actions"] == []
    assert result["error_kind"] == "invalid_delivery"
    assert result["tokens"] == {"input_tokens": 30, "output_tokens": 5}


def test_codex_cli_keeps_json_usage_without_incompatible_output_schema(monkeypatch):
    import backend.providers as providers

    captured = {}

    class FakeProcess:
        returncode = 0

        async def communicate(self, prompt):
            captured["prompt"] = prompt.decode("utf-8")
            (Path(captured["cwd"]) / "result.md").write_text(
                '{"actions":[]}', encoding="utf-8"
            )
            return (
                b'{"type":"turn.completed","usage":{"input_tokens":12,'
                b'"output_tokens":4}}\n',
                b"",
            )

    async def fake_create_subprocess_exec(*args, **kwargs):
        captured["args"] = args
        captured["cwd"] = kwargs["cwd"]
        return FakeProcess()

    monkeypatch.setattr(providers, "codex_cmd", lambda: ["codex"])
    monkeypatch.setattr(providers, "codex_info", lambda: ("gateway.example", ["agora"]))
    monkeypatch.setattr(
        providers.asyncio, "create_subprocess_exec", fake_create_subprocess_exec
    )

    result = asyncio.run(providers.codex("Prompt"))

    assert "--json" in captured["args"]
    assert "--output-schema" not in captured["args"]
    assert result[2] == {"input": 12, "output": 4}


def test_codex_failure_reports_safe_category_without_raw_stderr():
    message = _codex_failure(
        b"HTTP 401 invalid api key dummy-secret-prompt-sensitive-data", 1
    )

    assert "认证或登录状态" in message
    assert "dummy-secret" not in message
    assert "prompt-sensitive-data" not in message
    assert "原始错误内容未保存" in message


def test_codex_cli_failure_surfaces_safe_exit_diagnostic(monkeypatch):
    import backend.providers as providers

    class FakeProcess:
        returncode = 2

        async def communicate(self, prompt):
            return b"", b"unsupported option --output-schema; token=dummy-private"

    async def fake_create_subprocess_exec(*args, **kwargs):
        assert kwargs["stderr"] is asyncio.subprocess.PIPE
        return FakeProcess()

    monkeypatch.setattr(providers, "codex_cmd", lambda: ["codex"])
    monkeypatch.setattr(providers, "codex_info", lambda: ("gateway.example", []))
    monkeypatch.setattr(
        providers.asyncio, "create_subprocess_exec", fake_create_subprocess_exec
    )

    try:
        asyncio.run(providers.codex("Prompt"))
    except ServiceError as exc:
        assert "CLI 参数或版本不兼容" in str(exc)
        assert "dummy-private" not in str(exc)
    else:
        raise AssertionError("A failed CLI call must raise a service error.")


def test_codex_is_a_valid_multistep_worker_contract():
    assert Package(worker="codex", goal="Review a small patch").worker == "codex"
    order = WorkOrder(
        project="a" * 16,
        request_id="codex-work-01",
        goal="Review a small patch",
        worker="codex",
    )
    assert order.worker == "codex"


def test_codex_availability_uses_cli_and_parsed_config(monkeypatch):
    monkeypatch.setattr("backend.providers.codex_cmd", lambda: ["codex"])
    monkeypatch.setattr("backend.providers.codex_info", lambda: ("gateway.example", []))
    assert Providers().available("codex") is True
    monkeypatch.setattr("backend.providers.codex_info", lambda: ("配置无法解析", []))
    assert Providers().available("codex") is False
