import json, sys, statistics as st
import bench
from arena.core import merged_params

def arm(spec, cell, i, seed="auction-dev", ticks=500, extra=None):
    key = bench._key(spec, cell, ticks, seed, i, extra or {})
    p = bench.CACHE / (key + ".json")
    return json.loads(p.read_text()) if p.is_file() else None

cells = sys.argv[1].split(",")
burns = [int(x) for x in sys.argv[2].split(",")]
n = int(sys.argv[3])
base_spec = {"kind": "spicebot", "strategy": "enhanced_v3"}
rows = []
for cell in cells:
    for i in range(n):
        a = arm(base_spec, cell, i)
        if not a: continue
        left = round((1 - a["paid"]) * 100000)
        out = [cell.split(":")[0][:8], i, left, a["customers"], a["score"]]
        for b in burns:
            r = arm({**base_spec, "burn": b}, cell, i)
            out.append(None if r is None else r["score"] - a["score"])
        rows.append(out)
rows.sort(key=lambda r: r[2])
print("cell      g  left_cash  cust   score   " + "  ".join(f"d({b:+d})" for b in burns))
for r in rows:
    print(f"{r[0]:8} {r[1]:2d} {r[2]:8d} {r[3]:6.0f} {r[4]:9d}  " + "  ".join("    -    " if d is None else f"{d:+9d}" for d in r[5:]))
for j, b in enumerate(burns):
    ds = [r[5 + j] for r in rows if r[5 + j] is not None]
    if ds:
        print(f"burn {b:+6d}: mean dscore {st.mean(ds):+10.0f}  per credit {st.mean(ds)/b:+.2f}  median per credit {st.median(ds)/b:+.2f}  n {len(ds)}")
