# ruff: noqa  (analysis script: python3 -I experiments/realfield/extract.py <match export dir> [shop|supply|json])
"""What every team of a match export did, in the numbers the real-field clones are built from
(src/spicebot/sim/opponents/realfield.py, docs/apex/realfield.md).

  shop    per team: stores, customers at equal ratings, price paid, cash after the auction, score at
          ticks 100/200/300/500, profit per tick by phase, and per store the posted price and the
          rating at a dozen ticks;
  supply  per team: contracts, share cancelled, offer over list, lengths by period, share of units
          from the cheapest suppliers, units delivered per unit sold, net cost per unit sold, last
          tick with a new contract;
  json    everything, for the validation script.
"""
import csv, json, sys, collections, statistics as st

MARKS = (5, 20, 50, 75, 100, 150, 200, 250, 300, 350, 400, 450, 499)


def load(D):


    def rows(name):
        with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))


    teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
    zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
    zs, sz = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows("db/zone_stores.csv"):
        zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
    stores = {r["ID"]: r for r in rows("db/stores.csv")}
    owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
    sup = {r["ID"]: int(r["PRICE_PER_UNIT"]) for r in rows("db/suppliers.csv")}
    cheapest = min(sup.values())
    reservation = 3 * sum(sup.values()) / len(sup)


    def nominal(sid):
        return sum(zones[z] / len(zs[z]) for z in sz[sid])


    def cust0(sid):
        return sum(zones[z] / max(1, sum(1 for s in zs[z] if owner[s])) for z in sz[sid])


    rounds = sorted(rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"]))
    paid = collections.defaultdict(list)
    for i, r in enumerate(rounds, 1):
        if r["WINNER_TEAM_ID"]:
            paid[teams[r["WINNER_TEAM_ID"]]].append((i, r["STORE_ID"], int(r["WINNING_BID"])))
    by_tick = collections.defaultdict(dict)
    for r in rows("teams_by_tick.csv"):
        by_tick[r["team"]][int(r["tick"])] = (int(r["score"]), int(r["balance"]), int(r["stock_units"]))
    st_tick = collections.defaultdict(dict)
    for r in rows("stores_by_tick.csv"):
        st_tick[r["store_id"]][int(r["tick"])] = r
    last = max(max(v) for v in by_tick.values())
    final = {r["TEAM_NAME"]: int(r["FINAL_SCORE"]) for r in rows("db/team_results.csv")}
    order = sorted(final, key=lambda t: -final[t])


    def near(series, tick):
        for d in range(0, 6):
            for t in (tick - d, tick + d):
                if t in series:
                    return series[t]
        return None


    def score(team, tick):
        v = near(by_tick[team], tick)
        return v[0] if v else 0


    contracts = collections.defaultdict(list)
    for c in rows("db/contracts.csv"):
        contracts[teams[c["TEAM_ID"]]].append(c)
    sold = collections.Counter(); revenue = collections.Counter(); demanded = collections.Counter()
    for s in rows("db/sales.csv"):
        t = owner.get(s["STORE_ID"])
        sold[t] += int(s["ITEMS_SOLD"]); demanded[t] += int(s["ITEMS_DEMANDED"]); revenue[t] += int(s["REVENUE"])


    def supply(team):
        cs = contracts[team]
        if not cs:
            return None
        act = [c for c in cs if c["START_TICK"]]
        n, cancelled = len(cs), sum(c["STATUS"] == "CANCELLED" for c in cs)
        prem = [int(c["OFFERED_PRICE"]) - sup[c["SUPPLIER_ID"]] for c in cs]
        units = lambda c: int(c["QUANTITY_PER_TICK"]) * max(0, (int(c["CANCELLED_TICK"]) if c["CANCELLED_TICK"] else int(c["END_TICK"])) - int(c["START_TICK"]))
        total = sum(units(c) for c in act) or 1
        cheap = sum(units(c) for c in act if sup[c["SUPPLIER_ID"]] <= cheapest + 1) / total
        list_mean = sum(units(c) * sup[c["SUPPLIER_ID"]] for c in act) / total
        offer_mean = sum(units(c) * int(c["OFFERED_PRICE"]) for c in act) / total
        lengths = {}
        for name, lo, hi in (("0-10", 0, 10), ("11-30", 11, 30), ("31-60", 31, 60), ("61-", 61, 10 ** 9)):
            ds = [int(c["DURATION_TICKS"]) for c in cs if lo <= int(c["SUBMITTED_TICK"]) <= hi]
            lengths[name] = (len(ds), st.median(ds) if ds else 0)
        early = [int(c["END_TICK"]) - int(c["CANCELLED_TICK"]) for c in cs if c["STATUS"] == "CANCELLED" and c["CANCELLED_TICK"] and c["START_TICK"]]
        spent = final_cost(team)
        return dict(n=n, cancelled=cancelled / n, premium=st.fmean(prem), premium_share=sum(p > 0 for p in prem) / n,
                    premium_max=max(prem), cheap=cheap, list=list_mean, offer=offer_mean, lengths=lengths,
                    cancel_before_end=st.median(early) if early else None, delivered_per_sold=total / max(1, sold[team]),
                    cost=spent / max(1, sold[team]), last_submit=max(int(c["SUBMITTED_TICK"]) for c in cs),
                    queued_never=sum(1 for c in cs if not c["START_TICK"]) / n)


    def final_cost(team):
        """Money that went into goods: revenue + cash at start - score at the end (stock and refunds count as score)."""
        start = 100000 - sum(p for _, _, p in paid[team])
        return start + revenue[team] - final[team]


    def store_path(sid):
        out = []
        for m in MARKS:
            r = near(st_tick[sid], m)
            out.append((int(float(r["price"])) if r and r["price"] else 0, float(r["rating"]) if r else 0.0,
                        int(r["sold"] or 0) if r else 0, int(r["demanded"] or 0) if r else 0, int(r["stock_after_tick"] or 0) if r else 0))
        return out


    report = []
    for rank, team in enumerate(order, 1):
        mine = paid[team]
        s100, s200, s300, s500 = (score(team, t) for t in (100, 200, 300, last))
        cash0 = 100000 - sum(p for _, _, p in mine)
        report.append(dict(rank=rank, team=team, score=final[team], stores=[dict(round=i, id=sid, nominal=nominal(sid), cust0=cust0(sid), price=p,
                      shelf=int(stores[sid]["SHELF_CAPACITY"]), path=store_path(sid)) for i, sid, p in mine],
                      cash0=cash0, marks=(s100, s200, s300, s500), per_tick=((s100 - cash0) / 100, (s300 - s100) / 200, (s500 - s300) / (last - 300)),
                      sold=sold[team], served=sold[team] / max(1, demanded[team]), price=revenue[team] / max(1, sold[team]), supply=supply(team)))
    return dict(dir=D, reservation=reservation, cheapest=cheapest, suppliers=sup, last=last, marks=MARKS, teams=report,
                names=teams, owner=owner, rounds=rounds, by_tick=by_tick, st_tick=st_tick, zones=zones, sz=sz, zs=zs)


def main():
    D = sys.argv[1].rstrip('/')
    MODE = sys.argv[2] if len(sys.argv) > 2 else 'shop'
    data = load(D)
    reservation, cheapest, sup, last, report = (data[k] for k in ('reservation', 'cheapest', 'suppliers', 'last', 'teams'))
    if MODE == "json":
        json.dump(dict(dir=D, reservation=reservation, cheapest=cheapest, suppliers=sup, last=last, marks=MARKS, teams=report), sys.stdout)
    elif MODE == "shop":
        print(f"reservation {reservation:.1f}, cheapest supplier {cheapest}, suppliers {sorted(sup.values())}; marks {MARKS}")
        for t in report:
            print(f"{t['rank']:2d} {t['team'][:14]:14s} {t['score']:9,d} cash0 {t['cash0']:6d} | score@100/200/300 {t['marks'][0] // 1000}k/{t['marks'][1] // 1000}k/{t['marks'][2] // 1000}k"
                  f" | profit/tick {t['per_tick'][0]:.0f}/{t['per_tick'][1]:.0f}/{t['per_tick'][2]:.0f} | sold {t['sold']:7,d} served {100 * t['served']:.0f}% price {t['price']:.1f}")
            for s in t["stores"]:
                print(f"     r{s['round']:02d} s{s['id']} n{s['nominal']:.0f} c0 {s['cust0']:.0f} paid {s['price']:6d} | price " + " ".join(f"{p[0] if p[0] < 1000 else 'X'}" for p in s["path"])
                      + " | rating " + " ".join(f"{p[1]:.1f}" for p in s["path"]) + " | sold " + " ".join(str(p[2]) for p in s["path"][::2]))
    else:
        print("team             n  canc  prem(avg share max)  cheap  list offer  D 0-10 11-30 31-60 61-  cancel-before-end  deliv/sold  cost/sold  last  never-active")
        for t in report:
            s = t["supply"]
            if not s:
                print(f"{t['rank']:2d} {t['team'][:14]:14s} no contracts"); continue
            L = s["lengths"]
            print(f"{t['rank']:2d} {t['team'][:14]:14s} {s['n']:4d} {100 * s['cancelled']:3.0f}%  {s['premium']:.2f} {100 * s['premium_share']:3.0f}% {s['premium_max']:2d}   {100 * s['cheap']:3.0f}%  {s['list']:.1f} {s['offer']:.1f}  "
                  + " ".join(f"{L[k][1]:g}({L[k][0]})" for k in L) + f"  {s['cancel_before_end']}  {s['delivered_per_sold']:.2f}  {s['cost']:.2f}  {s['last_submit']}  {100 * s['queued_never']:.0f}%")


if __name__ == '__main__':
    main()
