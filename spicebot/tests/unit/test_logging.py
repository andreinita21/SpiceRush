from __future__ import annotations

import io
import json
import logging
from pathlib import Path

from spicebot.logging_setup import Journal, Redactor, configure_logging, event

SECRET = "alpha-secret-key-123"


def test_json_logs_are_valid_and_redacted() -> None:
    out = io.StringIO()
    configure_logging("DEBUG", "json", secrets=[SECRET], stream=out)
    log = logging.getLogger("spicebot.test")
    event(
        log,
        logging.INFO,
        "bid_placed",
        round_id=7,
        amount=1234,
        note=f"key={SECRET}",
        nested={"h": [SECRET, 1]},
    )
    log.warning("plain message with %s inside", SECRET)
    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert lines[0]["event"] == "bid_placed" and lines[0]["round_id"] == 7 and lines[0]["level"] == "INFO"
    assert lines[0]["note"] == "key=<redacted>" and lines[0]["nested"] == {"h": ["<redacted>", 1]}
    assert SECRET not in out.getvalue()


def test_text_format_and_level_filtering() -> None:
    out = io.StringIO()
    configure_logging("WARNING", "text", secrets=[SECRET], stream=out)
    log = logging.getLogger("spicebot.test")
    event(log, logging.INFO, "hidden")
    event(log, logging.ERROR, "shown", status=500)
    text = out.getvalue()
    assert "hidden" not in text and "shown status=500" in text and "ERROR" in text


def test_exceptions_are_logged_and_redacted() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", secrets=[SECRET], stream=out)
    try:
        raise RuntimeError(f"boom {SECRET}")
    except RuntimeError:
        logging.getLogger("spicebot.test").exception("failed")
    record = json.loads(out.getvalue())
    assert "RuntimeError" in record["exception"] and SECRET not in out.getvalue()


def test_reconfiguring_does_not_duplicate_handlers() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=io.StringIO())
    configure_logging("INFO", "json", stream=out)
    event(logging.getLogger("spicebot.test"), logging.INFO, "once")
    assert len(out.getvalue().splitlines()) == 1


def test_redactor_masks_longest_secret_first() -> None:
    r = Redactor(["abc", "abcdef"])
    assert r.text("x abcdef y abc") == "x <redacted> y <redacted>"
    assert r.scrub({"k": ("abc", 5, None)}) == {"k": ["<redacted>", 5, None]}


def test_journal_appends_redacted_lines(tmp_path: Path) -> None:
    path = tmp_path / "var" / "journal.jsonl"
    j = Journal(path, Redactor([SECRET]))
    j.write("action", route="POST /contracts", request={"supplierId": 2}, header=SECRET)
    j.write("event", name="tick", data={"tick": 1})
    j.close()
    j.write("ignored_after_close")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert [r["kind"] for r in rows] == ["action", "event"]
    assert rows[0]["header"] == "<redacted>" and rows[0]["request"] == {"supplierId": 2} and "t" in rows[0]
    assert not Journal(None).enabled
