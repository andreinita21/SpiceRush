"""Item 2b: quiet rounds (no bid, or won under 5,000) and what public data said beforehand."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from rounds import round_row
import statistics as st

ms = load_all()
rows = []
for m in ms:
    prev_rest = None
    for r in m.rounds:
        x = round_row(m, r)
        x["m"] = m.key
        x["quiet"] = (not r["bids"]) or r["price"] < 5000
        x["vis045"] = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - 0.45), default=0)
        x["vis100"] = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - 1.0), default=0)
        x["vis200"] = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - 2.0), default=0)
        x["band"] = "top10" if x["qrank"] <= 10 else ("11-20" if x["qrank"] <= 20 else ("21-30" if x["qrank"] <= 30 else "31-40"))
        x["prev_rest_quiet"] = prev_rest
        if x["cls"] == "rest":
            prev_rest = x["quiet"]
        rows.append(x)

def frac(sel, key=lambda x: x["quiet"]):
    return f"{sum(1 for x in sel if key(x)):2d}/{len(sel):2d}"

print("quiet = no bid or price < 5000.  per match: " + "  ".join(f"{m.key} {frac([x for x in rows if x['m']==m.key])} (nobid {sum(1 for x in rows if x['m']==m.key and not x['winner'])})" for m in ms))
for m in ms:
    print(f" {m.key} quiet rounds: " + " ".join(f"r{x['n']}(q{x['q']:.0f},{x['price'] if x['winner'] else 'none'})" for x in rows if x["m"] == m.key and x["quiet"]))
print("by quality band (rank in the map), all matches:   " + "  ".join(f"{b}: {frac([x for x in rows if x['band']==b])}" for b in ("top10", "11-20", "21-30", "31-40")))
for m in ms:
    print(f"   {m.key}: " + "  ".join(f"{b}: {frac([x for x in rows if x['band']==b and x['m']==m.key])}" for b in ("top10", "11-20", "21-30", "31-40")))
print("by zones: " + "  ".join(f"{z}-zone: {frac([x for x in rows if x['nz']==z])}" for z in (1, 2)) + "   2-zone non-top: " + frac([x for x in rows if x['nz']==2 and x['cls']=='rest']))
print("rest stores by third: " + "  ".join(f"{lab}: {frac([x for x in rows if x['cls']=='rest' and lo<=x['n']<=hi])}" for lab, lo, hi in (("r1-13", 1, 13), ("r14-27", 14, 27), ("r28-40", 28, 40))))
print("rest stores by e50 at open: " + "  ".join(f"e50 {lab}: {frac([x for x in rows if x['cls']=='rest' and lo<=x['e50']<=hi])}" for lab, lo, hi in ((">=15", 15, 99), ("10-14", 10, 14), ("5-9", 5, 9), ("0-4", 0, 4))))
print("rest stores by free-slot teams: " + "  ".join(f"free {lab}: {frac([x for x in rows if x['cls']=='rest' and lo<=x['free']<=hi])}" for lab, lo, hi in ((">=17", 17, 99), ("12-16", 12, 16), ("7-11", 7, 11), ("0-6", 0, 6))))
print("rest stores: quiet after a quiet previous rest round: " + frac([x for x in rows if x['cls']=='rest' and x['prev_rest_quiet'] is True]) + "   after a non-quiet one: " + frac([x for x in rows if x['cls']=='rest' and x['prev_rest_quiet'] is False]))
for m in ms:
    print(f"   {m.key}: after quiet {frac([x for x in rows if x['m']==m.key and x['cls']=='rest' and x['prev_rest_quiet'] is True])}  after non-quiet {frac([x for x in rows if x['m']==m.key and x['cls']=='rest' and x['prev_rest_quiet'] is False])}")
# what the standing bid says shortly before the end
for lab in ("vis200", "vis100", "vis045"):
    sel = [x for x in rows if x["cls"] == "rest"]
    low = [x for x in sel if x[lab] < 5000]
    hi = [x for x in sel if x[lab] >= 5000]
    print(f"rest stores, standing bid {lab[3]}.{lab[4:]} s before end < 5000: {len(low)} rounds, of which final < 5000 or none: {frac(low)}; final >= 25000: {frac(low, lambda x: x['price'] >= 25000)}; final median {st.median([x['price'] for x in low]):.0f}")
sel = [x for x in rows if x["cls"] == "top"]
for lab in ("vis200", "vis100", "vis045"):
    low = [x for x in sel if x[lab] < 25000]
    print(f"top stores, standing bid {lab[3]}.{lab[4:]} s before end < 25000: {len(low)} of 40; their finals: {sorted(x['price'] for x in low)}")
# non-quiet rest rounds: who paid >= 25000 for a non-top store
big = [x for x in rows if x["cls"] == "rest" and x["price"] >= 25000]
print(f"rest stores sold for >= 25000: {len(big)} of 120: " + " ".join(f"{x['m']}r{x['n']}q{x['q']:.0f}:{short(x['winner'])}:{x['price']//1000}k(ru {x['ru_amt']//1000}k)" for x in big))
