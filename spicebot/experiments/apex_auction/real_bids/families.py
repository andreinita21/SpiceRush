"""Item 3: per family and match, what the accepted bids reveal."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()

def family(name):
    for pre, fam in (("Stefan", "Stefan"), ("Diana", "Diana"), ("Ioan", "Ioan"), ("Andre", "Andrei"), ("Echipa", "Echipa"),
                     ("Octabot", "Octabot"), ("Erikobot", "Erikobot"), ("Byte", "Byte(own)"), ("Wildcard", "Wildcard"),
                     ("Bot ", "BotN"), ("Sniper", "Sniper"), ("Q Jumper", "QJumper"), ("Rival", "RivalLeader"), ("Moto", "Moto1")):
        if name.startswith(pre):
            return fam
    if name.endswith("House"):
        return "House"
    return "Greek"

def med(xs, fmt="{:.2f}"):
    return fmt.format(st.median(xs)) if xs else "-"

rows = []
for m in ms:
    for team in m.names:
        recs = []
        for r in m.rounds:
            mine = [(t, a) for t, tm, a, _ in r["bids"] if tm == team]
            if not mine:
                continue
            sid = r["store"]
            recs.append({
                "n": r["n"], "q": m.quality(sid), "cls": m.cls[sid], "cash": r["cash"][team], "slots": r["slots"][team],
                "max": mine[-1][1], "nb": len(mine), "first_late": r["end"] - mine[0][0], "last_late": r["end"] - mine[-1][0],
                "won": r["winner"] == team,
                "raised_after_outbid": any(any(t1 < t < t2 and tm != team for t, tm, _, _ in r["bids"]) for (t1, _), (t2, _) in zip(mine, mine[1:])),
            })
        won = [r for r in m.rounds if r["winner"] == team]
        rows.append({"m": m.key, "team": team, "fam": family(team), "recs": recs, "won": won, "rank": m.rank[team],
                     "spent": sum(r["price"] for r in won), "m_obj": m})

fams = {}
for x in rows:
    fams.setdefault(x["fam"], []).append(x)

only = sys.argv[1] if len(sys.argv) > 1 else None
for fam, xs in fams.items():
    if only and fam != only:
        continue
    print(f"=== {fam}")
    for x in xs:
        rc = x["recs"]
        m = x["m_obj"]
        if not rc:
            print(f"  {x['m']:4s} {short(x['team']):10s} rank {x['rank']:2d}: no accepted bid in any round; stores 0")
            continue
        top_first = [f"{r['max']/1000:.1f}k/q{r['q']:.0f}({100*r['max']/r['cash']:.0f}%{'W' if r['won'] else ''})" for r in rc if r["cls"] == "top" and r["slots"] == 2]
        top_second = [f"{r['max']/1000:.1f}k/q{r['q']:.0f}({100*r['max']/r['cash']:.0f}%{'W' if r['won'] else ''})" for r in rc if r["cls"] == "top" and r["slots"] == 1]
        rest_sh = [100 * r["max"] / r["cash"] for r in rc if r["cls"] == "rest"]
        top_sh = [100 * r["max"] / r["cash"] for r in rc if r["cls"] == "top"]
        buys = " then ".join(f"r{r['n']} q{m.quality(r['store']):.0f}{'T' if m.cls[r['store']]=='top' else ''} {r['price']}" for r in x["won"])
        print(f"  {x['m']:4s} {short(x['team']):10s} rank {x['rank']:2d}: rounds {len(rc):2d} bids/rd {sum(r['nb'] for r in rc)/len(rc):4.1f} early(>5s) {sum(1 for r in rc if r['first_late']>5):2d} multi {sum(1 for r in rc if r['nb']>1):2d} re-raise {sum(1 for r in rc if r['raised_after_outbid']):2d} "
              f"| last bid late: med {med([r['last_late'] for r in rc])} min {min(r['last_late'] for r in rc):.2f} winning {med([r['last_late'] for r in rc if r['won']])} "
              f"| %cash top med {med(top_sh, '{:.0f}')} max {max(top_sh, default=0):.0f}; rest med {med(rest_sh, '{:.1f}')} max {max(rest_sh, default=0):.0f} | spent {x['spent']} | {buys}")
        if top_first or top_second:
            print(f"        top stores, 2 slots: {' '.join(top_first) or '-'} | 1 slot: {' '.join(top_second) or '-'}")
