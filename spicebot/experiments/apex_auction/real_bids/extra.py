"""Extra numbers for item 7."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()
LOOK = 0.45
rows = []
for m in ms:
    one = sorted(m.quality(s) for s in m.stores if len(m.zones_of[s]) == 1)
    med1 = st.median(one)
    for r in m.rounds:
        sid = r["store"]
        vis = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - LOOK), default=0)
        late_raiser = family(r["winner"]) if r["bids"] and r["end"] - r["bids"][-1][0] < LOOK else None
        rows.append({"m": m.key, "n": r["n"], "cls": m.cls[sid], "nz": len(m.zones_of[sid]), "q": m.quality(sid), "price": r["price"], "vis": vis,
                     "upper1": len(m.zones_of[sid]) == 1 and m.quality(sid) >= med1, "late": late_raiser, "med1": med1, "sold": bool(r["winner"])})
print("one-zone stores, upper half by quality within the map (median one-zone quality: " + ", ".join(f"{m.key} {st.median(sorted(m.quality(s) for s in m.stores if len(m.zones_of[s]) == 1)):.0f}" for m in ms) + ")")
for m in ms:
    sel = [x for x in rows if x["m"] == m.key and x["upper1"]]
    p = sorted(x["price"] for x in sel)
    print(f"  {m.key}: n {len(sel)} prices {p}  <=5k {sum(1 for v in p if v <= 5000)} <=15k {sum(1 for v in p if v <= 15000)}")
sel = [x for x in rows if x["upper1"]]
print(f"  all: n {len(sel)}; a bid of X above every recorded bid: " + " ".join(f"{X}:{sum(1 for x in sel if X > x['price'])}" for X in (1000, 5000, 10000, 15000, 20000, 30000, 45000)))
for lab, cond in (("rest stores, view at -0.45 s < 1000", lambda x: x["cls"] == "rest" and x["vis"] < 1000),
                  ("rest stores, view at -0.45 s < 5000", lambda x: x["cls"] == "rest" and x["vis"] < 5000),
                  ("rest stores, view at -0.45 s 5000-24999", lambda x: x["cls"] == "rest" and 5000 <= x["vis"] < 25000),
                  ("rest stores, view at -0.45 s >= 25000", lambda x: x["cls"] == "rest" and x["vis"] >= 25000),
                  ("one-zone stores, view < 5000", lambda x: x["nz"] == 1 and x["vis"] < 5000)):
    sel = [x for x in rows if cond(x)]
    print(f"{lab}: n {len(sel)}; bid X at -0.12 s above the final: " + " ".join(f"{X}:{sum(1 for x in sel if X > x['price'])}" for X in (1000, 2500, 5000, 7500, 10000, 15000, 25000)) +
          f"; final/view>=5k: median final {st.median([x['price'] for x in sel]):.0f}")
    for m in ms:
        s2 = [x for x in sel if x["m"] == m.key]
        if s2:
            print(f"      {m.key}: n {len(s2)} " + " ".join(f"{X}:{sum(1 for x in s2 if X > x['price'])}" for X in (1000, 5000, 10000, 15000)))
# who makes the winning bid after the look
late = collections.Counter(x["late"] for x in rows if x["late"])
print("winning bid landed inside the last 0.45 s, by family: " + ", ".join(f"{k} {v}" for k, v in late.most_common()) + f" (total {sum(late.values())})")
late_top = collections.Counter(x["late"] for x in rows if x["late"] and x["cls"] == "top")
print("  of which top stores: " + ", ".join(f"{k} {v}" for k, v in late_top.most_common()) + f" (total {sum(late_top.values())})")
# purchases >= 50k per match, and number of teams that ever bid >= 50k
for m in ms:
    big = [r for r in m.rounds if r["price"] >= 50000]
    ever = {tm for r in m.rounds for _, tm, a, _ in r["bids"] if a >= 50000}
    ever70 = {tm for r in m.rounds for _, tm, a, _ in r["bids"] if a >= 70000}
    print(f"  {m.key}: purchases >=50k: {len(big)} (>=70k: {sum(1 for r in m.rounds if r['price']>=70000)}); teams that ever bid >=50k: {len(ever)}, >=70k: {len(ever70)}; last >=50k purchase in round {max(r['n'] for r in big)}; "
          f"teams with 0/1/2 stores: {sum(1 for t in m.names if m.final_slots[t]==2)}/{sum(1 for t in m.names if m.final_slots[t]==1)}/{sum(1 for t in m.names if m.final_slots[t]==0)}; cash left unspent total {sum(m.final_cash.values()):,}")
# min increment and min bid
inc = min(b2[2] - b1[2] for m in ms for r in m.rounds for b1, b2 in zip(r["bids"], r["bids"][1:]))
print("smallest raise between consecutive accepted bids:", inc, "| smallest accepted bid:", min(b[2] for m in ms for r in m.rounds for b in r["bids"]))
# first-price overpay: winning bid minus runner-up team's best
ov = []
for m in ms:
    for r in m.rounds:
        if not r["bids"]:
            continue
        best = {}
        for t, tm, a, _ in r["bids"]:
            best[tm] = max(best.get(tm, 0), a)
        ru = max((a for tm, a in best.items() if tm != r["winner"]), default=0)
        ov.append((r["price"] - ru, r["price"], m.cls[r["store"]]))
for cls in ("top", "rest"):
    d = [x[0] for x in ov if x[2] == cls]
    rel = [x[0] / x[1] for x in ov if x[2] == cls and x[1] > 0]
    print(f"winner's bid minus runner-up team's best, {cls}: n {len(d)} q25 {quantile(d,.25):.0f} median {quantile(d,.5):.0f} q75 {quantile(d,.75):.0f} max {max(d)}; as share of the price: median {100*quantile(rel,.5):.0f}%; sole bidder rounds: {sum(1 for x in ov if x[2]==cls and x[0]==x[1])}")
