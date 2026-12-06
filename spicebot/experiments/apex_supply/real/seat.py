# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""seat.py: the demand a team's stores faced, tick by tick, read from the sales table.

pool_t = demanded_t / (1 - price_t / R) with price_t = revenue_t / sold_t (the price in effect) and
R = k x mean list price (k = 3: the documented elasticity; checked below on the data)."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import Match, rows


def seat(key, team, k=3.0):
    m = Match(key)
    R = k * sum(p for _, p, _ in m.sup.values()) / len(m.sup)
    owners = {}
    for sid, by in m.stores_by_tick().items():
        for t, r in by.items():
            if r["owner"] == team:
                owners[sid] = True
    stores = sorted(owners)
    per = {}  # tick -> dict(demanded, sold, revenue)
    for r in rows(key, "db/sales.csv"):
        sid = int(r["STORE_ID"])
        if sid not in owners:
            continue
        t = int(r["TICK"])
        d = per.setdefault(t, {}).setdefault(sid, [0, 0, 0])
        d[0] += int(r["ITEMS_DEMANDED"]); d[1] += int(r["ITEMS_SOLD"]); d[2] += int(float(r["REVENUE"]))
    return m, R, stores, per


if __name__ == "__main__":
    key, team = sys.argv[1], sys.argv[2]
    m, R, stores, per = seat(key, team)
    print(f"{key} {team}: R = {R:.2f}; stores {stores}")
    prices = {}
    for r in rows(key, "db/price_changes.csv"):
        if int(r["STORE_ID"]) in stores:
            prices.setdefault(int(r["STORE_ID"]), []).append((int(r["TICK"]), int(r["PRICE"])))
    for sid in stores:
        print(f"  store {sid} price changes (tick, price): {prices.get(sid, [])[:40]}")
    for t in sorted(per)[:60]:
        cells = []
        for sid in stores:
            dem, sold, rev = per[t].get(sid, (0, 0, 0))
            price = rev / sold if sold else None
            pool = dem / (1 - price / R) if (price and price < R and dem) else None
            cells.append(f"[{sid}] demanded {dem:4d} sold {sold:4d} price {'-' if price is None else f'{price:5.1f}'} pool {'-' if pool is None else f'{pool:6.0f}'}")
        print(f"  t{t:3d} " + "  ".join(cells))
