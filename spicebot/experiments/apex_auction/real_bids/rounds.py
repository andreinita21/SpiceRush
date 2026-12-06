"""Item 1: per-match table of the rounds in order.  usage: rounds.py [g7|g12|g13|g17|all]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *


def round_row(m, r):
    sid = r["store"]
    best = {}
    for t, team, amt, _ in r["bids"]:
        best[team] = max(best.get(team, 0), amt)
    others = sorted(((a, t) for t, a in best.items() if t != r["winner"]), reverse=True)
    ru_amt, ru_team = others[0] if others else (0, None)
    free = [t for t in m.names if r["slots"][t] > 0]
    e50 = sum(1 for t in free if r["cash"][t] >= 50_000)
    e85 = sum(1 for t in free if r["cash"][t] >= 85_000)
    return {
        "n": r["n"], "sid": sid, "q": m.quality(sid), "nz": len(m.zones_of[sid]), "cls": m.cls[sid], "qrank": m.qrank[sid],
        "winner": r["winner"], "price": r["price"], "nbidders": len(best), "nbids": len(r["bids"]),
        "ru_amt": ru_amt, "ru_team": ru_team, "free": len(free), "e50": e50, "e85": e85,
        "wcash": r["cash"][r["winner"]] if r["winner"] else None,
        "wslot": (3 - r["slots"][r["winner"]]) if r["winner"] else None,
        "cust": m.customers(sid) if r["winner"] else 0.0,
    }


def table(m):
    print(f"== {m.key}  ({len(m.names)} teams; top = quality >= {m.top_cut:.0f}; T marks a top-quarter store)")
    print(" rd store   q z  winner         bid  %cash 1st/2nd  bidders bids  runner-up        ru_bid  free e50 e85  cust")
    for r in m.rounds:
        x = round_row(m, r)
        if not r["bids"]:
            print(f" {x['n']:2d} {x['sid']:4d} {x['q']:4.0f}{'T' if x['cls']=='top' else ' '}{x['nz']}  -- NO BID --                                   "
                  f"                  {x['free']:3d} {x['e50']:3d} {x['e85']:3d}")
            continue
        print(f" {x['n']:2d} {x['sid']:4d} {x['q']:4.0f}{'T' if x['cls']=='top' else ' '}{x['nz']}  {short(x['winner']):12s} {x['price']:6d} {100*x['price']/x['wcash']:5.1f}%  {x['wslot']}      "
              f"{x['nbidders']:3d}    {x['nbids']:3d}   {short(x['ru_team'] or '-'):12s} {x['ru_amt']:8d}   {x['free']:3d} {x['e50']:3d} {x['e85']:3d}  {x['cust']:4.0f}")


if __name__ == "__main__":
    want = sys.argv[1] if len(sys.argv) > 1 else "all"
    for m in load_all():
        if want in ("all", m.key):
            table(m)
