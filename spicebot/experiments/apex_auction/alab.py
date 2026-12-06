"""Lab: auction-only paired comparison in the simulator (no ticks played).
usage: alab.py --b spec [--a spec] --cells c1,c2 --games 20 [--seed auction-dev] [--first 0]
Proxy of the score: PI credits per customer + the cash left with the working-capital premium measured for enhanced_v3."""
import sys, json, argparse, statistics, math, time
import auction_lab as L
import portfolio
L.build_agent = portfolio.wrap(L.build_agent)
PI, NEED, PREMIUM = 4300.0, 35000.0, 10.0

def proxy(cust, cash):
    missing = max(0.0, 1.0 - cash / NEED)
    return PI * cust + cash + PREMIUM * NEED / 3 * (1 - missing ** 3)

def ci(xs):
    if len(xs) < 2: return 0.0
    return 1.96 * statistics.stdev(xs) / math.sqrt(len(xs))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default='{"kind":"spicebot","strategy":"enhanced_v3"}')
    ap.add_argument("--b", action="append", required=True)
    ap.add_argument("--cells", required=True)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", default="auction-dev")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    print(f"{'cell':26s} {'spec':44s}  n stores none  cust   paid  proxy     d.proxy% vs A   better  ms.max")
    for cell in args.cells.split(","):
        name, _, scen = cell.partition("@")
        field, gmap, auc = name.split(":")
        extra = None
        if scen:
            from arena.apex_bench import SCENARIOS
            extra = dict(SCENARIOS[scen]) if not isinstance(SCENARIOS[scen], dict) or "params" not in SCENARIOS[scen] else dict(SCENARIOS[scen]["params"])
        base = None
        for text in [args.a, *args.b]:
            spec = json.loads(text)
            t0 = time.time()
            games = L.run(spec, field, gmap, auc, args.games, args.seed, workers=args.workers, first=args.first, extra=extra)
            rows = []
            for g in games:
                f = g["focus"]
                paid = g["paid"].get(f, 0)
                rows.append((len(g["stores"][f]), g["customers"][f], paid, proxy(g["customers"][f], 100000 - paid) if g["stores"][f] else 0.0, g["ms"][f][2], g["errors"].get(f, 0)))
            label = (spec.get("label") or json.dumps(spec.get("portfolio") or spec.get("set") or spec.get("strategy")))[:44]
            px = [r[3] for r in rows]
            line = (f"{cell[:26]:26s} {label:44s} {len(rows):2d} {statistics.fmean(r[0] for r in rows):5.2f} {sum(1 for r in rows if r[0] == 0):3d} "
                    f"{statistics.fmean(r[1] for r in rows):6.0f} {statistics.fmean(r[2] for r in rows)/1000:5.1f}k {statistics.fmean(px)/1000:6.0f}k")
            if base is None:
                base = px
                line += "      (A)"
            else:
                d = [(b / a - 1) * 100 if a > 0 else 0.0 for a, b in zip(base, px)]
                line += f"  {statistics.fmean(d):+6.1f} ± {ci(d):4.1f}   {sum(1 for x in d if x > 0.01)}/{sum(1 for x in d if x < -0.01)}"
            line += f"  {max(r[4] for r in rows):5.1f} err {sum(r[5] for r in rows)} ({time.time()-t0:.0f}s)"
            print(line, flush=True)
main()
