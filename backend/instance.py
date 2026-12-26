"""Process ownership and the loopback bridge's local credential file."""

import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
from secrets import compare_digest
import tempfile


class InstanceBusy(RuntimeError):
    pass


@contextmanager
def exclusive(path: Path):
    """The OS releases the lock on exit, even if the launcher crashes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never unlink this file. All contenders must lock the same object.
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise InstanceBusy("此 Agora 实例已被占用。") from exc
        yield


class BridgeFile:
    """Only the serving process publishes its in-memory token, never the client."""

    def __init__(self, path: Path, token: str):
        self.path = path
        self._expected = token.encode("ascii")
        self.repairs = 0
        self.last = None

    def status(self):
        try:
            with self.path.open("rb") as handle:
                content = handle.read(len(self._expected) + 1)
        except FileNotFoundError:
            return "missing"
        except OSError:
            return "unreadable"
        return "ready" if compare_digest(content, self._expected) else "mismatch"

    def publish(self):
        handle = tempfile.NamedTemporaryFile(
            dir=self.path.parent, prefix=self.path.stem + "-", delete=False
        )
        tmp = Path(handle.name)
        try:
            with handle:
                handle.write(self._expected)
            tmp.replace(self.path)
        finally:
            tmp.unlink(missing_ok=True)

    async def watch(self, engine):
        previous = "ready"
        while True:
            await asyncio.sleep(2)
            current = self.status()
            if current in ("missing", "mismatch"):
                try:
                    self.publish()
                except OSError:
                    pass
                else:
                    self.repairs += 1
                    current = self.status()
                    engine.rev += 1
            if current != previous:
                engine.rev += 1
                previous = current

    def cleanup(self):
        if self.status() == "ready":
            self.path.unlink(missing_ok=True)
