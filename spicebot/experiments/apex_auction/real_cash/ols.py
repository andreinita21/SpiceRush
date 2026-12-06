"""Pure-Python OLS with classical and HC1 standard errors."""
import math


def _inv(A):
    n = len(A)
    M = [list(map(float, A[i])) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            raise ValueError("singular design (column %d)" % c)
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        M[c] = [v / piv for v in M[c]]
        for r in range(n):
            if r != c and M[r][c] != 0.0:
                f = M[r][c]
                M[r] = [a - f * b for a, b in zip(M[r], M[c])]
    return [row[n:] for row in M]


def ols(X, y, names):
    """X: list of rows. Returns dict with beta, se (classical), se_hc1, r2, n, k, resid."""
    n, k = len(X), len(X[0])
    # scale columns to unit max-abs for conditioning
    sc = [max(abs(X[i][j]) for i in range(n)) or 1.0 for j in range(k)]
    Z = [[X[i][j] / sc[j] for j in range(k)] for i in range(n)]
    XtX = [[math.fsum(Z[i][a] * Z[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    Xty = [math.fsum(Z[i][a] * y[i] for i in range(n)) for a in range(k)]
    V = _inv(XtX)
    bz = [math.fsum(V[a][b] * Xty[b] for b in range(k)) for a in range(k)]
    fit = [math.fsum(Z[i][a] * bz[a] for a in range(k)) for i in range(n)]
    res = [y[i] - fit[i] for i in range(n)]
    rss = math.fsum(e * e for e in res)
    ybar = math.fsum(y) / n
    tss = math.fsum((v - ybar) ** 2 for v in y)
    dof = n - k
    s2 = rss / dof if dof > 0 else float("nan")
    se_z = [math.sqrt(s2 * V[a][a]) if dof > 0 else float("nan") for a in range(k)]
    # HC1
    meat = [[math.fsum(Z[i][a] * Z[i][b] * res[i] ** 2 for i in range(n)) for b in range(k)] for a in range(k)]
    VM = [[math.fsum(V[a][c] * meat[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    VMV = [[math.fsum(VM[a][c] * V[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    hc = [math.sqrt(max(0.0, VMV[a][a]) * n / dof) if dof > 0 else float("nan") for a in range(k)]
    # leverage (for HC3) h_i = z_i' V z_i
    h = [math.fsum(Z[i][a] * math.fsum(V[a][b] * Z[i][b] for b in range(k)) for a in range(k)) for i in range(n)]
    meat3 = [[math.fsum(Z[i][a] * Z[i][b] * (res[i] / max(1e-9, 1 - h[i])) ** 2 for i in range(n)) for b in range(k)] for a in range(k)]
    VM3 = [[math.fsum(V[a][c] * meat3[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    VMV3 = [[math.fsum(VM3[a][c] * V[c][b] for c in range(k)) for b in range(k)] for a in range(k)]
    hc3 = [math.sqrt(max(0.0, VMV3[a][a])) for a in range(k)]
    orth = max(abs(math.fsum(Z[i][a] * res[i] for i in range(n))) for a in range(k))
    out = dict(n=n, k=k, dof=dof, rss=rss, r2=1 - rss / tss if tss else float("nan"), s=math.sqrt(s2) if dof > 0 else float("nan"),
               beta={names[a]: bz[a] / sc[a] for a in range(k)}, se={names[a]: se_z[a] / sc[a] for a in range(k)},
               hc1={names[a]: hc[a] / sc[a] for a in range(k)}, hc3={names[a]: hc3[a] / sc[a] for a in range(k)},
               resid=res, lev=h, orth=orth)
    return out
