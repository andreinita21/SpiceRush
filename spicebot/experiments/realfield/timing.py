# ruff: noqa  (analysis script: python3 -I experiments/realfield/timing.py [game ...] [--team substring])
"""When the late buyers buy: for every game and every team, each round it bid in, with the round's
place in the auction, the store (customers at equal split, quality, zones), what the team held and had,
its highest accepted bid as a share of its cash, when in the round it bid (first and last second), the
highest rival bid before its first bid, and who won at what price. Then, per team, the rounds of its two
purchases. Only accepted bids are logged by the server: a bid below the visible price is invisible.
"""
import collections, csv, datetime, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MATCHES = {"game7": "20261205-234255-game7-practice-fixed", "game12": "20261206-010602-game12-practice-fixed",
           "game13": "20261206-015024-game13-practice-base", "game17": "20261206-023059-game17-practice-base",
           "game20": "20261206-030035-game20-practice-base"}


def ts(s):
    return datetime.datetime.fromisoformat(s.replace(" ", "T")[:26])


def load(match):
    D = os.path.join(ROOT, "battles", "exports", MATCHES[match])
    rows = lambda n: list(csv.DictReader(open(f"{D}/{n}", newline="", encoding="utf-8")))
    teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
    zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
    zs, sz = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows("db/zone_stores.csv"):
        zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
    nominal = {s: sum(zones[z] / len(zs[z]) for z in sz[s]) for s in sz}
    best = max(nominal.values())
    rounds = sorted(rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"]))
    bids = collections.defaultdict(list)
    for b in rows("db/auction_bids.csv"):
        bids[b["ROUND_ID"]].append(b)
    out = []  # one record per (round, team that bid)
    cash = collections.defaultdict(lambda: 100000); held = collections.Counter(); bought = collections.defaultdict(list)
    n = len(rounds)
    for i, r in enumerate(rounds, 1):
        start = ts(r["START_TIME"])
        bs = sorted(bids[r["ID"]], key=lambda b: int(b["ID"]))
        winner = teams.get(r["WINNER_TEAM_ID"]) if r["WINNER_TEAM_ID"] else None
        price = int(r["WINNING_BID"] or 0) if winner else 0
        per = collections.defaultdict(list)
        high_before = {}
        top = 0
        for b in bs:
            t = teams[b["TEAM_ID"]]
            if t not in per:
                high_before[t] = top
            per[t].append(b)
            top = max(top, int(b["AMOUNT"]))
        sid = r["STORE_ID"]
        for t, mine in per.items():
            amt = max(int(x["AMOUNT"]) for x in mine)
            out.append(dict(round=i, progress=(i - 1) / n, team=t, n=nominal[sid], q=nominal[sid] / best, zones=len(sz[sid]),
                            held=held[t], cash=cash[t], amount=amt, share=amt / max(1, cash[t]),
                            first=(ts(mine[0]["TIMESTAMP"]) - start).total_seconds(), last=(ts(mine[-1]["TIMESTAMP"]) - start).total_seconds(),
                            before=high_before[t], bids=len(mine), won=winner == t, winner=winner, price=price))
        if winner:
            cash[winner] -= price; held[winner] += 1; bought[winner].append((i, nominal[sid] / best, len(sz[sid]), price))
    return out, bought, n


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    team_filter = sys.argv[sys.argv.index("--team") + 1] if "--team" in sys.argv else ""
    games = [a for a in args if a in MATCHES] or list(MATCHES)
    for g in games:
        recs, bought, n = load(g)
        print(f"== {g} ({n} rounds)")
        for team in sorted({r["team"] for r in recs}):
            if team_filter and team_filter not in team:
                continue
            mine = [r for r in recs if r["team"] == team]
            buys = " ".join(f"R{i:02d}(q{q:.2f}{'z' if z > 1 else ''} {p:,})" for i, q, z, p in bought.get(team, []))
            print(f"{team}: bought {buys}")
            for r in mine:
                print(f"   R{r['round']:02d} p{r['progress']:.2f} q{r['q']:.2f}{'z' if r['zones'] > 1 else ' '} held {r['held']} cash {r['cash']:6d}"
                      f" bid {r['amount']:6d} ({100 * r['share']:4.1f}%) at {r['first']:4.1f}-{r['last']:4.1f}s n{r['bids']:<2d} over {r['before']:6d}"
                      f" | {'WON' if r['won'] else 'lost to ' + str(r['winner'])[:12]} at {r['price']:,}")
