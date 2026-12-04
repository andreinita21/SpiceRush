"""Structured logging with secret redaction, plus an append-only JSONL journal.

Usage::

    log = logging.getLogger("spicebot.api")
    event(log, logging.INFO, "bid_placed", round_id=7, amount=1234)

Every record carries an ``event`` name and free-form fields. In ``json`` format each line is one
JSON object; in ``text`` format the fields are appended as ``key=value`` pairs.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any, TextIO

_FIELDS_ATTR = "spice_fields"
_MASK = "<redacted>"


def event(logger: logging.Logger, level: int, name: str, /, **fields: Any) -> None:
    """Log a named event with structured fields."""
    if logger.isEnabledFor(level):
        logger.log(level, name, extra={_FIELDS_ATTR: fields})


class Redactor:
    """Replaces configured secret values wherever they appear in strings."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        # Longest first, so a secret that contains another one is fully masked.
        self._secrets = sorted({s for s in secrets if s}, key=len, reverse=True)

    def text(self, value: str) -> str:
        for s in self._secrets:
            if s in value:
                value = value.replace(s, _MASK)
        return value

    def scrub(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.scrub(k): self.scrub(v) for k, v in value.items()}
        if isinstance(value, (list, tuple, set, frozenset)):
            return [self.scrub(v) for v in value]
        return value


def _jsonable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(v) for v in value]
    return repr(value)


class _BaseFormatter(logging.Formatter):
    def __init__(self, redactor: Redactor) -> None:
        super().__init__()
        self._redactor = redactor

    def _parts(self, record: logging.LogRecord) -> tuple[str, dict[str, Any]]:
        fields = dict(getattr(record, _FIELDS_ATTR, None) or {})
        message = record.getMessage()
        if record.exc_info:
            fields["exception"] = self.formatException(record.exc_info)
        return self._redactor.text(message), self._redactor.scrub(_jsonable(fields))


class JsonFormatter(_BaseFormatter):
    def format(self, record: logging.LogRecord) -> str:
        message, fields = self._parts(record)
        out = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "event": message,
            "pid": record.process,  # tells restarted or duplicate processes apart in one log file
        }
        for k, v in fields.items():
            out[k if k not in out else f"field_{k}"] = v
        return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


class TextFormatter(_BaseFormatter):
    def format(self, record: logging.LogRecord) -> str:
        message, fields = self._parts(record)
        stamp = time.strftime("%H:%M:%S", time.localtime(record.created)) + f".{int(record.msecs):03d}"
        tail = " ".join(
            f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if k != "exception"
        )
        line = f"{stamp} {record.levelname:<7} {record.name}: {message}" + (f" {tail}" if tail else "")
        if "exception" in fields:
            line += "\n" + str(fields["exception"])
        return line


def configure_logging(
    level: str,
    fmt: str,
    *,
    secrets: Iterable[str] = (),
    stream: TextIO | None = None,
    log_file: Path | None = None,
) -> Redactor:
    """Install handlers on the ``spicebot`` logger. Safe to call more than once."""
    redactor = Redactor(secrets)
    root = logging.getLogger("spicebot")
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    root.setLevel(level)
    root.propagate = False
    console = logging.StreamHandler(stream or sys.stderr)
    console.setFormatter(JsonFormatter(redactor) if fmt == "json" else TextFormatter(redactor))
    root.addHandler(console)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(JsonFormatter(redactor))
        root.addHandler(fh)
    # Third-party request logging can include header values; keep it quiet.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return redactor


class Journal:
    """Append-only JSONL record of everything the bot saw and did.

    It serves three purposes: post-game analysis, reproducing experiments, and giving a restarted
    bot (or the next round) data to calibrate from. It is never the source of truth for game
    state: that is always the server.
    """

    def __init__(self, path: Path | None, redactor: Redactor | None = None) -> None:
        self._redactor = redactor or Redactor()
        self._lock = threading.Lock()
        self._fh: TextIO | None = None
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = path.open("a", encoding="utf-8", buffering=1)  # line buffered: survives a crash

    @property
    def enabled(self) -> bool:
        return self._fh is not None

    def write(self, kind: str, /, **payload: Any) -> None:
        if self._fh is None:
            return
        record = {"t": round(time.time(), 3), "kind": kind, **self._redactor.scrub(_jsonable(payload))}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            if self._fh is not None:
                self._fh.write(line + "\n")

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None
