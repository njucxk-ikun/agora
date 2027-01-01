"""Read only the public Git index. Never copy private files or push a release."""

import argparse
import json
import re
import subprocess
from pathlib import PurePosixPath

ROOT_FILES = {
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "README.md",
    "agora.py",
    "agora_codex.py",
    "codex-agora.cmd",
    "requirements.lock",
    "requirements.txt",
    "ruff.toml",
    "run.py",
    "setup.cmd",
    "start.cmd",
    "stop.cmd",
}
AREAS = {
    "docs": {".md"},
    "backend": {".py"},
    "scripts": {".py"},
    "migrations": {".sql"},
    "frontend": {".css", ".html", ".json", ".mjs", ".svg", ".ts", ".tsx"},
    "tests": {".py"},
}
PRIVATE = {
    "key",
    "data",
    "memory",
    "workspace",
    "node_modules",
    "dist",
    ".codex",
    ".venv",
    ".work",
    "__pycache__",
}
SENSITIVE = re.compile(
    r"(?i)(?:[a-z]:[\\/]+users[\\/]+(?!<)|[a-z]:[\\/]+agora(?:[\\/]|$)"
    r"|(?:sk-|github_pat_|gh[pousr]_)[\w-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|(?:api[_-]?key|password|token)\s*[=:]\s*[\x22\x27]?[a-z0-9_.~-]{16,}"
    r"|https?://[^\s/]+:[^\s/]+@)"
)


def public_path(name):
    if name in ROOT_FILES or name in {
        ".agents/skills/agora-router/SKILL.md",
        ".agents/skills/agora-router/agents/openai.yaml",
    }:
        return True
    path = PurePosixPath(name)
    return all(
        part.casefold() not in PRIVATE and not part.startswith(".")
        for part in path.parts
    ) and path.suffix in AREAS.get(path.parts[0], set())


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8")


def versions(version):
    package = json.loads(git("show", ":frontend/package.json"))
    lock = json.loads(git("show", ":frontend/package-lock.json"))
    app = git("show", ":backend/app.py")
    return (
        package["version"]
        == lock["version"]
        == lock["packages"][""]["version"]
        == version
        and f'VERSION = "{version}"' in app.splitlines()
        and f"## v{version} " in git("show", ":CHANGELOG.md")
    )


def verify(version, base):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Use a numeric major.minor.patch version")
    entries = git("ls-files", "--stage", "-z").split("\0")[:-1]
    for entry in entries:
        info, name = entry.split("\t", 1)
        mode, _, stage = info.split()
        if mode not in {"100644", "100755"} or stage != "0" or not public_path(name):
            raise SystemExit(
                "Unexpected path, mode or conflict in index. Review staged names."
            )
    if not versions(version):
        raise SystemExit("Backend, frontend, lockfile or changelog version mismatch")
    commit = git(
        "rev-parse", "--verify", "--end-of-options", base + "^{commit}"
    ).strip()
    diff = git(
        "diff",
        "--cached",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "-U0",
        commit,
        "--",
    )
    for line in diff.splitlines():
        if line.startswith("Binary files ") or (
            line.startswith("+") and SENSITIVE.search(line)
        ):
            raise SystemExit(
                "Review staged changes for binary or private content. No values echoed."
            )
    if subprocess.run(
        ["git", "diff", "--cached", "--check", commit, "--"], capture_output=True
    ).returncode:
        raise SystemExit("Check whitespace and merge markers in staged changes")
    print(
        f"v{version} index OK ({len(entries)} files). Review the public diff before publishing."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--base", required=True, help="Last reviewed public commit")
    args = parser.parse_args()
    verify(args.version, args.base)
