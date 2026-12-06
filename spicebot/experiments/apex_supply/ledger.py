# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""Break the focus team's contracts down by fate. usage: ledger.py file.json [game]"""
import json, sys
from collections import defaultdict
rep = json.load(open(sys.argv[1]))
for raw, games in rep["specs"].items():
    print(raw)
    tot = defaultdict(lambda: [0, 0.0, 0.0, 0.0])  # n, paid, net, delivered unit-ticks
    for g in games:
        sheet = next(s for s in g["sheets"] if "ledger" in s)
        for c in sheet["ledger"]:
            cost = c["offer"] * c["qty"] * c["duration"]
            st, ca = c["start"], c["cancelled"]
            if st is None:
                fate = "never activated"
                deliveries = 0
            else:
                k = st - c["signed"] - 1
                last = min(c["end"], ca if ca is not None else c["end"], 500)
                deliveries = max(0, last - st)
                when = "on time" if k == 0 else ("late 1" if k == 1 else ("late 2-5" if k <= 5 else "late 6+"))
                if ca is None:
                    how = "ran out" if c["end"] <= 500 else "live at end"
                elif c["end"] - ca == 1:
                    how = "ended 1 before"
                else:
                    how = "cancelled early"
                fate = f"{when}, {how}"
            tier = c["list"]
            key = (tier, fate)
            t = tot[key]
            t[0] += 1; t[1] += cost; t[2] += cost - c["refund"]; t[3] += c["qty"] * deliveries
    n = len(games)
    print(f"{'tier':>4} {'fate':32s} {'n/game':>7} {'paid':>10} {'net':>10} {'unit-ticks':>10} {'net/unit':>8}")
    for (tier, fate), (cnt, paid, net, ut) in sorted(tot.items()):
        print(f"{tier:>4} {fate:32s} {cnt/n:7.1f} {paid/n:10,.0f} {net/n:10,.0f} {ut/n:10,.0f} {net/ut if ut else float('nan'):8.2f}")
