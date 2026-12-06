import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

for m in load_all():
    nb = sum(len(r["bids"]) for r in m.rounds)
    print(f"== {m.key}: teams {len(m.names)} stores {len(m.stores)} zones {len(m.zones)} rounds {len(m.rounds)} bids {nb}")
    durs = [r["end"] - r["start"] for r in m.rounds]
    gaps = [b["end"] - a["end"] for a, b in zip(m.rounds, m.rounds[1:])]
    sgap = [b["start"] - a["end"] for a, b in zip(m.rounds, m.rounds[1:])]
    print(f"  round duration min {min(durs):.6f} max {max(durs):.6f}; end-to-end gap min {min(gaps):.4f} med {quantile(gaps,.5):.4f} max {max(gaps):.4f}; start-prev_end min {min(sgap):.4f} max {max(sgap):.4f}")
    print("  end-to-end gaps histogram:", sorted(collections.Counter(round(g, 2) for g in gaps).items()))
    nonmono = late = early = mism = overcash = noslot = ties = 0
    for r in m.rounds:
        prev = 0
        for t, team, amt, bid in r["bids"]:
            if amt <= prev:
                nonmono += 1
            prev = max(prev, amt)
            if t > r["end"]:
                late += 1
            if t < r["start"]:
                early += 1
            if amt > r["cash"][team]:
                overcash += 1
            if r["slots"][team] <= 0:
                noslot += 1
        if r["bids"]:
            top = max(r["bids"], key=lambda b: (b[2], -b[0]))
            if top[1] != r["winner"] or top[2] != r["price"]:
                mism += 1
                print("   mismatch", r["n"], top, r["winner"], r["price"])
            amts = [b[2] for b in r["bids"]]
            if amts.count(max(amts)) > 1:
                ties += 1
        else:
            if r["winner"]:
                mism += 1
        # order by bid id vs timestamp
        ids = [b[3] for b in r["bids"]]
        if ids != sorted(ids):
            print("   id order differs from time order in round", r["n"])
    print(f"  non-increasing bids {nonmono}, after end {late}, before start {early}, winner mismatch {mism}, above cash {overcash}, bid without slot {noslot}, tied tops {ties}")
    print(f"  no-bid rounds: {[r['n'] for r in m.rounds if not r['bids']]}; unsold stores {sum(1 for r in m.rounds if not r['winner'])}")
    print(f"  stores per team: {sorted(collections.Counter(2 - s for s in m.final_slots.values()).items())}; total paid {sum(r['price'] for r in m.rounds):,}")
    nz = collections.Counter(len(m.zones_of[s]) for s in m.stores)
    print(f"  stores by number of zones {dict(nz)}; top cut quality {m.top_cut:.1f}; n top {sum(1 for s in m.cls.values() if s=='top')}")
    qs = sorted((round(m.quality(s)) for s in m.stores), reverse=True)
    print("  qualities:", qs)
