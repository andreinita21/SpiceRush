# ruff: noqa  (probe kept from the analysis session; run with python3 -I, see docs/apex/realfield.md)
"""Dense bid log: one line per round. python3 -I dense.py <export dir>"""
import csv, sys, collections, re
from datetime import datetime
D = sys.argv[1]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
def ts(s):
    s = s if "." in s else s + ".0"
    a, b = s.split("."); return datetime.strptime(a, "%Y-%m-%d %H:%M:%S").timestamp() + float("0." + b)
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
def code(n):
    n = n.replace("Andreea (Andrei era ocupat)", "Andreea").replace(" House", "H").replace("Echipa ", "E").replace("Byte M3 Pro", "Byte").replace("Rival Leader", "RL").replace("Q Jumper", "QJ").replace("Octabot", "Oc").replace("Erikobot-", "Er").replace("Andrei", "A").replace("Diana", "D").replace("Stefan", "S").replace("Ioan", "I").replace("Sniper", "Sn").replace("Bot ", "B")
    return n.replace(" ", "")
zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
zs = collections.defaultdict(list); sz = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
def nominal(sid): return sum(zones[z] / len(zs[z]) for z in sz[sid])
rounds = sorted(rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"]))
bids = collections.defaultdict(list)
for b in rows("db/auction_bids.csv"):
    bids[b["ROUND_ID"]].append((ts(b["TIMESTAMP"]), teams[b["TEAM_ID"]], int(b["AMOUNT"])))
cash = collections.defaultdict(lambda: 100000); own = collections.defaultdict(int)
print("codes:", " ".join(f"{code(n)}={n}" for n in teams.values() if code(n) != n))
for i, r in enumerate(rounds, 1):
    sid = r["STORE_ID"]; start = ts(r["START_TIME"]); win = teams.get(r["WINNER_TEAM_ID"])
    parts = []
    for t, team, amt in sorted(bids.get(r["ID"], [])):
        parts.append(f"{t - start:.2f} {code(team)}{'*' if own[team] else ''} {amt}")
    print(f"R{i:02d} s{sid} n{nominal(sid):.0f} z{len(sz[sid])} pop{sum(zones[z] for z in sz[sid])} -> {code(win) if win else '-'} {r['WINNING_BID'] or 0} | " + " | ".join(parts))
    if win:
        cash[win] -= int(r["WINNING_BID"]); own[win] += 1
print("after:", " ".join(f"{code(t)}:{own[t]}/{cash[t]}" for t in teams.values()))
