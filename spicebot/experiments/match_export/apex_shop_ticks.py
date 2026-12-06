# ruff: noqa  (one-off analysis script of the post-mortem; see docs/apex/postmortem.md)
"""One team's shops in a real match, tick by tick and by window, from the server export.

Sales, demand and revenue are the server's own rows (db/sales.csv, every tick); rating and stock
come from the snapshots (stores_by_tick.csv, some ticks missing: carried forward); deliveries and
their price are rebuilt from db/contracts.csv (a contract delivers on ticks START..END).

usage: python -I shop_ticks.py EXPORT_DIR TEAM [--ticks A-B] [--windows A-B,C-D,...] [--decomp A-B:C-D]
"""
from __future__ import annotations

import argparse
import collections
import csv
import math
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("export")
ap.add_argument("team")
ap.add_argument("--ticks", default="")
ap.add_argument("--windows", default="2-10,11-20,21-30,31-40,41-50,51-60,61-70,71-80,81-90,91-100,101-110,111-120,121-130,131-150,151-200,201-300,301-400,401-500")
ap.add_argument("--decomp", default="31-40:91-120")
args = ap.parse_args()
E = Path(args.export)
D = 1.5


def rows(name):
    with (E / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def jround(x):
    f = math.floor(x)
    return int(f) + 1 if (x - f) >= 0.5 else int(f)


teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
team_id = next(k for k, v in teams.items() if v == args.team)
zones = {int(r["ID"]): (r["NAME"], int(r["POPULATION"])) for r in rows("db/zones.csv")}
zone_stores = collections.defaultdict(list)
store_zones = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zone_stores[int(r["ZONE_ID"])].append(int(r["STORE_ID"]))
    store_zones[int(r["STORE_ID"])].append(int(r["ZONE_ID"]))
sup = {int(r["ID"]): (r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"])) for r in rows("db/suppliers.csv")}
RES = 3.0 * sum(s[1] for s in sup.values()) / len(sup)
snap = collections.defaultdict(dict)
owner, name, shelf = {}, {}, {}
for r in rows("stores_by_tick.csv"):
    sid, t = int(r["store_id"]), int(r["tick"])
    snap[sid][t] = r
    owner[sid] = r["owner"] or None
    name[sid] = r["store"]
    shelf[sid] = int(r["shelf"])
T = 500
rating = collections.defaultdict(dict)  # store -> tick -> rating after that tick (carried forward)
stock = collections.defaultdict(dict)
for sid, d in snap.items():
    last_r, last_s = 3.0, 0.0
    for t in range(0, T + 1):
        r = d.get(t)
        if r is not None and r["rating"] != "":
            last_r = float(r["rating"])
        if r is not None and r["stock_after_tick"] != "":
            last_s = float(r["stock_after_tick"])
        rating[sid][t], stock[sid][t] = last_r, last_s
# sales per store, zone and tick
sale = collections.defaultdict(lambda: collections.defaultdict(dict))  # store -> tick -> zone -> (sold, demanded, revenue)
for r in rows("db/sales.csv"):
    sale[int(r["STORE_ID"])][int(r["TICK"])][int(r["ZONE_ID"])] = (int(r["ITEMS_SOLD"]), int(r["ITEMS_DEMANDED"]), float(r["REVENUE"]))
contracts = rows("db/contracts.csv")
mine_c = [c for c in contracts if c["TEAM_ID"] == team_id]
mine = sorted(s for s, o in owner.items() if o == args.team)


def delivering(c, t):
    """Units a contract put on the shelf at tick t: it is activated at START and delivers on START+1..END
    (checked against every tick's stock: stock + delivered - sold is the next stock on all 295 ticks
    that have both snapshots, for both shops of Byte M3 Pro)."""
    if c["START_TICK"] == "":
        return 0
    a, b = int(c["START_TICK"]), int(c["END_TICK"])
    if c["CANCELLED_TICK"] != "":
        b = min(b, int(c["CANCELLED_TICK"]))
    return int(c["QUANTITY_PER_TICK"]) if a < t <= b else 0


def unit_cost(c):
    """What one delivered unit cost: the whole term is prepaid, the ticks before the first delivery
    (one, or more in the queue) deliver nothing."""
    if c["START_TICK"] == "":
        return 0.0
    n = min(int(c["END_TICK"]), T) - int(c["START_TICK"])
    return int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"]) / n if n > 0 else 0.0


def tick_row(sid, t):
    z = sale[sid].get(t, {})
    sold = sum(v[0] for v in z.values())
    dem = sum(v[1] for v in z.values())
    rev = sum(v[2] for v in z.values())
    price = rev / sold if sold else None
    cs = [c for c in mine_c if int(c["STORE_ID"]) == sid]
    deliv = sum(delivering(c, t) for c in cs)
    cost = sum(delivering(c, t) * unit_cost(c) for c in cs)
    offer = sum(delivering(c, t) * int(c["OFFERED_PRICE"]) for c in cs)
    lst = sum(delivering(c, t) * sup[int(c["SUPPLIER_ID"])][1] for c in cs)
    # customers from the ratings after the previous tick, as the engine splits a zone
    cust = 0
    zavg = []
    for zid in store_zones[sid]:
        owned = [s for s in zone_stores[zid] if owner.get(s)]
        tot = sum(rating[s][t - 1] for s in owned)
        cust += jround(zones[zid][1] * rating[sid][t - 1] / tot) if tot else 0
        zs = sum(sale[s].get(t, {}).get(zid, (0, 0, 0))[0] for s in owned)
        zr = sum(sale[s].get(t, {}).get(zid, (0, 0, 0))[2] for s in owned)
        if zs:
            zavg.append(zr / zs)
    return {"sold": sold, "dem": dem, "rev": rev, "price": price, "deliv": deliv, "cost": cost, "list": lst, "cust": cust, "offer": offer,
            "zavg": sum(zavg) / len(zavg) if zavg else None, "rating": rating[sid][t], "stock": stock[sid][t]}


def window(sids, a, b):
    acc = collections.defaultdict(float)
    n = b - a + 1
    for sid in sids:
        for t in range(a, b + 1):
            r = tick_row(sid, t)
            for k in ("sold", "dem", "rev", "deliv", "cost", "list", "cust", "offer"):
                acc[k] += r[k]
            if r["zavg"] is not None and r["sold"]:
                acc["zavg_w"] += r["zavg"] * r["sold"]
                acc["zavg_n"] += r["sold"]
        acc["stock0"] += stock[sid][a - 1]
        acc["stock1"] += stock[sid][b]
        acc["r0"] += rating[sid][a - 1] / len(sids)
        acc["r1"] += rating[sid][b] / len(sids)
    w = {"n": n, "cust": acc["cust"] / n, "sold": acc["sold"] / n, "dem": acc["dem"] / n, "deliv": acc["deliv"] / n,
         "price": acc["rev"] / acc["sold"] if acc["sold"] else 0.0, "cost": acc["cost"] / acc["deliv"] if acc["deliv"] else 0.0,
         "list": acc["list"] / acc["deliv"] if acc["deliv"] else 0.0, "offer": acc["offer"] / acc["deliv"] if acc["deliv"] else 0.0, "zavg": acc["zavg_w"] / acc["zavg_n"] if acc["zavg_n"] else 0.0,
         "rev": acc["rev"] / n, "spend": acc["cost"] / n, "r0": acc["r0"], "r1": acc["r1"], "stock0": acc["stock0"], "stock1": acc["stock1"]}
    w["q"] = w["sold"] / w["cust"] if w["cust"] else 0.0
    w["profit"] = w["rev"] - w["spend"]                    # cash view: what was delivered is paid for
    w["margin_profit"] = w["sold"] * (w["price"] - w["cost"])  # what the units sold earned over their cost
    w["served"] = acc["sold"] / acc["dem"] if acc["dem"] else 0.0
    return w


HEAD = (f"  {'ticks':>9} {'cust':>6} {'rating':>11} {'price':>6} {'zone avg':>8} {'vs avg':>6} {'units':>6} {'served':>6} {'u/cust':>6} {'deliv':>6} "
        f"{'cost':>6} {'offer':>5} {'list':>5} {'margin':>6} {'profit/t':>8} {'sold x m':>8} {'stock':>9}")


def show(sids, label):
    print(f"\n== {label}")
    print(HEAD)
    for part in args.windows.split(","):
        a, b = (int(x) for x in part.split("-"))
        w = window(sids, a, b)
        print(f"  {a:4d}-{b:<4d} {w['cust']:6.1f} {w['r0']:5.2f}>{w['r1']:<5.2f} {w['price']:6.2f} {w['zavg']:8.2f} {100 * (w['price'] / w['zavg'] - 1) if w['zavg'] else 0:+5.1f}% "
              f"{w['sold']:6.1f} {100 * w['served']:5.1f}% {w['q']:6.3f} {w['deliv']:6.1f} {w['cost']:6.2f} {w['offer']:5.2f} {w['list']:5.2f} {w['price'] - w['cost']:6.2f} {w['profit']:8.0f} "
              f"{w['margin_profit']:8.0f} {w['stock0']:4.0f}>{w['stock1']:<4.0f}")


print(f"reservation price {RES:.2f}; suppliers {sorted((p, n, c) for n, p, c in sup.values())}")
print(f"team {args.team}: stores {[(s, name[s], shelf[s]) for s in mine]}")
for sid in mine:
    zs = ", ".join(f"{zones[z][0]} pop {zones[z][1]}, stores {[(name[s], owner.get(s)) for s in zone_stores[z]]}" for z in store_zones[sid])
    show([sid], f"{name[sid]} (shelf {shelf[sid]}); {zs}")
show(mine, "both shops")

if args.ticks:
    a, b = (int(x) for x in args.ticks.split("-"))
    for sid in mine:
        print(f"\n== {name[sid]} tick by tick: tick, price, zone average (by units), rating after, customers, demanded, sold, delivered, cost/unit, stock after; rivals price/sold")
        for t in range(a, b + 1):
            r = tick_row(sid, t)
            riv = []
            for zid in store_zones[sid]:
                for s in zone_stores[zid]:
                    if s != sid and owner.get(s):
                        v = sale[s].get(t, {}).get(zid, (0, 0, 0))
                        riv.append(f"{owner[s][:10]} {v[2] / v[0]:.0f}/{v[0]}" if v[0] else f"{owner[s][:10]} -/0")
            print(f"  {t:3d} p {r['price'] or 0:5.1f} avg {r['zavg'] or 0:5.1f} r {r['rating']:.3f} cust {r['cust']:3d} dem {r['dem']:3d} sold {r['sold']:3d} deliv {r['deliv']:3d} "
                  f"c {r['cost'] / r['deliv'] if r['deliv'] else 0:5.2f} stock {r['stock']:4.0f} | {'  '.join(riv)}")

if args.decomp:
    wa, wb = args.decomp.split(":")
    A = window(mine, *(int(x) for x in wa.split("-")))
    B = window(mine, *(int(x) for x in wb.split("-")))
    pa = A["cust"] * A["q"] * (A["price"] - A["cost"])
    pb = B["cust"] * B["q"] * (B["price"] - B["cost"])
    share = (B["cust"] - A["cust"]) * A["q"] * (A["price"] - A["cost"])
    price_only = B["cust"] * A["q"] * (B["price"] - A["price"])                      # same units, lower price
    volume = B["cust"] * (B["q"] - A["q"]) * (B["price"] - A["cost"])                # the units the lower price added
    cost = B["cust"] * B["q"] * (A["cost"] - B["cost"])
    print(f"\n== fall of the profit per tick, ticks {wa} to {wb} (both shops): units sold x (price - cost of a delivered unit)")
    print(f"  {wa}: {A['cust']:.1f} customers x {A['q']:.3f} units x ({A['price']:.2f} - {A['cost']:.2f}) = {pa:.0f}   (cash view {A['profit']:.0f})")
    print(f"  {wb}: {B['cust']:.1f} customers x {B['q']:.3f} units x ({B['price']:.2f} - {B['cost']:.2f}) = {pb:.0f}   (cash view {B['profit']:.0f})")
    print(f"  change {pb - pa:+.0f} per tick = customers {share:+.0f}  + price on the same units {price_only:+.0f}  + units added by the lower price {volume:+.0f}"
          f"  + unit cost {cost:+.0f}   (sum {share + price_only + volume + cost:+.0f})")
    print(f"  price net of the demand it bought: {price_only + volume:+.0f} ({100 * (price_only + volume) / (pb - pa):.0f}% of the fall); "
          f"unit cost {100 * cost / (pb - pa):.0f}%; customers {100 * share / (pb - pa):.0f}%")
