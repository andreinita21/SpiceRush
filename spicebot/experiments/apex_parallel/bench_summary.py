"""Pooled views of an ``arena.apex_bench --out FILE`` report: by map, by field, all cells; and the
games where arm B kept little cash after the auction.

    python3 -I experiments/apex_parallel/bench_summary.py FILE [FILE ...]
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict


def ci(values: list[float]) -> str:
    if not values:
        return "-"
    mean = statistics.fmean(values)
    half = 1.96 * statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else float("nan")
    return f"{mean:+.3f} ± {half:.3f}"


def main() -> int:
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as fh:
            report = json.load(fh)
        print(f"# {path}\nA = {json.dumps(report['a'])}\nB = {json.dumps(report['b'])}  seed {report['seed']}")
        groups: dict[str, list[dict]] = defaultdict(list)
        for cell, entry in report["cells"].items():
            field, game_map, _ = cell.split("@")[0].split(":")
            for g in entry["games"]:
                if "error" in g["a"] or "error" in g["b"]:
                    print(f"  ERROR in {cell} game {g['index']}: {g['a'].get('error') or g['b'].get('error')}")
                    continue
                g = {**g, "cell": cell}
                for key in (f"map {game_map}", f"field {field}", "all"):
                    groups[key].append(g)
        print(f"{'group':22s} {'n':>4s}  {'rank B-A':>16s}  {'score B/A-1':>16s}  {'B/A better':>10s}  "
              f"{'cust A/B':>9s}  {'paid A/B':>11s}  {'stores A/B':>10s}  DNQ A/B")
        for key in sorted(groups, key=lambda k: (k == "all", k)):
            gs = groups[key]
            rank = [g["b"]["rank"] - g["a"]["rank"] for g in gs]
            score = [g["b"]["score"] / g["a"]["score"] - 1 for g in gs if g["a"]["score"]]
            better = sum(g["b"]["rank"] < g["a"]["rank"] for g in gs)
            worse = sum(g["b"]["rank"] > g["a"]["rank"] for g in gs)
            cust = [statistics.fmean(g[x]["customers"] for g in gs) for x in "ab"]
            paid = [statistics.fmean(g[x]["paid"] for g in gs) for x in "ab"]
            stores = [statistics.fmean(g[x]["stores"] for g in gs) for x in "ab"]
            dnq = [sum(bool(g[x]["dnq"]) for g in gs) for x in "ab"]
            print(f"{key:22s} {len(gs):4d}  {ci(rank):>16s}  {ci(score):>16s}  {better:4d}/{worse:<5d}  "
                  f"{cust[0]:4.0f}/{cust[1]:<4.0f}  {paid[0]:5.2f}/{paid[1]:<5.2f}  {stores[0]:4.2f}/{stores[1]:<5.2f}  {dnq[0]}/{dnq[1]}")
        everything = groups.get("all", [])
        low = [g for g in everything if g["b"]["paid"] >= 0.9]
        if low:
            print(f"games where B paid >= 90% of the budget: {len(low)}; score B/A-1 {ci([g['b']['score'] / g['a']['score'] - 1 for g in low])}")
        bad = sorted(everything, key=lambda g: g["b"]["score"] / g["a"]["score"])[:6]
        print("worst games for B: " + "; ".join(
            f"{g['cell']} g{g['index']} {g['b']['score'] / g['a']['score'] - 1:+.0%} (rank {g['a']['rank']}->{g['b']['rank']}, "
            f"paid {g['a']['paid']:.2f}->{g['b']['paid']:.2f}, stores {g['a']['stores']}->{g['b']['stores']})" for g in bad))
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
