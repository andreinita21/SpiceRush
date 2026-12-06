"""Live practice matches: what a customer and a credit of starting cash were worth, and the
ZONE_PARALLEL lots of the map. Usage: python3 -I exports.py EXPORT_DIR [more dirs]"""
import csv, sys, os, statistics
from collections import defaultdict

def rows(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))

def lots_of(zones, zone_stores):
    assigned, lots = set(), []
    for zid in sorted(zones):
        lot = [s for s in zone_stores[zid] if s not in assigned]
        assigned.update(lot)
        if lot: lots.append(lot)
    changed = True
    while changed and len(lots) > 1:
        changed = False
        for i, lot in enumerate(lots):
            if len(lot) == 1:
                target = i + 1 if i + 1 < len(lots) else i - 1
                lots[target].extend(lot); del lots[i]; changed = True
                break
    return lots

def fit(X, y):
    k = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    b = [sum(x[i] * yy for x, yy in zip(X, y)) for i in range(k)]
    M = [row[:] + [bb] for row, bb in zip(A, b)]
    for i in range(k):
        p = M[i][i]
        for j in range(i, k + 1): M[i][j] /= p
        for r in range(k):
            if r != i:
                f = M[r][i]
                for j in range(i, k + 1): M[r][j] -= f * M[i][j]
    coef = [M[i][k] for i in range(k)]
    res = [yy - sum(c * xi for c, xi in zip(coef, x)) for x, yy in zip(X, y)]
    return coef, statistics.pstdev(res)

for d in sys.argv[1:]:
    name = os.path.basename(d.rstrip('/'))
    stores = {r['ID']: r for r in rows(f'{d}/db/stores.csv')}
    zones = {int(r['ID']): r for r in rows(f'{d}/db/zones.csv')}
    zs = defaultdict(list)
    for r in rows(f'{d}/db/zone_stores.csv'):
        zs[int(r['ZONE_ID'])].append(r['STORE_ID'])
    zones_of = defaultdict(list)
    for z, ss in zs.items():
        for s in ss: zones_of[s].append(z)
    teams = {r['ID']: r['NAME'] for r in rows(f'{d}/db/teams.csv')}
    results = {r['TEAM_ID']: r for r in rows(f'{d}/db/team_results.csv')}
    rounds = rows(f'{d}/db/auction_rounds.csv')
    paid = defaultdict(int); bought = defaultdict(list)
    for r in rounds:
        if r['WINNER_TEAM_ID']:
            paid[r['WINNER_TEAM_ID']] += int(r['WINNING_BID']); bought[r['WINNER_TEAM_ID']].append(r['STORE_ID'])
    cust = defaultdict(float)
    for z, ss in zs.items():
        owned = [s for s in ss if stores[s]['OWNER_ID']]
        for s in owned: cust[stores[s]['OWNER_ID']] += int(zones[z]['POPULATION']) / len(owned)
    pop = sum(int(z['POPULATION']) for z in zones.values())
    n_two = sum(1 for s in stores if len(zones_of[s]) >= 2)
    print(f"=== {name}: {len(stores)} stores, {len(zones)} zones, population {pop}, two-zone stores {n_two}, teams {len(results)}, "
          f"stores sold {sum(1 for s in stores.values() if s['OWNER_ID'])}, batch index used: {any(r['BATCH_INDEX'] for r in rounds)}")
    table = []
    for tid, res in results.items():
        if tid not in teams: continue
        table.append((int(res['FINAL_SCORE']), teams[tid], len(bought[tid]), paid[tid], cust[tid], res['CLASSIFICATION_STATUS']))
    table.sort(reverse=True)
    print(f"{'#':>2s} {'team':16s} {'score':>9s} {'stores':>6s} {'paid':>7s} {'cash0':>7s} {'cust':>6s} {'score/cust':>10s}")
    for i, (score, team, n, p, c, cls) in enumerate(table, 1):
        print(f"{i:2d} {team:16s} {score:9d} {n:6d} {p:7d} {100000 - p:7d} {c:6.0f} {score / c if c else 0:10.0f} {cls}")
    ok = [t for t in table if t[4] > 0 and t[0] > 200000]
    coef, sd = fit([(t[4], 100000 - t[3], 1.0) for t in ok], [t[0] for t in ok])
    print(f"fit over {len(ok)} working teams: score = {coef[0]:.0f} x customers + {coef[1]:.2f} x cash at tick 0 + {coef[2]:.0f} (residual sd {sd:.0f})")
    top = ok[:6]
    coef, sd = fit([(t[4], 1.0) for t in top], [t[0] for t in top]) if len(top) >= 3 else ((0, 0), 0)
    print(f"top {len(top)}: score/customer {statistics.fmean(t[0] / t[4] for t in top):.0f}; spent {statistics.fmean(t[3] for t in top):.0f}")
    lots = lots_of(zones, zs)
    print(f"ZONE_PARALLEL lots ({len(lots)}):")
    for k, lot in enumerate(lots):
        desc = []
        for s in lot:
            zz = sorted(zones_of[s])
            desc.append(f"{stores[s]['NAME'].replace('Outpost ', 'O')}[{'+'.join(str(int(zones[z]['POPULATION'])) for z in zz)}]")
        lot_zones = sorted({z for s in lot for z in zones_of[s]})
        print(f"  lot {k:2d}: {len(lot)} stores, two-zone {sum(1 for s in lot if len(zones_of[s]) >= 2)}, zones {lot_zones[:1]}+{lot_zones[1:]}: {' '.join(desc)}")
