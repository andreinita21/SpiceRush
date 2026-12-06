# ruff: noqa  (analysis script: python3 -I experiments/realfield/ladder_caps.py)
"""The caps of the Andrei ladder, read exactly from its opening bids.

The ladder opens a round with cap / 18 (Andrei 30%: cap / 15) in the first 0.1 s, so every opening bid
gives the cap of that round, also in the rounds it lost before reaching it and in those it won below it
(the highest accepted bid is only a lower bound there). Prints one line per opening bid (match, team,
round, store quality, two zones, stores held, cash, cap as a share of cash) and a least-squares fit of
log(cap / cash) = a + b log(quality) + c log(share of rounds left) for the first store, per match group.
"""
import collections, csv, datetime, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MATCHES = {"game12": "20261206-010602-game12-practice-fixed", "game13": "20261206-015024-game13-practice-base",
           "game17": "20261206-023059-game17-practice-base", "game20": "20261206-030035-game20-practice-base"}
LADDERS = {"game12": {"Andrei 70%": 18, "Andrei 30%": 15, "Andrei 20%": 18}, "game13": {"Andrei": 18},
           "game17": {"α": 18}, "game20": {"κ": 18}}


def ts(s):
    return datetime.datetime.fromisoformat(s.replace(" ", "T")[:26])


def openings(match):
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
    cash = collections.defaultdict(lambda: 100000); held = collections.Counter(); out = []
    n = len(rounds)
    for i, r in enumerate(rounds, 1):
        start = ts(r["START_TIME"])
        for b in sorted(bids[r["ID"]], key=lambda b: int(b["ID"])):
            team = teams[b["TEAM_ID"]]
            steps = LADDERS[match].get(team)
            if steps is None:
                continue
            sec = (ts(b["TIMESTAMP"]) - start).total_seconds()
            if sec < 0.3:  # the opening bid of the round
                cap = int(b["AMOUNT"]) * steps
                out.append(dict(match=match, team=team, round=i, q=nominal[r["STORE_ID"]] / best, two=len(sz[r["STORE_ID"]]) > 1,
                                held=held[team], cash=cash[team], share=cap / cash[team], left=(n - i + 1) / n, progress=(i - 1) / n))
            break_team = None
        if r["WINNER_TEAM_ID"]:
            w = teams[r["WINNER_TEAM_ID"]]; cash[w] -= int(r["WINNING_BID"]); held[w] += 1
    return out


def fit(points):
    # least squares for y = a + b x1 + c x2
    X = [(1.0, math.log(p["q"]), math.log(p["left"])) for p in points]
    y = [math.log(p["share"]) for p in points]
    k = 3
    A = [[sum(X[i][r] * X[i][c] for i in range(len(X))) for c in range(k)] for r in range(k)]
    v = [sum(X[i][r] * y[i] for i in range(len(X))) for r in range(k)]
    for col in range(k):  # Gauss-Jordan
        piv = max(range(col, k), key=lambda r: abs(A[r][col]))
        A[col], A[piv] = A[piv], A[col]; v[col], v[piv] = v[piv], v[col]
        for r in range(k):
            if r != col and A[col][col]:
                f = A[r][col] / A[col][col]
                A[r] = [A[r][c] - f * A[col][c] for c in range(k)]; v[r] -= f * v[col]
    coef = [v[i] / A[i][i] for i in range(k)]
    res = [y[i] - sum(coef[j] * X[i][j] for j in range(k)) for i in range(len(X))]
    sd = (sum(e * e for e in res) / max(1, len(res) - k)) ** 0.5
    return coef, sd


if __name__ == "__main__":
    groups = {"game12": ["game12"], "games13-20": ["game13", "game17", "game20"]}
    for name, ms in groups.items():
        pts = [p for m in ms for p in openings(m)]
        for p in pts:
            print(f"{p['match']} {p['team'][:10]:10s} R{p['round']:02d} q {p['q']:.2f}{'z' if p['two'] else ' '} held {p['held']} cash {p['cash']:6d} cap {p['share']:.2f} of cash")
        first = [p for p in pts if p["held"] == 0]
        if len(first) >= 4:
            (a, b, c), sd = fit(first)
            print(f"{name}: first store, {len(first)} openings: cap/cash = {math.exp(a):.3f} x q^{b:.2f} x left^{c:.2f}, sd {sd:.2f} in logs")
        second = [p for p in pts if p["held"] == 1]
        if second:
            print(f"{name}: second store, {len(second)} openings: cap/cash " + " ".join(f"{p['share']:.2f}@{p['progress']:.2f}" for p in second))
