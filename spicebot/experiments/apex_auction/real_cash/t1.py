import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows
for k, M in all_matches():
    g = M["game"]
    print(f"\n=== {k} map {g['mapId']} {g['mapName']} | teams {len(M['T'])} | stores {len(M['stores'])} sold {sum(1 for o in M['owner'].values() if o)} | zones {len(M['zones'])} pop {sum(M['zones'].values())}")
    # consistency checks
    bad = [(s, M['owner'][s], M['win_of'].get(s)) for s in M['stores'] if M['owner'][s] != M['win_of'].get(s)]
    print(" owner != auction winner:", bad)
    oc = collections.Counter(r["WIN_OUTCOME"] for r in M["rounds"]); print(" outcomes:", dict(oc), "restricted:", collections.Counter(r["RESTRICTED"] for r in M["rounds"]), "status:", collections.Counter(r["STATUS"] for r in M["rounds"]), "batch:", collections.Counter(r["BATCH_INDEX"] for r in M["rounds"]))
    print(" rk team                   score    paid  cash0  bal_t0  ok  st  1z 2z   cl0   outposts_t0  status/dsq/active")
    for o in M["T"]:
        t0 = M["tbt"][o["team"]].get(0)
        b0 = t0["balance"] if t0 else None
        ok = "ok" if b0 is not None and abs(b0 - o["cash0"]) < 0.5 else "DIFF"
        print(f" {o['rank']:2d} {o['team'][:22]:22s} {o['score']:9,d} {o['paid']:7,d} {o['cash0']:6,d} {b0!s:>8} {ok:4s} {o['stores']:2d}  {o['zones1']} {o['zones2']} {o['cl0']:6.1f}   {t0['outposts'] if t0 else None}  s0={t0['score'] if t0 else None} {o['status']}/{o['dsq']}/{o['active']}")
    print(" sum cl0 over teams:", round(sum(o['cl0'] for o in M['T']), 1), " pop in zones with >=1 sold store:", sum(p for z, p in M['zones'].items() if M['nsold'](z)))
