# ruff: noqa  (analysis script of the apex supply work; see docs/apex/supply.md)
"""Pool the cash curve of cashcurve.py over cells (paired per game), from its cache.

    cd spicebot; python experiments/apex_supply/cashpool.py cache=DIR seed=supply-confirm-cash1 games=4 \
        cells=a:b:seq,... arms='{"v3": {...spec...}, "supply2": [{...spec...}, "n2"]}'
"""
import json, sys, statistics, itertools
from pathlib import Path
sys.path.insert(0, '.'); sys.path.insert(0, 'experiments/apex_supply')
from cashcurve import _key
S = Path(dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a).get("cache", "cashcache"))
args = dict(a.split("=", 1) for a in sys.argv[1:])
seed = args.get("seed", "supply-confirm-cash1")
games = int(args.get("games", 4))
cells = args.get("cells", "arena20:sunday40:seq,strong19:generated:seq,openai2:sunday40:seq").split(",")
arms = json.loads(args.get("arms", '{"v3": {"kind":"spicebot","strategy":"enhanced_v3"}, "supply": {"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}}'))
levels = [5000, 8000, 15000, 25000, 40000, 60000]
def ci(v):
    m = statistics.fmean(v); return m, 1.96 * statistics.stdev(v) / len(v) ** 0.5
def load(spec, cell, i, lv):
    # An arm may be [spec, tag]: the tag (CASH_TAG of its cashcurve run) keeps two codes of one spec apart.
    import os
    tag = ""
    if isinstance(spec, list):
        spec, tag = spec
    os.environ["CASH_TAG"] = tag
    p = S / (_key(spec, cell, 500, seed, i, lv) + ".json")
    if not p.is_file(): return None
    r = json.loads(p.read_text()); return None if "error" in r else r
def at(r, w): return r["final_score"] if w == "end" else r["score"][w]
for name, spec in arms.items():
    rows = {}
    for cell in cells:
        for i in range(games):
            rs = {lv: load(spec, cell, i, lv) for lv in [None] + levels}
            if all(rs.values()): rows[(cell, i)] = rs
    print(f"\n{name}: {len(rows)} games pooled over {len(cells)} cells, seed {seed}")
    for w in ("end", "200", "100"):
        loss = []
        for lv in levels:
            m, c = ci([at(rs[lv], w) / at(rs[None], w) - 1 for rs in rows.values()])
            loss.append(f"{lv // 1000}k {100 * m:+.1f}% ± {100 * c:.1f}")
        print(f"  score at {w:>3s} against the natural cash: " + "; ".join(loss))
    for w in ("end", "200", "100"):
        sl = []
        for lo, hi in itertools.pairwise(levels):
            m, c = ci([(at(rs[hi], w) - at(rs[lo], w)) / (hi - lo) for rs in rows.values()])
            sl.append(f"{lo // 1000}-{hi // 1000}k {m:.2f} ± {c:.2f}")
        print(f"  worth of a credit, score at {w:>3s}: " + "; ".join(sl))
    for w in ("end", "200"):
        sl = []
        for lo, hi in ((5000, 15000), (15000, 40000), (25000, 60000)):
            m, c = ci([(at(rs[hi], w) - at(rs[lo], w)) / (hi - lo) for rs in rows.values()])
            sl.append(f"{lo // 1000}-{hi // 1000}k {m:.2f} ± {c:.2f}")
        print(f"  wide segments, score at {w:>3s}: " + "; ".join(sl))
    p1 = {lv: statistics.fmean((rs[lv]["score"]["30"] - rs[lv]["start_cash"]) / 30 for rs in rows.values()) for lv in levels}
    p2 = {lv: statistics.fmean((rs[lv]["score"]["60"] - rs[lv]["score"]["30"]) / 30 for rs in rows.values()) for lv in levels}
    print("  profit per tick t1-30 / t31-60: " + "; ".join(f"{lv // 1000}k {p1[lv]:,.0f} / {p2[lv]:,.0f}" for lv in levels))
    print("  dry ticks (cash < 500 after a tick), games with any: " + "; ".join(
        f"{lv // 1000}k {sum(rs[lv]['dry_ticks'] for rs in rows.values())}/{sum(rs[lv]['dry_ticks'] > 0 for rs in rows.values())}" for lv in levels))
for (n0, s0), (n1, s1) in itertools.combinations(arms.items(), 2):
    out = []
    for lv in [None] + levels:
        v = []
        for cell in cells:
            for i in range(games):
                a, b = load(s0, cell, i, lv), load(s1, cell, i, lv)
                if a and b: v.append(b["final_score"] / a["final_score"] - 1)
        m, c = ci(v); out.append(f"{'natural' if lv is None else f'{lv // 1000}k'} {100 * m:+.1f}% ± {100 * c:.1f}")
    print(f"\n{n1} against {n0} at the same cash, pooled: " + "; ".join(out))
