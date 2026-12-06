"""What a field does in a parallel auction, lot by lot (input: a file written by lab.py --out).

    PYTHONPATH=src python -m experiments.apex_parallel.anatomy FILE [--team Focus]
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from typing import Any


def mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else float("nan")


def lot_table(recs: list[dict[str, Any]], buckets: int = 6) -> None:
    """Per position of the lot in the auction (in ``buckets`` equal parts)."""
    rows: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for rec in recs:
        n_lots = len(rec["lots"])
        by_lot: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for r in rec["rounds"]:
            by_lot[r["lot"]].append(r)
        final_bids: dict[int, int] = defaultdict(int)
        early_bids: dict[int, int] = defaultdict(int)
        lot_of = {sid: i for i, lot in enumerate(rec["lots"]) for sid in lot}
        for b in rec["log"]:
            (final_bids if b["final"] else early_bids)[lot_of[b["store"]]] += 1
        for lot, rounds in by_lot.items():
            b = min(buckets - 1, lot * buckets // n_lots)
            row = rows[b]
            sold = [r for r in rounds if r["winner"]]
            row["stores"].append(len(rounds))
            row["sold"].append(len(sold))
            row["unbid"].append(sum(r["outcome"] == "NO_BIDS" for r in rounds))
            row["fallback"].append(sum(r["outcome"] == "FALLBACK" for r in rounds))
            row["nowinner"].append(sum(r["outcome"] == "NO_WINNER" for r in rounds))
            row["final_bids"].append(final_bids[lot])
            row["early_bids"].append(early_bids[lot])
            for r in sold:
                row["price"].append(r["price"])
                row["cust"].append(r["customers"])
                row["per"].append(r["price"] / r["customers"] if r["customers"] else 0)
    print(f"{'part':>4s} {'lots':>5s} {'stores':>6s} {'sold':>5s} {'unbid':>5s} {'fallb':>5s} {'nowin':>5s} {'early':>6s} "
          f"{'final':>6s} {'price':>7s} {'cust':>6s} {'/cust':>6s}")
    for b in sorted(rows):
        row = rows[b]
        print(f"{b + 1:4d} {len(row['stores']):5d} {mean(row['stores']):6.2f} {mean(row['sold']):5.2f} {mean(row['unbid']):5.2f} "
              f"{mean(row['fallback']):5.2f} {mean(row['nowinner']):5.2f} {mean(row['early_bids']):6.1f} "
              f"{mean(row['final_bids']):6.1f} {mean(row['price']):7.0f} {mean(row['cust']):6.0f} "
              f"{sum(row['price']) / max(1.0, sum(row['cust'])):6.0f}")


def team_table(recs: list[dict[str, Any]]) -> None:
    """Per entry: when it buys (lot position, 0..1), what it pays and gets per store, how it wins."""
    per: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for rec in recs:
        n_lots = len(rec["lots"])
        entry = {t: row["entry"] for t, row in rec["teams"].items()}
        for row in rec["teams"].values():
            p = per[row["entry"]]
            p["customers"].append(row["customers"])
            p["paid"].append(row["paid"])
            p["stores"].append(row["stores"])
        for r in rec["rounds"]:
            if not r["winner"]:
                continue
            p = per[entry[r["winner"]]]
            p["when"].append(r["lot"] / max(1, n_lots - 1))
            p["price"].append(r["price"])
            p["cust"].append(r["customers"])
            p["fallback"].append(r["outcome"] == "FALLBACK")
        for b in rec["log"]:
            p = per[entry[b["team"]]]
            p["bids"].append(1)
            p["final"].append(1 if b["final"] else 0)
    print(f"{'entry':28s} {'cust':>5s} {'paid':>6s} {'stores':>6s} {'when':>5s} {'price':>6s} {'c/store':>7s} {'fallb%':>6s} "
          f"{'bids/g':>6s} {'final%':>6s}")
    games = len(recs)
    for entry, p in sorted(per.items(), key=lambda kv: -mean(kv[1]["customers"])):
        n = len(p["customers"])
        print(f"{entry:28s} {mean(p['customers']):5.0f} {mean(p['paid']):6.0f} {mean(p['stores']):6.2f} {mean(p['when']):5.2f} "
              f"{mean(p['price']):6.0f} {mean(p['cust']):7.0f} {100 * mean(p['fallback']):6.1f} "
              f"{len(p['bids']) / n:6.1f} {100 * mean(p['final']):6.0f}")
    print(f"({games} auctions)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--buckets", type=int, default=6)
    args = ap.parse_args()
    with open(args.file, encoding="utf-8") as fh:
        recs = json.load(fh)
    lots = [len(r["lots"]) for r in recs]
    stores = [len(r["rounds"]) for r in recs]
    sold = [sum(1 for x in r["rounds"] if x["winner"]) for r in recs]
    print(f"{len(recs)} auctions; lots {mean(lots):.1f}; stores {mean(stores):.1f}; sold {mean(sold):.1f}")
    lot_table(recs, args.buckets)
    team_table(recs)


if __name__ == "__main__":
    main()
