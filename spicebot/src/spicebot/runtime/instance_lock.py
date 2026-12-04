"""One bot per API key on this machine.

The server keeps a single event stream per key: a second bot started by mistake steals the stream
of the first, and the two keep taking it from each other, each of them half blind (E10). The lock
is an advisory file lock held for the life of the process. The operating system releases it when
the process ends, however it ends, so a crashed bot never blocks its own restart.

It cannot see a bot on another machine; for that the live bot reports ``stream_contested``.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import IO


class AlreadyRunning(Exception):
    """Another process holds the lock. ``holder`` is what it wrote into the file (its pid)."""

    def __init__(self, holder: str, path: Path) -> None:
        super().__init__(
            f"another bot is already running for this server and key (pid {holder or 'unknown'})"
        )
        self.holder = holder
        self.path = path


def _lock(fh: IO[str]) -> None:
    """Take an exclusive lock without waiting; ``OSError`` if somebody else holds it."""
    try:
        import fcntl
    except ImportError:  # Windows
        import msvcrt

        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
        return
    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def default_lock_dir() -> Path:
    """Per-user temporary directory: shared by every checkout of the project on this machine."""
    return Path(tempfile.gettempdir()) / "spicebot-locks"


class InstanceLock:
    def __init__(self, base_url: str, api_key: str, directory: Path | None = None) -> None:
        # The file name must not reveal the key: only a truncated digest of server + key.
        digest = hashlib.sha256(f"{base_url}\0{api_key}".encode()).hexdigest()[:16]
        self.path = (directory or default_lock_dir()) / f"bot-{digest}.lock"
        self._fh: IO[str] | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.path.open("a+", encoding="utf-8")
        try:
            _lock(fh)
        except OSError as exc:
            fh.seek(0)
            holder = fh.read().strip()
            fh.close()
            raise AlreadyRunning(holder, self.path) from exc
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self._fh = fh

    def release(self) -> None:
        if self._fh is not None:
            self._fh.close()  # closing the descriptor releases the lock
            self._fh = None

    def __enter__(self) -> InstanceLock:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()
