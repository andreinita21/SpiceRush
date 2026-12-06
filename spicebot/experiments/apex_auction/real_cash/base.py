"""Loader for the four match exports (read-only). Standard library only."""
import collections
import csv
import json
import os

ROOT = "/home/razvan/SpiceRush/spicebot/battles/exports"
MATCHES = [
    ("g7", "20261205-234255-game7-practice-fixed"),
    ("g12", "20261206-010602-game12-practice-fixed"),
    ("g13", "20261206-015024-game13-practice-base"),
    ("g17", "20261206-023059-game17-practice-base"),
]


def rows(d, name):
    with open(os.path.join(ROOT, d, name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load(d):
    M = {}
    M["dir"] = d
    teams = {r["ID"]: r["NAME"] for r in rows(d, "db/teams.csv")}
    zones = {r["ID"]: int(r["POPULATION"]) for r in rows(d, "db/zones.csv")}
    zs = collections.defaultdict(list)
    sz = collections.defaultdict(list)
    for r in rows(d, "db/zone_stores.csv"):
        zs[r["ZONE_ID"]].append(r["STORE_ID"])
        sz[r["STORE_ID"]].append(r["ZONE_ID"])
    stores = {r["ID"]: r for r in rows(d, "db/stores.csv")}
    owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
    rounds = sorted(rows(d, "db/auction_rounds.csv"), key=lambda r: int(r["ID"]))
    paid = collections.Counter()
    price_of = {}
    win_of = {}
    for i, r in enumerate(rounds, 1):
        if r["WINNER_TEAM_ID"]:
            t = teams[r["WINNER_TEAM_ID"]]
            paid[t] += int(r["WINNING_BID"])
            price_of[r["STORE_ID"]] = (int(r["WINNING_BID"]), i)
            win_of[r["STORE_ID"]] = t
    res = {r["TEAM_NAME"]: r for r in rows(d, "db/team_results.csv")}
    tbt = collections.defaultdict(dict)
    for r in rows(d, "teams_by_tick.csv"):
        tbt[r["team"]][int(r["tick"])] = dict(
            score=float(r["score"]), balance=float(r["balance"]), rev=float(r["total_revenue"]),
            outposts=int(r["outposts"] or 0), stock=int(float(r["stock_units"] or 0)))

    def nsold(z):
        return sum(1 for s in zs[z] if owner[s])

    def cust0(sid):
        return sum(zones[z] / nsold(z) for z in sz[sid])

    M.update(teams=teams, zones=zones, zs=zs, sz=sz, stores=stores, owner=owner, rounds=rounds,
             paid=paid, price_of=price_of, win_of=win_of, res=res, tbt=tbt, cust0=cust0, nsold=nsold)
    T = []
    names = sorted(res, key=lambda n: -int(res[n]["FINAL_SCORE"]))
    for rank, n in enumerate(names, 1):
        my = [sid for sid, o in owner.items() if o == n]
        T.append(dict(team=n, rank=rank, score=int(res[n]["FINAL_SCORE"]), paid=paid[n], cash0=100000 - paid[n],
                      stores=len(my), cl0=sum(cust0(s) for s in my), my=my,
                      zones1=sum(1 for s in my if len(sz[s]) == 1), zones2=sum(1 for s in my if len(sz[s]) > 1),
                      bal_end=int(res[n]["BALANCE"]), rev_end=int(res[n]["TOTAL_REVENUE"]),
                      inv=int(res[n]["INVENTORY_VALUE"]), refund=int(res[n]["CONTRACT_REFUND_VALUE"]),
                      status=res[n]["CLASSIFICATION_STATUS"], dsq=res[n]["DSQ_REASON"], active=res[n]["ACTIVE"]))
    M["T"] = T
    M["game"] = json.load(open(os.path.join(ROOT, d, "game.json")))["status"]
    return M


def all_matches():
    return [(k, load(d)) for k, d in MATCHES]
