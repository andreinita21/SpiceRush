import sys, collections, math
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows, MATCHES
Ms = dict(all_matches())
for k, M in Ms.items():
    sup = rows(M["dir"], "db/suppliers.csv")
    print(k, "suppliers price/cap:", [(s["PRICE_PER_UNIT"], s["CAPACITY_PER_TICK"]) for s in sup], "total cap", sum(int(s["CAPACITY_PER_TICK"]) for s in sup))
    ratios = collections.Counter()
    for o in M["T"]:
        st = M["tbt"][o["team"]][500]["stock"]
        if st: ratios[round(o["inv"] / st, 2)] += 1
        # score identity at end
        tb = M["tbt"][o["team"]][500]
        if abs(tb["score"] - o["score"]) > 0.5 or abs(tb["balance"] - o["bal_end"]) > 0.5:
            print("   end mismatch", o["team"], tb["score"], o["score"], tb["balance"], o["bal_end"])
        if o["score"] != o["bal_end"] + o["inv"] + o["refund"]:
            print("   score != bal+inv+refund", o["team"], o["score"], o["bal_end"], o["inv"], o["refund"])
    print("   inv/stock ratios at t500:", dict(ratios))
    g = M["game"]
    print("   params:", {x: g[x] for x in ("contractCancelPenaltyPercent", "maxContractDurationFraction", "demandPerCustomer", "demandElasticityK", "fulfillmentTarget", "initialRating")})
