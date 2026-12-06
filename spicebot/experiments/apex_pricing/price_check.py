# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md, STATUS AT PAUSE)
import sys, csv, collections, bisect
from pathlib import Path
for d in sys.argv[1:]:
    d = Path(d)
    ch = collections.defaultdict(list)
    for r in csv.DictReader(open(d / "db/price_changes.csv", newline="", encoding="utf-8")):
        ch[int(r["STORE_ID"])].append((int(r["TICK"]), int(r["ID"]), int(r["PRICE"])))
    for v in ch.values(): v.sort()
    c = collections.Counter()
    ex = []
    for r in csv.DictReader(open(d / "stores_by_tick.csv", newline="", encoding="utf-8")):
        if not r["sold"] or int(float(r["sold"])) <= 0: continue
        sid, t = int(r["store_id"]), int(r["tick"])
        sold, rev = int(float(r["sold"])), int(float(r["revenue"]))
        real = rev / sold
        lst = ch.get(sid, [])
        def last(before):
            out = None
            for tick, _, price in lst:
                if tick < before: out = price
                else: break
            return out
        a, b = last(t), last(t + 1)
        col = int(float(r["price"])) if r["price"] else None
        c["n"] += 1
        c["changes<t ok"] += abs((a or -1) - real) < 1e-9
        c["changes<=t ok"] += abs((b or -1) - real) < 1e-9
        c["column ok"] += abs((col or -1) - real) < 1e-9
        c["integer"] += abs(real - round(real)) < 1e-9
        if abs((a or -1) - real) > 1e-9 and len(ex) < 6: ex.append((sid, t, real, a, b, col))
    print(d.name, dict(c)); print("   ", ex)
