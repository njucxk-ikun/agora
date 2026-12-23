"""Shared, file-backed memory for the Agora v1 controller and workers.

Memory is deliberately small and human-readable.  It is loaded by relevance and
never treated as an authority over the current user request.  Project memory is
kept separate from global memory so one project cannot silently rewrite another
project's background.
"""

from __future__ import annotations

import re
from pathlib import Path

from .store import ROOT, now


FILES = {
    "user": "user.md",
    "persona": "persona.md",
    "workstyle": "workstyle.md",
    "long_term": "long_term.md",
}


DEFAULTS = {
    "user": "# 使用者记忆\n",
    "persona": "# 沟通风格\n",
    "workstyle": "# 工作习惯\n\nCodex 负责任务规划与最终核验。\n",
    "long_term": "# 长期工作记忆\n",
}


def _safe_project(project: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]", "", project or "")[:48]
    return value or "default"


class Memory:
    def __init__(self, root: Path | None = None):
        self.root = (root or ROOT / "memory").resolve()
        self.projects = self.root / "projects"
        self.decisions = self.root / "decisions"
        self.root.mkdir(parents=True, exist_ok=True)
        self.projects.mkdir(exist_ok=True)
        self.decisions.mkdir(exist_ok=True)
        for key, filename in FILES.items():
            path = self.root / filename
            if not path.exists():
                self._atomic_write(path, DEFAULTS[key])

    @staticmethod
    def _atomic_write(path: Path, text: str):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    def path(self, key: str) -> Path:
        if key not in FILES:
            raise ValueError("未知记忆文件。")
        return self.root / FILES[key]

    def project_path(self, project: str) -> Path:
        return self.projects / f"{_safe_project(project)}.md"

    def read(self, key: str) -> str:
        path = self.path(key)
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return ""

    def project_read(self, project: str) -> str:
        path = self.project_path(project)
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return ""

    def write(self, key: str, text: str):
        if not isinstance(text, str) or not text.strip() or len(text) > 50000:
            raise ValueError("记忆内容必须是非空、长度不超过 50,000 字的文本。")
        self._atomic_write(self.path(key), text.strip() + "\n")

    def write_project(self, project: str, text: str):
        if not isinstance(text, str) or not text.strip() or len(text) > 50000:
            raise ValueError("项目记忆必须是非空、长度不超过 50,000 字的文本。")
        self._atomic_write(self.project_path(project), text.strip() + "\n")

    def context(self, project: str, query: str = "", limit: int = 9000) -> str:
        """Return a compact shared-memory excerpt for a controller or worker."""
        query_terms = {
            x.casefold()
            for x in re.findall(r"[\w\u4e00-\u9fff]{2,}", query or "")
        }
        chunks = []
        for key in ("user", "persona", "workstyle", "long_term"):
            text = self.read(key)
            chunks.append((key, text))
        project_text = self.project_read(project)
        if project_text:
            chunks.append(("project", project_text))

        def score(item):
            key, text = item
            hits = sum(text.casefold().count(term) for term in query_terms)
            return (hits + (2 if key in ("persona", "workstyle") else 0), key)

        chunks.sort(key=score, reverse=True)
        out = []
        used = 0
        for key, text in chunks:
            if not text:
                continue
            remaining = limit - used
            if remaining <= 0:
                break
            excerpt = text[:remaining]
            out.append(f"## {key}\n{excerpt}")
            used += len(excerpt)
        return "\n\n".join(out)

    def manifest(self) -> dict:
        rows = []
        for key, filename in FILES.items():
            path = self.root / filename
            rows.append(
                {"key": key, "name": filename, "bytes": path.stat().st_size if path.exists() else 0}
            )
        rows.append({"key": "projects", "name": "projects/", "bytes": sum(p.stat().st_size for p in self.projects.glob("*.md"))})
        return {"root": str(self.root), "files": rows, "updated": now()}
