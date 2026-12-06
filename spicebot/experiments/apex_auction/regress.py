"""Score ~ team fixed effect + pi * customers - lam * paid, from the cached games of one arm (pure Python)."""
import json, glob, collections, math

def solve(A, b):
    n = len(A)
    M = [row[:] + [bv] for row, bv in zip(A, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-12: continue
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                if f:
                    for k in range(c, n + 1): M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] if abs(M[i][i]) > 1e-12 else 0.0 for i in range(n)]

def inv(A):
    n = len(A)
    cols = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        cols.append(solve(A, e))
    return [[cols[j][i] for j in range(n)] for i in range(n)]

rows = collections.defaultdict(list)
for f in glob.glob("cache/*.json"):
    d = json.load(open(f))
    fld = d.get("field")
    if fld:
        rows[tuple(sorted(e[0] for e in fld))].append(fld)
for ents, games in sorted(rows.items(), key=lambda kv: -len(kv[1])):
    names = sorted(set(ents))
    X, y = [], []
    for g in games:
        for entry, rank, score, paid, cust, stores in g:
            if stores == 0: continue
            X.append([1.0 if entry == n else 0.0 for n in names] + [cust, paid * 100000.0])
            y.append(score)
    p = len(X[0])
    XtX = [[sum(r[i] * r[j] for r in X) for j in range(p)] for i in range(p)]
    Xty = [sum(r[i] * yy for r, yy in zip(X, y)) for i in range(p)]
    beta = solve(XtX, Xty)
    res = [yy - sum(bv * xv for bv, xv in zip(beta, r)) for r, yy in zip(X, y)]
    s2 = sum(e * e for e in res) / max(1, len(y) - p)
    V = inv(XtX)
    se = [math.sqrt(max(0.0, s2 * V[i][i])) for i in range(p)]
    cm = sum(r[-2] for r in X) / len(X)
    print(f"{len(games):3d} games, {len(names):2d} entries, mean cust {cm:4.0f}: pi = {beta[-2]:6.0f} ± {1.96*se[-2]:4.0f} /customer, cash paid = {beta[-1]:6.2f} ± {1.96*se[-1]:4.2f} /credit, mean score {sum(y)/len(y):9.0f}, resid sd {math.sqrt(s2):7.0f}   [{names[0]}, {names[1]}, ..]")
