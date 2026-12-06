"""Per team: overview (mode 'ov') or bid-by-bid dump (mode 'dump NAMEPREFIX [match]')."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

ms = load_all()


def team_rounds(m, team):
    """rounds in which the team placed at least one accepted bid"""
    out = []
    for r in m.rounds:
        mine = [(t, a) for t, tm, a, _ in r["bids"] if tm == team]
        if mine:
            out.append((r, mine))
    return out


def overview():
    print("match team          rank rounds bids  won  spent   1st: rd q(cls) price   2nd: rd q(cls) price   maxbid  last-bid lateness med/min (s)")
    for m in ms:
        for team in sorted(m.names, key=lambda t: m.rank[t]):
            tr = team_rounds(m, team)
            won = [r for r in m.rounds if r["winner"] == team]
            nb = sum(len(mine) for _, mine in tr)
            lates = [r["end"] - mine[-1][0] for r, mine in tr]
            w = ""
            for r in won:
                w += f"  r{r['n']:02d} {m.quality(r['store']):3.0f}{'T' if m.cls[r['store']]=='top' else ' '} {r['price']:6d}"
            w = w.ljust(34)
            mx = max((a for _, mine in tr for _, a in mine), default=0)
            lt = f"{quantile(lates,.5):5.2f}/{min(lates):5.2f}" if lates else "    -"
            print(f"{m.key:4s} {short(team):13s} {m.rank[team]:3d}  {len(tr):3d}  {nb:4d}   {len(won)}  {sum(r['price'] for r in won):6d} {w} {mx:6d}   {lt}")


def dump(prefix, only=None):
    for m in ms:
        if only and m.key != only:
            continue
        for team in m.names:
            if not team.startswith(prefix):
                continue
            print(f"--- {m.key} {team} (rank {m.rank[team]})")
            for r, mine in team_rounds(m, team):
                sid = r["store"]
                segs = []
                for t, a in mine:
                    prev = max((x[2] for x in r["bids"] if x[0] < t), default=0)
                    prev_team = next((x[1] for x in reversed(r["bids"]) if x[0] < t), None)
                    segs.append(f"{a}@{r['end']-t:.2f}(hi {prev}{'*' if prev_team==team else ''})")
                if len(segs) > 6:
                    segs = segs[:3] + [f"..{len(segs)-6} more.."] + segs[-3:]
                res = "WON" if r["winner"] == team else f"lost to {short(r['winner'])} {r['price']}"
                print(f"  r{r['n']:02d} q{m.quality(sid):3.0f}{'T' if m.cls[sid]=='top' else ' '} cash {r['cash'][team]:6d} slots {r['slots'][team]} | " + " ".join(segs) + f" | {res}")


if __name__ == "__main__":
    if sys.argv[1] == "ov":
        overview()
    else:
        dump(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
