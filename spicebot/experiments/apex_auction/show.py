import json, sys
from collections import defaultdict
d = json.load(open(sys.argv[1]))
which = int(sys.argv[2]) if len(sys.argv) > 2 else 0
g = d[which]
focus = g["focus"]
print("focus", focus)
ms = sorted(((v[0], t, v[1], v[2]) for t, v in g["ms"].items()), reverse=True)
for tot, t, calls, mx in ms[:8]:
    print(f"  {t:28s} {tot:8.0f} ms in {calls} calls, max {mx:.0f} ms")
pop = {int(k): v for k, v in g["pop"].items()}
zst = {int(k): v for k, v in g["zstores"].items()}
cash = defaultdict(lambda: 100000)
owned = defaultdict(int)
for i, r in enumerate(g["rounds"], 1):
    naive = sum(pop[z] / len(zst[z]) for z in r["zones"])
    bids = sorted(r["bids"], key=lambda b: -b[1])
    top = [(b[0][:14], b[1], "F" if b[2] else "e") for b in bids[:5]]
    rival_top = max((b[1] for b in r["bids"] if b[0] != focus), default=0)
    mark = " <== FOCUS" if r["winner"] == focus else ""
    print(f"{i:2d} store {r['store']:2d} z{r['zones']} naive {naive:4.0f} price {r['price']:6d} win {str(r['winner'])[:16]:16s} rivalmax {rival_top:6d} {top}{mark}")
print({t: (round(c), g["paid"][t], g["stores"][t]) for t, c in sorted(g["customers"].items(), key=lambda kv: -kv[1])})
