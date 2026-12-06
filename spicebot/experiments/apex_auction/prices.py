"""Price paths and hindsight headroom of auction_lab output."""
import json, sys, itertools, statistics as st

def analyse(path, verbose=False):
    data = json.load(open(path))
    tot = []
    for g in data:
        focus = g["focus"]
        pop = {int(k): v for k, v in g["pop"].items()}
        zst = {int(k): v for k, v in g["zstores"].items()}
        owner = {}
        for t, ss in g["stores"].items():
            for s in ss:
                owner[s] = t
        tobeat = {}
        rows = []
        for i, r in enumerate(g["rounds"], 1):
            rb = [b[1] for b in r["bids"] if b[0] != focus]
            fb = [b[1] for b in r["bids"] if b[0] == focus]
            tobeat[r["store"]] = max(rb, default=0)
            naive = sum(pop[z] / len(zst[z]) for z in r["zones"])
            rows.append((i, r["store"], len(r["zones"]), naive, max(rb, default=0), sorted(rb, reverse=True)[:3], max(fb, default=None), r["winner"], r["price"], len(rb)))
        def cust(mine):
            total = 0.0
            for z, members in zst.items():
                sold = [s for s in members if s in mine or (s in owner and (owner[s] != focus or tobeat[s] > 0))]
                total += sum(pop[z] / len(sold) for s in sold if s in mine)
            return total
        ids = sorted(tobeat)
        best = (0, 0, ())
        for a, b in itertools.combinations(ids, 2):
            cost = tobeat[a] + tobeat[b] + 2
            if cost <= 100000:
                c = cust((a, b))
                if (c, -cost) > (best[0], -best[1]):
                    best = (c, cost, (a, b))
        got = g["customers"][focus]
        paid = g["paid"][focus]
        tot.append((got, paid, best[0], best[1]))
        if verbose:
            print(f"--- {g['seed']} focus {focus}: got {got:.0f} for {paid}; hindsight {best[0]:.0f} for {best[1]} {best[2]}")
            for row in rows:
                i, s, nz, naive, top, top3, fb, w, p, n = row
                mark = " <== focus" if w == focus else ""
                print(f"  {i:2d} s{s:<3d} z{nz} {naive:4.0f} top {top:6d} {str(top3):26} nb {n:2d} focus {fb} -> {w} {p}{mark}")
    n = len(tot)
    print(f"{path}: {n} auctions: got {st.mean(t[0] for t in tot):.0f} cust for {st.mean(t[1] for t in tot):.0f}; hindsight {st.mean(t[2] for t in tot):.0f} for {st.mean(t[3] for t in tot):.0f}")
    return data

if __name__ == "__main__":
    analyse(sys.argv[1], verbose=len(sys.argv) > 2)
