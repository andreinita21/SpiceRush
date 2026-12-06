"""Every counter of the focus bot's processes in a live run: runtime counters, HTTP codes, budgets,
breaker, warnings by event, bids by outcome.

    python3 smoke_counters.py var/arena/apex/live/<run>
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    run = Path(sys.argv[1])
    for proc in sorted(run.glob("bots/*/round*/Focus*")):
        events: Counter[str] = Counter()
        withheld: Counter[str] = Counter()
        stopped = None
        for log in [proc / "stdout.log", proc / "stderr.log"]:
            if not log.exists():
                continue
            for line in log.open(errors="replace"):
                try:
                    e = json.loads(line)
                except ValueError:
                    if "Traceback" in line:
                        events["TRACEBACK"] += 1
                    continue
                name = str(e.get("event"))
                if e.get("level") in ("WARNING", "ERROR", "CRITICAL"):
                    events[f"{e['level']}:{name}"] += 1
                elif any(k in name for k in ("withheld", "fallback", "resync", "missed", "reconnect", "stale")):
                    withheld[name] += 1
                if e.get("event") == "bot_stopped":
                    stopped = e
        stderr = (proc / "stderr.log").read_text(errors="replace") if (proc / "stderr.log").exists() else ""
        bids: Counter[str] = Counter()
        for j in sorted((proc / "journal").glob("*.jsonl")):
            for line in j.open():
                r = json.loads(line)
                if r["kind"] == "bid":
                    bids["accepted" if r.get("accepted") else (r.get("code") or r.get("error", "?")[:40])] += 1
        print(f"== {proc.relative_to(run)}")
        if stopped:
            print("   counters:", json.dumps(stopped.get("counters")))
            api = stopped.get("api", {})
            print("   http:", json.dumps(api.get("counts")), "breaker:", json.dumps(api.get("breaker")))
            print("   budgets throttled: requests", api.get("requests_budget", {}).get("throttled_count"),
                  "mutations", api.get("mutations_budget", {}).get("throttled_count"))
            print("   process:", json.dumps(stopped.get("process")))
        else:
            print("   no bot_stopped event (killed, or still running)")
        print("   warnings/errors by event:", dict(events) or "none")
        print("   bids by outcome:", dict(bids) or "none")
        print("   info events (withheld, resync, missed, reconnect):", dict(withheld) or "none")
        print("   non-JSON lines in stderr:", sum(1 for x in stderr.splitlines() if x.strip() and not x.startswith("{")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
