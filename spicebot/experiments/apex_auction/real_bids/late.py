"""Item 4 (per team): lateness of the decisive bid (the team's last bid in a round), pooled per family or per team."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()
by = {}
for m in ms:
    for r in m.rounds:
        last = {}
        for t, tm, a, _ in r["bids"]:
            last[tm] = (r["end"] - t, a)
        for tm, (late, a) in last.items():
            key = tm if len(sys.argv) > 1 and sys.argv[1] == "team" else family(tm)
            d = by.setdefault(key, {"all": [], "win": [], "big": [], "m": set()})
            d["all"].append(late)
            d["m"].add(m.key)
            if r["winner"] == tm:
                d["win"].append(late)
            if a >= 25000:
                d["big"].append(late)
print("family/team   matches        rounds  last-bid lateness q25/med/q75   | winning bids: n med min max | bids>=25k: n med min")
for k, d in sorted(by.items(), key=lambda kv: st.median(kv[1]["win"]) if kv[1]["win"] else 99):
    f = lambda xs: f"{len(xs):3d} {st.median(xs):5.2f} {min(xs):5.2f} {max(xs):5.2f}" if xs else "  0     -     -     -"
    print(f"{short(k):13s} {','.join(sorted(d['m'], key=lambda s: int(s[1:]))):14s} {len(d['all']):4d}   {quantile(d['all'],.25):5.2f}/{st.median(d['all']):5.2f}/{quantile(d['all'],.75):5.2f}          | {f(d['win'])} | {f(d['big'])[:15]}")
