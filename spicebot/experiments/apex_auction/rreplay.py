"""Lab: replay the four real auctions (team tool experiments/auction_replay.py) for several specs.
usage: rreplay.py [--detail] [--match game13] spec_json [spec_json ...]   (run from the spicebot directory)"""
import sys, json, csv, statistics, time
sys.path.insert(0, "experiments")
import auction_replay as R  # noqa: E402
import portfolio  # noqa: E402
from arena.core import base_settings  # noqa: E402

R.build_agent = portfolio.wrap(R.build_agent)
EX = "battles/exports/"
MATCHES = ["20261205-234255-game7-practice-fixed", "20261206-010602-game12-practice-fixed",
           "20261206-015024-game13-practice-base", "20261206-023059-game17-practice-base"]
PICK = {"game7-": ["Nutmeg House", "Clove House", "Ioan 1", "Stefan 1", "Anise House", "Byte M3 Pro"],
        "game12": ["Diana 2", "Andrei 70%", "Ioan 1", "Andrei 30%", "Octabot 3", "Byte M3 Pro"],
        "game13": ["Diana 1", "Diana 2", "Andrei", "Diana 3", "Echipa 14", "Byte M3 Pro"],
        "game17": ["Diana 2", "α", "Diana 1", "Echipa 13", "Wildcard2", "Byte M3 Pro"]}

def results(ex):
    rows = list(csv.DictReader(open(ex.path / "db/team_results.csv", encoding="utf-8")))
    rows.sort(key=lambda r: -float(r["FINAL_SCORE"] or 0))
    return {r["TEAM_NAME"]: (i + 1, float(r["FINAL_SCORE"] or 0)) for i, r in enumerate(rows)}

def main():
    args = sys.argv[1:]
    detail = "--detail" in args
    only = args[args.index("--match") + 1] if "--match" in args else ""
    lag = float(args[args.index("--lag") + 1]) if "--lag" in args else 0.45
    specs = [json.loads(a) for a in args if a.startswith("{")]
    strategy = dict(base_settings().strategy)
    for m in MATCHES:
        if only and only not in m:
            continue
        ex = R.Export(EX + m)
        res = results(ex)
        tag = next(k for k in PICK if k in m)
        act = {t: ex.actual(t) for t in ex.teams}
        print(f"== {m[16:]}: real, all {len(ex.teams)} seats: stores {statistics.fmean(a[0] for a in act.values()):.2f} "
              f"paid {statistics.fmean(a[1] for a in act.values()):,.0f} customers {statistics.fmean(a[2] for a in act.values()):.0f}")
        if detail:
            for t in PICK[tag]:
                a = act[t]
                print(f"   real {t[:14]:14s} rank {res[t][0]:2d} score {res[t][1]/1e6:.2f}M: {a[0]} stores, paid {a[1]:,}, {a[2]:.0f} customers")
        for spec in specs:
            label = spec.get("label") or json.dumps(spec.get("portfolio") or spec.get("set") or spec.get("strategy"))[:60]
            t0 = time.time()
            rows = {t: R.replay(ex, t, spec, strategy, lag=lag, arrive=0.12, trace=detail and t in PICK[tag]) for t in ex.teams}
            cust = statistics.fmean(r["customers"] for r in rows.values())
            paid = statistics.fmean(r["paid"] for r in rows.values())
            print(f" {label[:60]:60s} stores {statistics.fmean(r['stores'] for r in rows.values()):.2f} none {sum(1 for r in rows.values() if r['stores'] == 0)} "
                  f"paid {paid:7,.0f} customers {cust:5.0f} (real +{cust - statistics.fmean(a[2] for a in act.values()):+.0f}) err {sum(r['errors'] for r in rows.values())} {time.time()-t0:.0f}s")
            if detail:
                for t in PICK[tag]:
                    r = rows[t]
                    bought = ", ".join(f"{n.split()[-1]}:{c}c@{p:,}" for n, p, c in r["bought"])
                    print(f"      as {t[:14]:14s}: {r['stores']} stores, paid {r['paid']:,}, {r['customers']:.0f} customers [{bought}]")
main()
