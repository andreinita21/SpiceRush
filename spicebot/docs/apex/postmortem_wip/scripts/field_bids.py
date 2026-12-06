"""Bids of every seat of a live run (apex_live output directory): HTTP 429, BID_TOO_LOW, final
bids sent and refused, and final calls skipped for the cooldown (bot log). Standard library only.

    python -I docs/apex/postmortem_wip/scripts/field_bids.py var/arena/apex/live/<tag> [...]
"""
import collections
import json
import sys
from pathlib import Path

for run in sys.argv[1:]:
    tot = collections.Counter()
    for journal in Path(run).glob("bots/*/round*/*/journal/*.jsonl"):
        for line in journal.open():
            r = json.loads(line)
            if r.get("kind") == "write" and r.get("route") == "POST /auction/bid":
                tot["bid requests"] += 1
                tot["HTTP 429"] += r.get("status") == 429
                tot["BID_TOO_LOW"] += r.get("code") == "BID_TOO_LOW"
            elif r.get("kind") == "bid" and r.get("final"):
                tot["final bids"] += 1
                tot["final refused 429"] += r.get("code") == "BID_RATE_LIMITED"
                tot["final late"] += r.get("code") in ("ROUND_EXPIRED", "NO_OPEN_ROUND", "ROUND_CLOSED")
    for log in Path(run).glob("bots/*/round*/*/stdout.log"):
        text = log.read_text(errors="replace")
        tot["final skipped (cooldown)"] += text.count("bid_skipped_cooldown")
    games = len(list(Path(run).glob("matches/*.json")))
    print(Path(run).name, dict(tot))
