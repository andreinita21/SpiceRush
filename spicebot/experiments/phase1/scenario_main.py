#!/usr/bin/env python3
"""Scripted full game against the LOCAL server to validate rules empirically.

All teams are driven by this script, so every price/stock/contract is known and the
reference engine (engine_ref.py) can be compared tick by tick with server output.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT_DIR = os.path.join(HERE, "results")
import json
import sys
import time

sys.path.insert(0, HERE)
from probe import KEYS, Client, Stream, admin, cancel_running, new_game, show  # noqa: E402
import engine_ref as E  # noqa: E402

OUT = os.path.join(OUT_DIR, "E2_scripted_game.jsonl")
TICKS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
TICK_MS = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
ROUND_S = int(sys.argv[3]) if len(sys.argv) > 3 else 3
TRACE = sys.argv[4] if len(sys.argv) > 4 else None  # optional: write a replayable server trace here
trace_actions = []

OWNERS = {
    "Sunstone Trading Post": "Team Alpha", "White Cliff Caravan Market": "Team Alpha",
    "Mirage Trading Post": "Team Beta", "Juniper Water Market": "Team Beta",
    "Malachite Salt Shop": "Team Gamma", "Dustveil Trade Depot": "Team Gamma",
    "Ginger Salt Shop": "Team Delta",
    "Aloe Water Market": "Team Epsilon", "Goldsand Trading Post": "Team Epsilon",
}
T1_POOL = {"Gazelle Supply Counter", "Sandfire Exchange"}
findings = []


def note(msg):
    print("  >>", msg)
    findings.append(msg)


def main():
    cancel_running()
    a = admin()
    gid = new_game("probe-main", ticks=TICKS, tick_ms=TICK_MS, auction_s=ROUND_S)
    print("game", gid)
    C = {n: Client(k) for n, k in KEYS.items()}
    alpha = C["Team Alpha"]
    st0 = alpha.get("/game/state")[1]
    store_id = {s["name"]: s["id"] for s in st0["stores"]}
    store_name = {v: k for k, v in store_id.items()}
    zone_pop = {z["name"]: z["population"] for z in st0["zones"]}
    zone_id = {z["name"]: z["id"] for z in st0["zones"]}
    caps = {}
    for n, i in store_id.items():
        caps[i] = alpha.get(f"/stores/{i}")[1]["shelfCapacity"]
    suppliers = alpha.get("/suppliers")[1]
    print("auctionSettings", st0["auctionSettings"])

    # ---- LOBBY: identify + streams (Theta never shows up => DNS; Eta identifies only => DNQ) ----
    streams = {}
    for n in KEYS:
        if n == "Team Theta":
            continue
        show(f"me {n}", C[n].get("/teams/me"))
        s = Stream(KEYS[n], n)
        s.start()
        s.connected.wait(5)
        streams[n] = s
    time.sleep(0.5)
    sa = streams["Team Alpha"]
    print("alpha snapshot events:", [(e[1], json.dumps(e[2])[:160]) for e in sa.events])
    show("display name", C["Team Eta"].put("/teams/me", {"displayName": "Eta Probe"}))
    show("display name dup", C["Team Zeta"].put("/teams/me", {"displayName": "eta  probe"}))
    lob = alpha.get("/game/state")[1]
    print("lobbyTeams", lob.get("lobbyTeams"))

    # ---- AUCTION ----
    t_start = time.time()
    show("start-auction", a.post(f"/admin/game/{gid}/start-auction"))
    seen, closed = set(), {}
    idx = 0
    owned = {n: [] for n in KEYS}
    did = {"t1": False, "cap": False, "late": False, "snipe": False, "price": False}
    zone_of_store = {}
    arrival_lag = []
    n_stores = len(store_id)
    while len(closed) < n_stores:
        i, ev = sa.wait_for(lambda e: e[1] == "auction", timeout=ROUND_S + 5, start=idx)
        if ev is None:
            print("timeout waiting auction event; closed", len(closed))
            break
        idx = i + 1
        t_arr, _, d = ev
        rid = d["roundId"]
        if d["status"] == "CLOSED":
            closed[rid] = d
            continue
        if rid in seen:
            continue
        seen.add(rid)
        name = d["storeName"]
        zone_of_store[name] = d["zoneNames"]
        start_ms = d["endsAtEpochMs"] - ROUND_S * 1000
        arrival_lag.append(t_arr * 1000 - start_ms)
        deadline = d["endsAtEpochMs"] / 1000.0
        if len(seen) == 1:
            print("first OPEN event:", json.dumps(d))
        owner = OWNERS.get(name)
        if owner:
            show(f"[{name}] Zeta 500", C["Team Zeta"].post("/auction/bid", {"roundId": rid, "amount": 500}))
            if owner == "Team Alpha" and owned["Team Alpha"] and not did["snipe"]:
                did["snipe"] = True
                # late-snipe timing test: send so that it should arrive ~25 ms before the deadline
                while time.time() < deadline - 0.025:
                    time.sleep(0.002)
                t_send = time.time()
                r = show(f"[{name}] Alpha SNIPE at T-{(deadline - t_send) * 1000:.0f}ms", alpha.post("/auction/bid", {"roundId": rid, "amount": 1000}))
                note(f"snipe sent {(deadline - t_send) * 1000:.0f} ms before deadline -> HTTP {r[0]} {r[1]} in {r[3]:.0f} ms")
                if r[0] == 200:
                    owned[owner].append(name)
            else:
                r = show(f"[{name}] {owner} 1000", C[owner].post("/auction/bid", {"roundId": rid, "amount": 1000}))
                if r[0] == 200:
                    owned[owner].append(name)
                if owner == "Team Alpha" and not did["price"]:
                    did["price"] = True
            continue
        if name in T1_POOL and not did["t1"]:
            did["t1"] = True
            D_, B_, G_, Ep, Z_ = (C[x] for x in ("Team Delta", "Team Beta", "Team Gamma", "Team Epsilon", "Team Zeta"))
            show("T1 Delta 100", D_.post("/auction/bid", {"roundId": rid, "amount": 100}))
            show("T1 Delta 200 immediately (expect 429 cooldown)", D_.post("/auction/bid", {"roundId": rid, "amount": 200}))
            show("T1 Beta 100 (expect 400 BID_TOO_LOW)", B_.post("/auction/bid", {"roundId": rid, "amount": 100}))
            show("T1 Beta 150 immediately (expect 429: rejected attempt consumed cooldown)", B_.post("/auction/bid", {"roundId": rid, "amount": 150}))
            show("T1 Gamma decimal (expect 400)", G_.req("POST", "/auction/bid", raw_body='{"roundId": %d, "amount": 150.5}' % rid))
            show("T1 Gamma right after malformed (expect 429 if malformed consumed cooldown)", G_.post("/auction/bid", {"roundId": rid, "amount": 101}))
            show("T1 Epsilon > balance (expect 400 INSUFFICIENT_FUNDS)", Ep.post("/auction/bid", {"roundId": rid, "amount": 100001}))
            show("T1 Zeta > maxBid (expect 400 BID_OUT_OF_RANGE)", Z_.post("/auction/bid", {"roundId": rid, "amount": 1000001}))
            time.sleep(0.55)
            show("T1 Delta 200 (expect 409 ALREADY_LEADING)", D_.post("/auction/bid", {"roundId": rid, "amount": 200}))
            show("T1 Zeta wrong round (expect 409 NO_OPEN_ROUND)", Z_.post("/auction/bid", {"roundId": 999999, "amount": 300}))
            show("T1 Beta string amount (expect 400)", B_.req("POST", "/auction/bid", raw_body='{"roundId": %d, "amount": "150"}' % rid))
            time.sleep(0.55)
            show("T1 Beta amount 0 (expect 400 validation)", B_.post("/auction/bid", {"roundId": rid, "amount": 0}))
            time.sleep(0.55)
            show("T1 Beta missing amount (expect 400)", B_.req("POST", "/auction/bid", raw_body='{"roundId": %d}' % rid))
            owned["Team Delta"].append(name)
            continue
        if len(owned["Team Delta"]) >= 2 and not did["cap"]:
            # wait until Delta's second store is actually awarded
            did["cap"] = True
            show("CAP Delta at store cap (expect 409 STORE_LIMIT_REACHED)", C["Team Delta"].post("/auction/bid", {"roundId": rid, "amount": 5}))
            # price setting during AUCTION
            sid = store_id[owned["Team Delta"][0]]
            show("price during AUCTION on owned store (expect 200)", C["Team Delta"].put(f"/stores/{sid}/pricing", {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 45}))
            show("price on someone else's store (expect 400)", C["Team Zeta"].put(f"/stores/{sid}/pricing", {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 45}))
            show("price bad category (expect 400)", C["Team Delta"].put(f"/stores/{sid}/pricing", {"productCategory": "SPICE", "qualityTier": "STANDARD", "price": 45}))
            show("price 0 (expect 400)", C["Team Delta"].put(f"/stores/{sid}/pricing", {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 0}))
            show("price decimal (expect 400)", C["Team Delta"].req("PUT", f"/stores/{sid}/pricing", raw_body='{"productCategory":"PRODUCE","qualityTier":"STANDARD","price":45.5}'))
            show("GET own store during auction", C["Team Delta"].get(f"/stores/{sid}"))
            show("GET rival store during auction", C["Team Zeta"].get(f"/stores/{sid}"))
            continue
        if not did["late"]:
            did["late"] = True
            while time.time() < deadline + 0.03:
                time.sleep(0.002)
            show("LATE Zeta bid 30ms after deadline (expect 409 expired/closed)", C["Team Zeta"].post("/auction/bid", {"roundId": rid, "amount": 5}))
            continue
    t_auction_end = time.time()
    print(f"auction took {t_auction_end - t_start:.1f}s; event arrival lag after round start (ms): min={min(arrival_lag):.0f} max={max(arrival_lag):.0f}")
    outcomes = {}
    for d in closed.values():
        outcomes.setdefault(d["winOutcome"], []).append(d["storeName"])
    print("winOutcomes:", {k: len(v) for k, v in outcomes.items()})
    print("sample CLOSED event:", json.dumps(next(iter(closed.values()))))

    # ---- transition to PLAYING ----
    last_deadline = max(d["endsAtEpochMs"] for d in closed.values()) / 1000.0
    t_playing = None
    for _ in range(400):
        s = alpha.get("/game/state")[1]
        if s["phase"] == "PLAYING":
            t_playing = time.time()
            break
        time.sleep(0.005)
    print(f"phase PLAYING observed {1000 * (t_playing - last_deadline):.0f} ms after last round deadline; tick={s['tick']}")
    state = alpha.get("/game/state")[1]
    owner_of = {s_["name"]: s_["owner"] for s_ in state["stores"]}
    print("owners:", {k: v for k, v in owner_of.items() if v})
    print("balances:", {n: C[n].get("/teams/me")[1]["balance"] for n in KEYS if n != "Team Theta"})
    print("stale keep-alive reconnects so far:", {n: getattr(C[n], "stale", 0) for n in KEYS})
    t1name = owned["Team Delta"][1] if len(owned["Team Delta"]) > 1 else None

    def price(team, sname, p):
        r = C[team].put(f"/stores/{store_id[sname]}/pricing", {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": p})
        if r[0] != 200:
            print("PRICE FAIL", team, sname, p, r[:2])
        model.set_price(store_id[sname], p)
        trace_actions.append({"after_tick": model.tick, "type": "price", "team": team, "store": store_id[sname], "price": p})

    def contract(team, sname, sup, q, p, dur, expect=200, label=""):
        r = C[team].post("/contracts", {"supplierId": sup, "storeId": store_id[sname], "quantityPerTick": q, "offeredPrice": p, "durationTicks": dur})
        if r[0] != expect:
            print("CONTRACT UNEXPECTED", team, sname, sup, q, p, dur, r[:2])
        if r[0] == 200:
            c = model.submit(team, sup, store_id[sname], q, p, dur)
            pending.append((team, c))
            trace_actions.append({"after_tick": model.tick, "type": "contract", "ref": c.id, "team": team, "supplier": sup,
                                  "store": store_id[sname], "qty": q, "price": p, "duration": dur})
            return c
        if label:
            show(label, r)
        return None

    # ---- reference model ----
    params = E.Params(playing_ticks=TICKS)
    zones = []
    for zname, zid in zone_id.items():
        members = [store_id[n] for n, zs in zone_of_store.items() if zname in zs]
        zones.append(E.Zone(zid, zname, zone_pop[zname], sorted(members)))
    stores = [E.Store(i, n, caps[i], owner_of[n], 3.0) for n, i in store_id.items()]
    sups = [E.Supplier(s_["id"], s_["name"], s_["pricePerUnit"], s_["capacityPerTick"]) for s_ in suppliers]
    bal = {n: (C[n].get("/teams/me")[1]["balance"] if n != "Team Theta" else st0["auctionSettings"]["startingBalance"]) for n in KEYS}
    model = E.World(params, zones, stores, sups, bal)
    pending = []
    model.set_price(store_id[owned["Team Delta"][0]], 45)  # set during auction
    trace_actions.append({"after_tick": 0, "type": "price", "team": "Team Delta", "store": store_id[owned["Team Delta"][0]], "price": 45})
    trace_setup = {
        "playing_ticks": TICKS,
        "zones": [{"id": z.id, "name": z.name, "population": z.population, "stores": z.store_ids} for z in zones],
        "stores": [{"id": s_.id, "name": s_.name, "capacity": s_.capacity, "owner": s_.owner} for s_ in stores],
        "suppliers": [{"id": s_.id, "name": s_.name, "price": s_.price, "capacity": s_.capacity} for s_ in sups],
        "balances": dict(bal),
    }
    trace_ticks = []

    S18 = next(s_["id"] for s_ in suppliers if s_["pricePerUnit"] == 18)
    S19 = next(s_["id"] for s_ in suppliers if s_["pricePerUnit"] == 19)
    S22 = next(s_["id"] for s_ in suppliers if s_["pricePerUnit"] == 22)
    S23 = [s_["id"] for s_ in suppliers if s_["pricePerUnit"] == 23]
    S24 = [s_["id"] for s_ in suppliers if s_["pricePerUnit"] == 24]
    DM = params.max_duration()

    # tick-0 actions
    t_act0 = time.time()
    price("Team Alpha", "Sunstone Trading Post", 1000000)
    price("Team Alpha", "White Cliff Caravan Market", 40)
    price("Team Beta", "Juniper Water Market", 33)
    price("Team Gamma", "Malachite Salt Shop", 30)
    price("Team Gamma", "Dustveil Trade Depot", 30)
    if t1name:
        price("Team Delta", t1name, 64)
    price("Team Epsilon", "Aloe Water Market", 1)
    price("Team Epsilon", "Goldsand Trading Post", 50)
    c1 = contract("Team Alpha", "White Cliff Caravan Market", S18, 150, 18, DM)
    c2 = contract("Team Beta", "Juniper Water Market", S18, 200, 18, DM)
    c3 = contract("Team Delta", "Ginger Salt Shop", S18, 400, 19, DM)
    c4 = contract("Team Gamma", "Malachite Salt Shop", S19, 60, 19, DM)
    c5 = contract("Team Epsilon", "Aloe Water Market", S19, 50, 19, 1)
    c6 = contract("Team Epsilon", "Aloe Water Market", S19, 50, 19, 2)
    c7 = contract("Team Epsilon", "Goldsand Trading Post", S24[0], 30, 30, DM)
    c8 = contract("Team Beta", "Juniper Water Market", S19, 40, 19, DM)
    c9 = contract("Team Delta", t1name, S22, 300, 22, DM) if t1name else None
    print(f"tick-0 actions took {1000 * (time.time() - t_act0):.0f} ms; tick now {alpha.get('/game/state')[1]['tick']}")
    wc = store_id["White Cliff Caravan Market"]
    A = "Team Alpha"
    show("probe duration 9999", C[A].post("/contracts", {"supplierId": S18, "storeId": wc, "quantityPerTick": 1, "offeredPrice": 18, "durationTicks": 9999}))
    show("probe price below list", C[A].post("/contracts", {"supplierId": S18, "storeId": wc, "quantityPerTick": 1, "offeredPrice": 17, "durationTicks": 2}))
    show("probe qty over capacity", C[A].post("/contracts", {"supplierId": S18, "storeId": wc, "quantityPerTick": 594, "offeredPrice": 18, "durationTicks": 2}))
    show("probe unknown supplier", C[A].post("/contracts", {"supplierId": 9999, "storeId": wc, "quantityPerTick": 1, "offeredPrice": 18, "durationTicks": 2}))
    show("probe not-owned store", C[A].post("/contracts", {"supplierId": S18, "storeId": store_id["Juniper Water Market"], "quantityPerTick": 1, "offeredPrice": 18, "durationTicks": 2}))
    show("probe decimal qty", C[A].req("POST", "/contracts", raw_body='{"supplierId": %d, "storeId": %d, "quantityPerTick": 1.5, "offeredPrice": 18, "durationTicks": 2}' % (S18, wc)))
    show("probe missing field", C[A].req("POST", "/contracts", raw_body='{"supplierId": %d, "storeId": %d, "quantityPerTick": 1, "offeredPrice": 18}' % (S18, wc)))
    show("probe unaffordable", C[A].post("/contracts", {"supplierId": S24[1], "storeId": wc, "quantityPerTick": 793, "offeredPrice": 1000000, "durationTicks": DM}))
    show("probe storeless team contract", C["Team Zeta"].post("/contracts", {"supplierId": S18, "storeId": wc, "quantityPerTick": 1, "offeredPrice": 18, "durationTicks": 2}))
    show("probe bid during PLAYING", C[A].post("/auction/bid", {"roundId": 1, "amount": 5}))
    show("probe display name during PLAYING", C[A].put("/teams/me", {"displayName": "x"}))
    show("suppliers at tick 0", (200, [(s_["id"], s_["usedCapacity"]) for s_ in alpha.get("/suppliers")[1]], {}, 0))

    # ---- tick loop ----
    log = open(OUT, "w")
    mism = 0
    tick_times = []
    ti = 0
    cid_map = {}  # model contract id -> server id

    def refresh_cids(team):
        evs = streams[team].of("contracts")
        if not evs:
            return
        live = evs[-1][2]["contracts"]
        for tm, c in pending:
            if tm != team or c.id in cid_map:
                continue
            for lc in live:
                if (lc["supplierId"], lc["storeId"], lc["quantityPerTick"], lc["offeredPrice"], lc["durationTicks"], lc["endTick"]) == \
                        (c.supplier, c.store, c.qty, c.price, c.duration, c.end) and lc["contractId"] not in cid_map.values():
                    cid_map[c.id] = lc["contractId"]
                    break

    def cancel(team, c, label):
        refresh_cids(team)
        sid = cid_map.get(c.id)
        b0 = C[team].get("/teams/me")[1]["balance"]
        r = C[team].delete(f"/contracts/{sid}")
        b1 = C[team].get("/teams/me")[1]["balance"]
        exp = model.cancel(c.id) if r[0] == 200 else None
        if r[0] == 200:
            trace_actions.append({"after_tick": model.tick, "type": "cancel", "ref": c.id, "team": team, "refund": b1 - b0})
        note(f"{label}: HTTP {r[0]} {r[1]} server refund={b1 - b0} model refund={exp} (status was {c.status if exp is None else 'live'}, start={c.start})")
        return sid

    while True:
        i, ev = sa.wait_for(lambda e: e[1] == "tick" and e[2]["tick"] > model.tick, timeout=15, start=ti)
        if ev is None:
            print("timeout waiting for tick")
            break
        ti = i + 1
        t_arr, _, d = ev
        tick = d["tick"]
        tick_times.append((tick, t_arr))
        if tick != model.tick + 1:
            print(f"!! skipped tick: got {tick} model at {model.tick}")
        info = model.step()
        time.sleep(0.12)  # let zone-stats/market/contracts for this tick arrive
        zs = [e for e in sa.of("zone-stats")][-1][2]
        srv_rating = {}
        for z in zs["zones"]:
            for s_ in z["stores"]:
                srv_rating[s_["storeId"]] = s_["rating"]
        srv_stock = {}
        for n, s in streams.items():
            m = s.of("market")
            if m:
                for st in m[-1][2]["stores"]:
                    srv_stock[st["storeId"]] = st["usedShelfSpace"]
        lb = {e["teamName"]: e for e in d["leaderboard"]}
        row = {"tick": tick, "phase": d["phase"], "t": t_arr, "mism": []}
        for sid, st in model.stores.items():
            if abs(st.rating - srv_rating.get(sid, -1)) > 1e-9:
                row["mism"].append(("rating", store_name[sid], st.rating, srv_rating.get(sid)))
            if st.owner and (st.stock or 0) != srv_stock.get(sid, 0):
                row["mism"].append(("stock", store_name[sid], st.stock, srv_stock.get(sid)))
        for n in KEYS:
            if n not in lb:
                row["mism"].append(("missing-lb", n))
                continue
            if lb[n]["balance"] != model.balance[n]:
                row["mism"].append(("balance", n, model.balance[n], lb[n]["balance"]))
            if lb[n]["totalRevenue"] != model.revenue[n]:
                row["mism"].append(("revenue", n, model.revenue[n], lb[n]["totalRevenue"]))
            if lb[n]["score"] != model.score(n):
                row["mism"].append(("score", n, model.score(n), lb[n]["score"]))
        trace_ticks.append({"tick": tick, "phase": d["phase"], "ratings": {str(k): v for k, v in srv_rating.items()},
                            "stock": {str(k): v for k, v in srv_stock.items()},
                            "leaderboard": {e["teamName"]: [e["score"], e["balance"], e["totalRevenue"]] for e in d["leaderboard"]}})
        row["sold"] = {store_name[k]: v for k, v in info["sold"].items()}
        row["willing"] = {store_name[k]: v for k, v in info["willing"].items()}
        row["ratings"] = {store_name[k]: srv_rating[k] for k in info["sold"]}
        row["lb"] = d["leaderboard"]
        log.write(json.dumps(row) + "\n")
        if row["mism"]:
            mism += 1
            print(f"tick {tick}: MISMATCH {row['mism'][:6]}")
        elif tick <= 6 or tick % 10 == 0:
            print(f"tick {tick}: OK phase={d['phase']} sold={row['sold']}")
        if tick == 1:
            note("tick1 ratings: " + json.dumps({store_name[k]: round(srv_rating[k], 6) for k in info["sold"]}))
            print("contracts event (Alpha) after tick 1:", json.dumps(streams[A].of("contracts")[-1][2]))
            print("contracts event (Epsilon) after tick 1:", json.dumps(streams["Team Epsilon"].of("contracts")[-1][2]))
            print("contracts event (Beta) after tick 1:", json.dumps(streams["Team Beta"].of("contracts")[-1][2]))
            print("market event (Alpha):", json.dumps(streams[A].of("market")[-1][2]))
            print("suppliers after tick 1:", [(s_["id"], s_["usedCapacity"]) for s_ in alpha.get("/suppliers")[1]])
        if d["phase"] == "FINISHED":
            break
        # scripted actions after tick `tick`
        if tick == 2:
            price(A, "Sunstone Trading Post", 40)
            contract(A, "Sunstone Trading Post", S19, 100, 19, DM)
            cancel("Team Beta", c2, "cancel QUEUED c2 (Beta, 200x18xDM)")
            print("GET own store:", json.dumps(C[A].get(f"/stores/{wc}")[1]))
            print("GET rival store as player:", json.dumps(C["Team Beta"].get(f"/stores/{wc}")[1]))
            st2 = alpha.get("/game/state")[1]
            print("state store entry (own):", json.dumps(next(s_ for s_ in st2["stores"] if s_["id"] == wc)))
            print("state store entry (rival):", json.dumps(next(s_ for s_ in st2["stores"] if s_["name"] == "Juniper Water Market")))
        if tick == 3:
            sid = cancel("Team Gamma", c4, "cancel ACTIVE c4 (Gamma, 60x19xDM) after tick 3")
            show("double cancel (expect 409)", C["Team Gamma"].delete(f"/contracts/{sid}"))
            refresh_cids("Team Alpha")
            show("cancel someone else's contract (expect 400)", C["Team Gamma"].delete(f"/contracts/{cid_map.get(c1.id)}"))
            show("cancel unknown contract (expect 400)", C["Team Gamma"].delete("/contracts/999999"))
            if c9:
                cancel("Team Delta", c9, "cancel ACTIVE c9 (Delta, 300x22xDM) after tick 3")
        if tick >= 3 and tick % 3 == 0 and tick + 2 < TICKS:
            contract(A, "White Cliff Caravan Market", S23[0], 150, 23, DM)
            contract("Team Beta", "Juniper Water Market", S23[1], 120, 23, DM)
            contract("Team Epsilon", "Goldsand Trading Post", S24[0], 30, 24, DM)
            contract("Team Delta", "Ginger Salt Shop", S24[1], 100, 24, DM)
        if tick == TICKS - 3:
            # leave contracts alive across the end: one QUEUED-at-end candidate and one ACTIVE
            contract(A, "Sunstone Trading Post", S22, 50, 22, DM)
        if tick == TICKS - 1:
            contract(A, "Sunstone Trading Post", S22, 10, 22, DM)
    log.close()
    if TRACE:
        with open(TRACE, "w") as fh:
            json.dump({"_comment": "Recorded from the organizers' real server by experiments/phase1/scenario_main.py (E2). "
                                   "Actions are what the script sent; ticks are what the server reported.",
                       "setup": trace_setup, "actions": trace_actions, "ticks": trace_ticks}, fh, indent=1)
        print("trace written:", TRACE, "actions", len(trace_actions), "ticks", len(trace_ticks))
    print("tick intervals (ms):", [round(1000 * (b[1] - a_[1])) for a_, b in zip(tick_times, tick_times[1:])][:12], "...")
    print(f"first tick arrived {1000 * (tick_times[0][1] - t_playing):.0f} ms after PLAYING observed, {1000 * (tick_times[0][1] - last_deadline):.0f} ms after last auction deadline")
    print("ticks with mismatches:", mism, "of", len(tick_times))
    time.sleep(0.5)
    print("final leaderboard:", json.dumps(alpha.get("/leaderboard")[1]))
    print("model scores:", {n: model.score(n) for n in KEYS})
    print("final contracts (Alpha):", json.dumps(streams[A].of("contracts")[-1][2]))
    show("post-finish contract", C[A].post("/contracts", {"supplierId": S18, "storeId": wc, "quantityPerTick": 1, "offeredPrice": 18, "durationTicks": 2}))
    show("post-finish price", C[A].put(f"/stores/{wc}/pricing", {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 41}))
    show("post-finish state phase", (200, {k: alpha.get("/game/state")[1][k] for k in ("phase", "tick")}, {}, 0))
    res = a.get(f"/admin/game/{gid}/results")[1]
    print("results standings:", json.dumps(res["standings"]))
    gs = a.get(f"/admin/game/{gid}/status")[1]
    print("game status teams:", json.dumps(gs.get("teams")))
    lobby = a.get("/admin/lobby")[1]
    print("lobby classification:", [(t["name"], t.get("classificationStatus")) for t in lobby["teams"]])
    print("\nFINDINGS:")
    for f in findings:
        print(" -", f)


if __name__ == "__main__":
    main()
