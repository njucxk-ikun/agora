"""Create and expose the user's local Agora workspace without scanning it."""

from pathlib import Path

from .store import ROOT


FOLDERS = ("inbox", "projects", "scratch", "outputs", "logs")


def ensure(path: str | None = None) -> Path:
    folder = Path(path).expanduser() if path else ROOT / "workspace"
    if not folder.is_absolute():
        raise ValueError("默认工作区必须是本机绝对路径。")
    folder.mkdir(parents=True, exist_ok=True)
    for name in FOLDERS:
        (folder / name).mkdir(exist_ok=True)
    return folder.resolve()


def describe(path: str | None = None) -> dict:
    folder = ensure(path)
    return {
        "path": str(folder),
        "folders": list(FOLDERS),
    }
