"""Probe one family's bids against the standing high seen some time before each bid.  usage: probe.py PREFIX [lead]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

ms = load_all()
pre = sys.argv[1]
for m in ms:
    for r in m.rounds:
        for t, tm, a, _ in r["bids"]:
            if not tm.startswith(pre):
                continue
            sid = r["store"]
            his = []
            for lead in (0.0, 0.25, 0.5, 1.0):
                h = max((x[2] for x in r["bids"] if x[0] < t - lead and x[1] != tm), default=0)
                his.append(h)
            own_prev = max((x[2] for x in r["bids"] if x[0] < t and x[1] == tm), default=0)
            sold_now = {rr["store"]: rr["winner"] for rr in m.rounds if rr["n"] < r["n"]}
            # customers if only stores sold so far (plus this one) share the zones
            own = dict(sold_now); own[sid] = "x"
            cust_now = m.customers(sid, own)
            ratios = " ".join(f"{a/h:7.4f}" if h else "    inf" for h in his)
            print(f"{m.key} r{r['n']:02d} {short(tm):10s} q{m.quality(sid):6.1f}{'T' if m.cls[sid]=='top' else ' '} z{len(m.zones_of[sid])} cust_now {cust_now:6.1f} cash {r['cash'][tm]:6d} s{r['slots'][tm]} bid {a:6d} @{r['end']-t:5.2f} ownprev {own_prev:6d} | rival hi at bid/-.25/-.5/-1: {his[0]:6d} {his[1]:6d} {his[2]:6d} {his[3]:6d} | ratio {ratios} | bid/q {a/m.quality(sid):6.1f} bid/cash {a/r['cash'][tm]:.4f} {'W' if r['winner']==tm and a==r['price'] else ''}")
