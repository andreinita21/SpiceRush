"""Item 2: price structure per match."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from rounds import round_row
import statistics as st

ms = load_all()
THIRD = lambda n: 0 if n <= 13 else (1 if n <= 27 else 2)
TN = ["r1-13", "r14-27", "r28-40"]

def med(xs):
    return f"{st.median(xs):6.0f}" if xs else "     -"
def mean(xs):
    return f"{st.fmean(xs):6.0f}" if xs else "     -"

allrows = []
for m in ms:
    rows = [round_row(m, r) for r in m.rounds]
    for x in rows:
        x["m"] = m.key
    allrows += rows
    print(f"== {m.key}: total paid {sum(x['price'] for x in rows):,}; sold {sum(1 for x in rows if x['winner'])}/40; mean price sold {st.fmean(x['price'] for x in rows if x['winner']):.0f}")
    print("  class third  rounds nobid  win: median   mean    min    max | runner-up median  mean | <1000 <5000 <25000 (of sold)")
    for cls in ("top", "rest"):
        for th in (0, 1, 2, None):
            sel = [x for x in rows if x["cls"] == cls and (th is None or THIRD(x["n"]) == th)]
            sold = [x for x in sel if x["winner"]]
            p = [x["price"] for x in sold]
            ru = [x["ru_amt"] for x in sold]
            if not sel:
                continue
            lo = (f"{sum(1 for v in p if v<1000):2d}    {sum(1 for v in p if v<5000):2d}    {sum(1 for v in p if v<25000):2d}  /{len(p)}")
            print(f"  {cls:4s} {TN[th] if th is not None else 'all   ':7s} {len(sel):3d}   {len(sel)-len(sold):3d}       {med(p)} {mean(p)} {min(p) if p else 0:6d} {max(p) if p else 0:6d} |      {med(ru)} {mean(ru)} |  {lo}")
    # top store prices in order with e85/e50
    print("  top stores in order (rd:price/runner-up e85,e50): " + " ".join(
        f"r{x['n']}:{x['price']//1000}k/{x['ru_amt']//1000}k[{x['e85']},{x['e50']}]" for x in rows if x["cls"] == "top"))

print("== ALL four matches pooled")
for cls in ("top", "rest"):
    for th in (0, 1, 2, None):
        sel = [x for x in allrows if x["cls"] == cls and (th is None or THIRD(x["n"]) == th)]
        sold = [x for x in sel if x["winner"]]
        p = [x["price"] for x in sold]
        ru = [x["ru_amt"] for x in sold]
        print(f"  {cls:4s} {TN[th] if th is not None else 'all   ':7s} rounds {len(sel):3d} nobid {len(sel)-len(sold):2d}  win med {med(p)} mean {mean(p)} | ru med {med(ru)} mean {mean(ru)} | <1000 {sum(1 for v in p if v<1000):2d} <5000 {sum(1 for v in p if v<5000):2d} <25000 {sum(1 for v in p if v<25000):2d} /{len(p)}")
