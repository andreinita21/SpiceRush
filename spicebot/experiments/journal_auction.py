"""Replay an auction recorded in one of our bots' journals, as experiments/auction_replay.py does
with an export of the practice server.

    .venv/bin/python experiments/journal_auction.py --journal var/remote/<run>/journal/<file>.jsonl \
        --map battles/exports/<a match on the same map> --rounds 761-800 \
        --drop "Byte M3 Pro;Byte M3 Pro 2" --seat "Byte M3 Pro 3" --spec '{"kind":"spicebot","strategy":"4:44_comeback"}'

A bot's journal holds every state of every round it saw on the stream: the high bid, who held it
and when. That is every bid that ever led a round, which is all an auction replay needs. The map
(stores, zones, suppliers) is not in the journal: it comes from an export of a match played on the
same map. ``--drop`` takes teams out of the record altogether (our own other instances, when
several of them played in one match), ``--seat`` is the team our agent replaces.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from arena.core import base_settings  # noqa: E402
from auction_replay import CREDITS_PER_CUSTOMER, Export, replay, score_estimate  # noqa: E402


class JournalAuction(Export):
    """The rounds ``first..last`` of a journal on the map of ``map_export``."""

    def __init__(self, journal: str, map_export: str, first: int, last: int, drop: frozenset[str]) -> None:
        super().__init__(map_export)
        self.name = f"{Path(journal).parent.parent.name}:{first}-{last}"
        by_name = {name: sid for sid, name, _ in self.stores}
        seen: dict[int, list[dict[str, Any]]] = {}
        with open(journal, encoding="utf-8") as fh:
            for line in fh:
                if '"kind":"auction"' not in line:
                    continue
                e = json.loads(line)
                if first <= e["round_id"] <= last:
                    seen.setdefault(e["round_id"], []).append(e)
        teams: set[str] = set()
        self.rounds = []
        for rid in sorted(seen):
            events = seen[rid]
            closed = next((e for e in events if e["status"] == "CLOSED"), None)
            store = by_name.get(events[0]["store"])
            if closed is None or store is None:
                continue  # still open when the journal ends, or a store the map does not have
            bids: list[tuple[float, str, int]] = []
            top = 0
            for e in events:
                if e["status"] == "OPEN" and e["leader"] and e["high"] > top:
                    top = e["high"]
                    if e["leader"] not in drop:
                        bids.append((e["t"], e["leader"], e["high"]))
                    teams.add(e["leader"])
            # The stream tells us of the closing a moment after the deadline; the last state before
            # it is the best estimate of when the last bid came in.
            end = closed["t"]
            best = max(bids, key=lambda b: b[2], default=None)
            self.rounds.append({
                "id": rid, "store": store, "end": end, "bids": sorted(bids),
                "winner": best[1] if best else None, "price": best[2] if best else 0,
            })
        self.teams = sorted(teams - drop)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--journal", required=True)
    ap.add_argument("--map", required=True, help="an export of a match played on the same map")
    ap.add_argument("--rounds", required=True, help="first-last round id of the auction in the journal")
    ap.add_argument("--drop", default="", help="teams left out of the record, separated by ';'")
    ap.add_argument("--seat", default="(newcomer)", help="the team our agent replaces (default: an extra team)")
    ap.add_argument("--lobby", type=int, default=0, help="teams the live bot counted in the lobby")
    ap.add_argument("--spec", action="append", required=True)
    ap.add_argument("--lag", type=float, default=0.45)
    ap.add_argument("--arrive", type=float, default=0.12)
    ap.add_argument("--trace", action="store_true")
    args = ap.parse_args()
    first, last = (int(x) for x in args.rounds.split("-"))
    ex = JournalAuction(args.journal, args.map, first, last, frozenset(t for t in args.drop.split(";") if t))
    if args.seat not in ex.teams:
        ex.teams.append(args.seat)
    strategy = dict(base_settings().strategy)
    sold = [r for r in ex.rounds if r["winner"]]
    two = [r["price"] for r in sold if len(ex.zones_of[r["store"]]) > 1]
    one = [r["price"] for r in sold if len(ex.zones_of[r["store"]]) == 1]
    print(f"{ex.name}: {len(ex.rounds)} runde, {len(sold)} vândute, {len(ex.teams)} echipe; două zone: "
          f"{len(two)} la o mediană de {statistics.median(two) if two else 0:,.0f}; o zonă: {len(one)} la "
          f"{statistics.median(one) if one else 0:,.0f}")
    print(f"{'varianta':40s} magazine  plătit   clienți   net*      scor*")
    for text in args.spec:
        spec = json.loads(text)
        label = spec.get("label") or spec.get("strategy") or spec.get("name")
        if spec.get("set") and not spec.get("label"):
            label += " " + ",".join(f"{k}={v}" for k, v in spec["set"].items())
        out = replay(ex, args.seat, spec, strategy, lag=args.lag, arrive=args.arrive, trace=args.trace, lobby=args.lobby)
        print(f"{label[:40]:40s} {out['stores']:5d}  {out['paid']:7,d}  {out['customers']:7.1f}  "
              f"{out['customers'] - out['paid'] / CREDITS_PER_CUSTOMER:6.1f}  {score_estimate(out['customers'], out['paid']):9,.0f}   {out['bought']}")
        if args.trace:
            for line in out["log"]:
                if line["ours"] or line["winner"] == args.seat:
                    plan = line.get("plan") or {}
                    print(f"      runda {line['round']:2d} {line['store']:11s} calit {line['quality']:4d} vizibil {line['visible']:>7,d} "
                          f"al nostru {line['ours']:>7,d} rival final {line['rival_final']:>7,d} -> {line['winner']}"
                          f"  (plafon {plan.get('limit', '-')}, referință {plan.get('reference', '-')}, la fel de bune {plan.get('alike', '-')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
