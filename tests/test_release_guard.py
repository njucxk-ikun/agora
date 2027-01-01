"""Synthetic indicators only. Do not inspect the user's actual files."""

import pytest
from scripts.verify_release import SENSITIVE, public_path, versions


def test_index_path_policy():
    for path in [
        "key/provider.txt",
        "memory/user.md",
        "workspace/report.md",
        "frontend/dist/demo.json",
        "docs/.env.md",
        "backend/tmp.sqlite",
        "tests/data/sample.py",
        ".codex/config.toml",
        "logs/client.log",
    ]:
        assert not public_path(path)
    assert public_path("backend/memory.py")
    assert public_path("frontend/src/types.ts")


def test_staged_indicators():
    assert SENSITIVE.search("C:" + "/Users/" + "example/code")
    assert SENSITIVE.search("sk-" + "x" * 32)
    assert SENSITIVE.search("TOKEN=" + "x" * 32)
    assert not SENSITIVE.search("Use the DEEPSEEK_API_KEY environment variable.")


@pytest.mark.parametrize("lock_version", ["2.0.0", "2.0.1"])
def test_version_gate_checks_lock_root(monkeypatch, lock_version):
    import json

    files = {
        ":backend/app.py": 'VERSION = "2.0.0"',
        ":frontend/package.json": '{"version":"2.0.0"}',
        ":frontend/package-lock.json": json.dumps(
            dict(version="2.0.0", packages={"": dict(version=lock_version)})
        ),
        ":CHANGELOG.md": "## v2.0.0 · Release",
    }
    monkeypatch.setattr("scripts.verify_release.git", lambda cmd, path: files[path])
    assert versions("2.0.0") == (lock_version == "2.0.0")
