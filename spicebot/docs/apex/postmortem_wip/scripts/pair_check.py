"""Do two live runs with the same --pair-seed play the same game? Map, auction lots, rivals' bids.

    python3 pair_check.py var/arena/apex/live/<run A> var/arena/apex/live/<run B> [rounds]

Compares the map summary of the match records, the store auctioned in each round, and every bid the
rivals (not the focus seat) placed in the first ``rounds`` rounds, from the server's log. Bids depend on
live timing too (a rival reacts to the high bid it sees), so the bids of the first lots, before the focus
bot has bid, are the cleanest test of the shared random choices.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BID = re.compile(r"team=(?P<team>[^\]]+?) ~-m\d+ request=.*bid placed: round=(?P<round>\d+) amount=(?P<amount>\d+) "
                 r"store=(?P<store>\S+)")


def load(run: Path, rounds: int) -> tuple[dict, dict[int, str], dict[int, list[tuple[str, int]]]]:
    record = json.loads(next((run / "matches").glob("*.json")).read_text(encoding="utf-8"))
    stores: dict[int, str] = {}
    bids: dict[int, list[tuple[str, int]]] = {}
    for line in (next((run / "server").glob("server-*.file.log"))).open(errors="replace"):
        m = BID.search(line)
        if not m or int(m["round"]) > rounds:
            continue
        r = int(m["round"])
        stores[r] = m["store"].split()[0]
        if m["team"] != "Focus":
            bids.setdefault(r, []).append((m["team"], int(m["amount"])))
    return record["map"], stores, bids


def main() -> int:
    a, b = Path(sys.argv[1]), Path(sys.argv[2])
    rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    map_a, stores_a, bids_a = load(a, rounds)
    map_b, stores_b, bids_b = load(b, rounds)
    print("map:", "same" if map_a == map_b else f"DIFFERENT\n  {map_a}\n  {map_b}")
    same_bids = 0
    for r in sorted(set(bids_a) | set(bids_b)):
        x, y = sorted(bids_a.get(r, [])), sorted(bids_b.get(r, []))
        same = x == y
        same_bids += same
        print(f"round {r:3d} store {stores_a.get(r, '-'):8s}/{stores_b.get(r, '-'):8s} rivals' bids "
              f"{'same' if same else 'differ'}: {len(x)} / {len(y)}" + ("" if same else f"\n    {x}\n    {y}"))
    print(f"{same_bids} of {len(set(bids_a) | set(bids_b))} rounds with the same rivals' bids")
    return 0


if __name__ == "__main__":
    sys.exit(main())
