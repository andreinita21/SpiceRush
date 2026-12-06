"""What the focus bot did around an `apex_live --outage` cut. Standard library only.

    python -I docs/apex/postmortem_wip/scripts/outage_account.py var/arena/apex/live/<tag>

Truth for the auction comes from a seat that saw every frame (enhanced_v3's process).
"""
import json
import sys
from pathlib import Path

run = Path(sys.argv[1])
match = json.loads(next(run.glob("matches/*.json")).read_text())
o = match.get("outage") or {}
cut, back = o.get("cut"), o.get("restored")
print(f"outage: {o.get('cut_phase')} tick {o.get('cut_tick')}, {back - cut:.1f} s" if cut and back else f"outage: {o}")


def journal(pattern: str) -> list[dict]:
    rows = []
    for path in sorted(run.glob(f"bots/*/round1/{pattern}/journal/*.jsonl")):
        rows += [json.loads(line) for line in path.open()]
    return sorted(rows, key=lambda r: r["t"])


focus = journal("Focus*")
truth = [r for r in journal("SpiceBot_enhanced_v3*") if r["kind"] == "auction" and r["status"] == "CLOSED"]
closed_ids = sorted({r["round_id"] for r in truth})
print(f"auction: {len(closed_ids)} rounds closed (seen by enhanced_v3's seat)")
seen = {r["round_id"] for r in focus if r["kind"] == "auction"}
print(f"focus saw frames of {len(seen)} rounds; missed {len(set(closed_ids) - seen)}")
for r in focus:
    if r["kind"] in ("connected", "disconnected") and cut and cut - 5 <= r["t"] <= back + 60:
        print(f"  {r['t'] - cut:+7.2f} s  stream {r['kind']}: {r.get('reason')}")
after = [r for r in focus if r["kind"] == "auction" and back and r["t"] >= back]
if after:
    print(f"first auction frame {after[0]['t'] - back:.2f} s after the link came back")
worst = 0
ghost = 0
for r in after:
    true_n = sum(1 for t in truth if t["t"] <= r["t"])
    if "rounds_closed" in r:
        worst = max(worst, true_n - r["rounds_closed"])
        ghost += r.get("rounds_open", 1) > 1
print(f"after the outage: the bot's count of closed rounds is short by at most {worst} (field present: {'rounds_closed' in (after[0] if after else {})}); frames with more than one round open: {ghost}")
last = [r for r in after if "rounds_closed" in r]
if last:
    r = last[-1]
    print(f"last frame: bot {r['rounds_closed']} closed, truth {sum(1 for t in truth if t['t'] <= r['t'])}")
bids = [r for r in focus if r["kind"] == "bid"]
post = [b for b in bids if back and b["t"] >= back]
print(f"bids: {len(bids)} in all, {len(post)} after the outage, finals after: {sum(1 for b in post if b.get('final'))}, accepted after: {sum(1 for b in post if b.get('accepted'))}")
print("codes after:", sorted({str(b.get('code')) for b in post}))
for log in run.glob("bots/*/round1/Focus*/stdout.log"):
    text = log.read_text(errors="replace")
    for key in ("rounds_missed_estimated", "circuit breaker is open", "bid_skipped_cooldown", "orders_withheld"):
        n = text.count(key)
        if n:
            print(f"log: {key} x{n}")
