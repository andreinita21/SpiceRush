import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows, MATCHES
Ms = dict(all_matches())
def show(k, team, ticks=(0, 1, 2, 3, 4, 5, 6)):
    M = Ms[k]
    print(f"--- {k} {team}: rounds won:")
    tid = [i for i, n in M["teams"].items() if n == team][0]
    for i, r in enumerate(M["rounds"], 1):
        if r["WINNER_TEAM_ID"] == tid:
            print(f"   round {i} id {r['ID']} store {r['STORE_ID']} bid {r['WINNING_BID']} start {r['START_TIME']} end {r['END_TIME']} outcome {r['WIN_OUTCOME']}")
    bids = [b for b in rows(M["dir"], "db/auction_bids.csv") if b["TEAM_ID"] == tid]
    rid = {r["ID"]: i for i, r in enumerate(M["rounds"], 1)}
    print("   bids (round, amount, time):", [(rid[b["ROUND_ID"]], int(b["AMOUNT"]), b["TIMESTAMP"][11:23]) for b in bids][-12:])
    for t in ticks:
        x = M["tbt"][team].get(t)
        print(f"   t{t}: {x}")
    cons = [c for c in rows(M["dir"], "db/contracts.csv") if c["TEAM_ID"] == tid and int(c["SUBMITTED_TICK"]) <= 2]
    for c in cons[:12]:
        print("   contract", {kk: c[kk] for kk in ("SUBMITTED_TICK", "STORE_ID", "SUPPLIER_ID", "QUANTITY_PER_TICK", "OFFERED_PRICE", "DURATION_TICKS", "START_TICK", "END_TICK", "STATUS", "CANCELLED_TICK")})
    print("   prepaid at submitted tick 0:", sum(int(c["QUANTITY_PER_TICK"]) * int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"]) for c in cons if c["SUBMITTED_TICK"] == "0"),
          " tick1:", sum(int(c["QUANTITY_PER_TICK"]) * int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"]) for c in cons if c["SUBMITTED_TICK"] == "1"))
show("g7", "Ioan 2")
show("g13", "Bot 7")
show("g17", "Diana 2", ticks=(0, 1, 2, 3))
show("g17", "Byte M3 Pro", ticks=(0, 1, 2, 3))
