# ruff: noqa  (analysis script: python3 -I experiments/realfield/bids.py <match export dir> [team substring])
"""Every team's bidding in a match, one item per round it bid in:
R<round>:<store quality in % of the best store><z if two zones><* if it already held a store>
 <highest own bid as % of its cash>@<second of its last bid><W if it won>  (n = number of its bids when > 1)."""
import csv, sys, collections

D = sys.argv[1].rstrip("/")
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""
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
import datetime
def ts(s):
    return datetime.datetime.fromisoformat(s.replace(" ", "T")[:26])
cash = collections.defaultdict(lambda: 100000); held = collections.Counter(); out = collections.defaultdict(list)
keys = list(rounds[0].keys())
start_key = next(k for k in keys if "START" in k)
bid_time = next(k for k in bids[rounds[0]["ID"]][0].keys() if "TIME" in k or "CREATED" in k or "PLACED" in k) if bids[rounds[0]["ID"]] else None
for i, r in enumerate(rounds, 1):
    bs = sorted(bids[r["ID"]], key=lambda b: int(b["ID"]))
    per = collections.defaultdict(list)
    for b in bs:
        per[teams[b["TEAM_ID"]]].append(b)
    q = nominal[r["STORE_ID"]] / best
    for t, mine in per.items():
        top = max(int(b["AMOUNT"]) for b in mine)
        sec = (ts(mine[-1][bid_time]) - ts(r[start_key])).total_seconds() if bid_time else 0
        won = r["WINNER_TEAM_ID"] and teams[r["WINNER_TEAM_ID"]] == t
        out[t].append(f"R{i:02d}:{100 * q:.0f}{'z' if len(sz[r['STORE_ID']]) > 1 else ''}{'*' if held[t] else ''} {100 * top / cash[t]:.1f}%@{sec:.1f}{'W' if won else ''}{f' n{len(mine)}' if len(mine) > 1 else ''}")
    if r["WINNER_TEAM_ID"]:
        w = teams[r["WINNER_TEAM_ID"]]; cash[w] -= int(r["WINNING_BID"]); held[w] += 1
for t in out:
    if ONLY in t:
        print(f"{t}: " + " | ".join(out[t]))
