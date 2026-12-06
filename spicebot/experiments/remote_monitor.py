"""Follow a bot run started by arena/remote.py from its own files (journal and log) and print a
line whenever something worth looking at happens; exit when ``--until`` is reached.

    .venv/bin/python experiments/remote_monitor.py var/remote/<run> --until auction_end

It never talks to the game server. ``--until``: ``auction_start``, ``auction_end``,
``game_end`` (default) or ``stopped``.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def journal(run: Path) -> Path | None:
    files = sorted((run / "journal").glob("*.jsonl"))
    return files[-1] if files else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--until", default="game_end", choices=("auction_start", "auction_end", "game_end", "stopped"))
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--skip-finished", type=int, default=0, help="game_finished events already seen")
    args = ap.parse_args()
    run = Path(args.run)
    start = time.time()
    pos = 0
    path = None
    finished = 0
    seen_auction = False
    seen_tick = False
    while time.time() - start < args.timeout:
        path = path or journal(run)
        if path is None:
            time.sleep(2)
            continue
        with path.open(encoding="utf-8", errors="replace") as fh:
            fh.seek(pos)
            chunk = fh.read()
            pos = fh.tell()
        for line in chunk.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            k = d.get("kind")
            if k == "auction" and not seen_auction:
                seen_auction = True
                print(f"{time.strftime('%H:%M:%S')} auction started: {d.get('store')}", flush=True)
                if args.until == "auction_start":
                    return 0
            elif k == "tick" and not seen_tick:
                seen_tick = True
                print(f"{time.strftime('%H:%M:%S')} playing: tick {d.get('tick')} balance {d.get('balance')}", flush=True)
                if args.until == "auction_end":
                    return 0
            elif k == "game_finished":
                finished += 1
                if finished > args.skip_finished:
                    print(f"{time.strftime('%H:%M:%S')} game finished: rank {d.get('rank')}/{d.get('teams')} "
                          f"score {d.get('score')} class {d.get('classification')}", flush=True)
                    if args.until == "game_end":
                        return 0
            elif k == "stopped":
                print(f"{time.strftime('%H:%M:%S')} bot stopped", flush=True)
                return 0
        time.sleep(2)
    print("timeout", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
