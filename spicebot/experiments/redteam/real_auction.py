# ruff: noqa  (one-off analysis of a practice-match export: python3 -I real_auction.py <export dir> [team names])
"""Auction of an exported match: per round the winner, the price, every bidder's top bid and when."""
import csv, sys, json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

root = Path(sys.argv[1])
focus = sys.argv[2].split(",") if len(sys.argv) > 2 else []
def rows(name):
    with open(root / "db" / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
teams = {r["ID"]: r["NAME"] for r in rows("teams.csv")}
stores = {r["ID"]: r for r in rows("stores.csv")}
zones = {r["ID"]: r for r in rows("zones.csv")}
zs = defaultdict(list); sz = defaultdict(list)
for r in rows("zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
rounds = rows("auction_rounds.csv")
bids = defaultdict(list)
for b in rows("auction_bids.csv"):
    bids[b["ROUND_ID"]].append(b)
def ts(s):
    return datetime.fromisoformat(s)
owner = {r["STORE_ID"]: r["WINNER_TEAM_ID"] for r in rounds}
def cust(sid):
    tot = 0.0
    for z in sz[sid]:
        sold = [s for s in zs[z] if owner.get(s)]
        tot += int(zones[z]["POPULATION"]) / max(1, len(sold))
    return tot
print(f"{'#':>2} {'store':>5} {'cust':>5} {'winner':<16} {'price':>7} {'outcome':<11} bidders (top bid @ seconds before the end; * = placed in the last 0.6 s)")
spent = defaultdict(int); won = defaultdict(list)
order = sorted(rounds, key=lambda r: r["START_TIME"])
for i, r in enumerate(order, 1):
    end = ts(r["END_TIME"])
    top = {}
    for b in sorted(bids[r["ID"]], key=lambda b: b["TIMESTAMP"]):
        t = (end - ts(b["TIMESTAMP"])).total_seconds()
        top[b["TEAM_ID"]] = (int(b["AMOUNT"]), t)
    w = r["WINNER_TEAM_ID"]
    line = ", ".join(f"{teams.get(t, t)[:12]} {a:,}@{sec:.1f}{'*' if sec < 0.6 else ''}" for t, (a, sec) in sorted(top.items(), key=lambda kv: -kv[1][0])[:6])
    price = int(r["WINNING_BID"] or 0)
    if w:
        spent[w] += price; won[w].append((i, r["STORE_ID"], price, cust(r["STORE_ID"])))
    print(f"{i:>2} {r['STORE_ID']:>5} {cust(r['STORE_ID']):5.0f} {teams.get(w, '-')[:16]:<16} {price:>7,} {r['WIN_OUTCOME'] or '-':<11} {line}")
print()
res = {r["TEAM_NAME"]: r for r in rows("team_results.csv")}
print("team: final score | stores (round, customers, price) | share of budget on the dearest store")
for t, lst in sorted(won.items(), key=lambda kv: -int(res[teams[kv[0]]]["FINAL_SCORE"])):
    name = teams[t]
    dear = max(p for _, _, p, _ in lst)
    print(f"  {name:<16} {int(res[name]['FINAL_SCORE']):>9,} | " + "; ".join(f"r{i} {c:.0f}c {p:,}" for i, s, p, c in lst) + f" | {dear/1000:.0f}%")
# who bid against whom among the named teams
if focus:
    ids = [t for t, n in teams.items() if n in focus]
    print("\nrounds in which two or more of", focus, "bid:")
    for i, r in enumerate(order, 1):
        inround = {b["TEAM_ID"] for b in bids[r["ID"]]} & set(ids)
        if len(inround) >= 2:
            print("  round", i, "store", r["STORE_ID"], "winner", teams.get(r["WINNER_TEAM_ID"], "-"), [(teams[b["TEAM_ID"]], int(b["AMOUNT"])) for b in bids[r["ID"]] if b["TEAM_ID"] in ids])
