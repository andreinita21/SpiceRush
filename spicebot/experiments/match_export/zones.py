# ruff: noqa  (one-off analysis script: python3 -I zones.py <unpacked match export>)
import collections
import csv
import sys

D = sys.argv[1]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
zs = collections.defaultdict(list); sz = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
T = collections.defaultdict(dict)
for r in rows("stores_by_tick.csv"):
    T[r["store_id"]][int(r["tick"])] = r
def f(x, d=0): return float(x) if x not in ("", None) else d
ME = sys.argv[2] if len(sys.argv) > 2 else "Byte M3 Pro"
mine = [s for s, o in owner.items() if o == ME]
marks = [2, 5, 10, 20, 35, 50, 75, 100, 150, 200, 250, 300, 350, 400, 450, 499]
for sid in mine:
    print(f"\n=== Outpost {int(sid):02d} (noi), zone {sz[sid]}")
    rivals = sorted({s for z in sz[sid] for s in zs[z] if owner[s] and s != sid}, key=int)
    hdr = "tick | noi: pret rating vand/cerut stoc |" + "".join(f" {owner[s][:9]:9s}#{int(s):02d} pret/rating/vand |" for s in rivals)
    print(hdr)
    for t in marks:
        r = T[sid].get(t)
        if not r: continue
        line = f"{t:4d} | {f(r['price']):5.0f} {f(r['rating']):5.2f} {int(f(r['sold'])):4d}/{int(f(r['demanded'])):4d} {int(f(r['stock_after_tick'])):4d} |"
        for s in rivals:
            q = T[s].get(t)
            line += f"      {f(q['price']):5.0f} / {f(q['rating']):4.2f} / {int(f(q['sold'])):4d}  |"
        print(line)
# windows: mean price & units for ours vs zone rivals
print("\nMedii pe ferestre (pret mediu ponderat cu vanzarile; unitati/tick):")
for sid in mine:
    rivals = sorted({s for z in sz[sid] for s in zs[z] if owner[s] and s != sid}, key=int)
    for a, b in ((2, 50), (51, 150), (151, 300), (301, 500)):
        def w(s):
            rr = [T[s][t] for t in range(a, b + 1) if t in T[s]]
            sold = sum(f(x["sold"]) for x in rr); rev = sum(f(x["revenue"]) for x in rr)
            return (rev / sold if sold else 0, sold / max(1, len(rr)))
        me = w(sid)
        print(f"  #{int(sid):02d} t{a}-{b}: noi {me[0]:.1f} / {me[1]:.0f}u  |  " + "  ".join(f"{owner[s][:8]}#{int(s):02d} {w(s)[0]:.1f}/{w(s)[1]:.0f}u" for s in rivals))
