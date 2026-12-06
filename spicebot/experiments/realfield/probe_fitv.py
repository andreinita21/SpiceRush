# ruff: noqa  (probe kept from the analysis session; run with python3 -I, see docs/apex/realfield.md)
import math, itertools
# (bot, round, store, nominal, pop, zones, V)
D = [
 ("A70", 8, 29, 264, 1054, 2, 37890), ("A70", 11, 26, 240, 958, 2, 42601), ("A70", 12, 12, 273, 1092, 2, 63702),
 ("A70", 14, 9, 224, 894, 2, 27524), ("A70", 17, 4, 233, 806, 2, 51784), ("A70", 18, 32, 134, 402, 1, 20160),
 ("A70", 19, 22, 244, 974, 2, 48834), ("A70", 24, 2, 250, 1002, 2, 77238), ("A70", 25, 11, 264, 1055, 2, 82368),
 ("A70", 26, 25, 258, 1030, 2, 84474), ("A70", 27, 14, 166, 664, 1, 39996),
 ("A30", 8, 29, 264, 1054, 2, 30692), ("A30", 9, 36, 259, 1035, 2, 46035), ("A30", 11, 26, 240, 958, 2, 32465),
 ("A30", 12, 12, 273, 1092, 2, 62580), ("A30", 14, 9, 224, 894, 2, 26040), ("A30", 15, 15, 270, 1078, 2, 83295),
 ("A20", 5, 35, 254, 883, 2, 74700), ("A20", 8, 29, 264, 1054, 2, 31731), ("A20", 9, 36, 259, 1035, 2, 50024),
 ("A20", 12, 12, 273, 1092, 2, 73940), ("A20", 14, 9, 224, 894, 2, 39960), ("A20", 17, 4, 233, 806, 2, 75708),
]
def solve(A, b):
    n = len(A[0])
    M = [[sum(A[k][i]*A[k][j] for k in range(len(A))) for j in range(n)] + [sum(A[k][i]*b[k] for k in range(len(A)))] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i])); M[i], M[p] = M[p], M[i]
        for r in range(n):
            if r != i:
                f = M[r][i]/M[i][i]
                M[r] = [x - f*y for x, y in zip(M[r], M[i])]
    return [M[i][n]/M[i][i] for i in range(n)]
def fit(name, feats):
    A = [feats(d) for d in D]; b = [math.log(d[6]) for d in D]
    w = solve(A, b)
    res = [bb - sum(x*y for x, y in zip(a, w)) for a, bb in zip(A, b)]
    sd = (sum(r*r for r in res)/len(res))**0.5
    print(name, [round(x, 4) for x in w], "resid sd", round(sd, 3))
    return w, res
fit("const", lambda d: [1])
fit("r", lambda d: [1, d[1]])
fit("r+lognom", lambda d: [1, d[1], math.log(d[3])])
fit("log(41-r)+lognom", lambda d: [1, math.log(41-d[1]), math.log(d[3])])
w, res = fit("r+lognom+bot", lambda d: [1, d[1], math.log(d[3]), d[0]=="A30", d[0]=="A20"])
for d, r in zip(D, res): print(d[0], d[1], d[2], d[6], round(math.exp(r), 2))
fit("r+logpop+bot", lambda d: [1, d[1], math.log(d[4]), d[0]=="A30", d[0]=="A20"])
