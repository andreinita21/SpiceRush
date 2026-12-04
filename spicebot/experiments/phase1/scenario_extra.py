#!/usr/bin/env python3
"""Extra local validations: uploaded-map geometry exposure, ZONE_PARALLEL auction, SSE limits, reference bots."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT_DIR = os.path.join(HERE, "results")
import io
import json
import subprocess
import sys
import time
import zipfile

sys.path.insert(0, HERE)
from probe import KEYS, SPECTATOR, Client, Stream, admin, cancel_running, new_game, show  # noqa: E402

REPO = REPO_ROOT
SCR = OUT_DIR  # playbot binary + logs live here (build: cd playbot && go build -o <this dir>/playbot_bin ./cmd/bot)
part = sys.argv[1] if len(sys.argv) > 1 else "all"
a = admin()
C = {n: Client(k) for n, k in KEYS.items()}


def upload_map():
    st, maps, _, _ = a.get("/admin/maps")
    for m in maps:
        if m["name"].startswith("ProbeGeo"):
            return m["id"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("map.yaml", "name: ProbeGeo\ndescription: default map re-uploaded with geometry (local probe)\n")
        for f in ("stores.yaml", "zones.yaml", "suppliers.yaml"):
            z.write(f"{REPO}/game-server/src/main/resources/config/{f}", f)
        z.write(f"{REPO}/player-console/assets/outline.json", "outline.json")
        z.write(f"{REPO}/player-console/assets/stores-geo.json", "stores-geo.json")
        z.write(f"{REPO}/player-console/assets/zones-geo.json", "zones-geo.json")
    data = buf.getvalue()
    boundary = "----probeboundary7f3a"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"probe.zip\"\r\n"
            f"Content-Type: application/zip\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=60)
    c.request("POST", "/admin/map/upload", body=body,
              headers={"X-Admin-Secret": "changeme-local", "Content-Type": f"multipart/form-data; boundary={boundary}"})
    r = c.getresponse()
    out = r.read().decode()
    print("upload:", r.status, out[:300])
    return json.loads(out)["mapId"]


def part_map_and_parallel():
    cancel_running()
    map_id = upload_map()
    gid = new_game("probe-parallel", ticks=30, tick_ms=500, auction_s=4, mapId=map_id, auctionStrategy="ZONE_PARALLEL")
    alpha = C["Team Alpha"]
    st, gm, _, _ = alpha.get("/game/map")
    data = gm.get("data")
    print("/game/map mapId:", gm.get("mapId"), "data keys:", list(data.keys()) if data else None)
    if data:
        print("  data.stores[0]:", json.dumps(data["stores"][0]))
        print("  data.zones[0]:", json.dumps(data["zones"][0]))
        print("  outline keys:", list(data["outline"].keys()))
        print("  stores with zones field:", sum(1 for s in data["stores"] if s.get("zones")), "of", len(data["stores"]))
    state = alpha.get("/game/state")[1]
    print("state stores sample (uploaded map names):", [s["name"] for s in state["stores"][:3]], "count", len(state["stores"]))
    streams = {}
    for n in KEYS:
        C[n].get("/teams/me")
        s = Stream(KEYS[n], n)
        s.start()
        s.connected.wait(5)
        streams[n] = s
    sa = streams["Team Alpha"]
    # --- SSE replacement / reconnect budget (Zeta) ---
    z1 = streams["Team Zeta"]
    z2 = Stream(KEYS["Team Zeta"], "Zeta#2")
    z2.start()
    z2.connected.wait(5)
    time.sleep(0.5)
    print("SSE replace: first stream alive?", z1.is_alive(), "| second status", z2.status)
    codes = []
    for i in range(14):
        zx = Stream(KEYS["Team Zeta"], f"Zeta#{i + 3}")
        zx.start()
        zx.connected.wait(5)
        codes.append(zx.status)
        if zx.status != 200:
            print("  reconnect rejected:", zx.status, getattr(zx, "error", "")[:200])
            break
    print("SSE reconnect statuses:", codes)
    # --- ZONE_PARALLEL auction ---
    show("start-auction", a.post(f"/admin/game/{gid}/start-auction"))
    idx = 0
    batches = []
    cur = {}
    closed = {}
    t_end = time.time() + 60
    plan_done = set()
    while time.time() < t_end:
        i, ev = sa.wait_for(lambda e: e[1] == "auction", timeout=6, start=idx)
        if ev is None:
            break
        idx = i + 1
        d = ev[2]
        if d["status"] == "CLOSED":
            closed[d["roundId"]] = d
            continue
        if d["roundId"] not in cur and d["currentHighBid"] == 0:
            cur[d["roundId"]] = d
        # wait briefly to collect the whole batch
        time.sleep(0.15)
        fresh = [e[2] for e in sa.events[idx:] if e[1] == "auction" and e[2]["status"] == "OPEN" and e[2]["currentHighBid"] == 0]
        for f in fresh:
            cur.setdefault(f["roundId"], f)
        batch_ids = tuple(sorted(cur))
        if batch_ids in plan_done:
            continue
        plan_done.add(batch_ids)
        rounds = [cur[r] for r in batch_ids]
        batches.append([(r["roundId"], r["storeName"], r["zoneNames"], r["endsAtEpochMs"]) for r in rounds])
        print(f"batch {len(batches)}: {len(rounds)} rounds, deadlines equal={len({r['endsAtEpochMs'] for r in rounds}) == 1}:",
              [(r["roundId"], r["storeName"], r["zoneNames"]) for r in rounds])
        A, B, G, D_, Ep = (C[x] for x in ("Team Alpha", "Team Beta", "Team Gamma", "Team Delta", "Team Epsilon"))
        if len(batches) == 1 and len(rounds) >= 3:
            r1, r2, r3 = rounds[0]["roundId"], rounds[1]["roundId"], rounds[2]["roundId"]
            show("P1 Beta 500 on r3", B.post("/auction/bid", {"roundId": r3, "amount": 500}))
            show("P1 Alpha 3000 on r1", A.post("/auction/bid", {"roundId": r1, "amount": 3000}))
            time.sleep(0.55)
            show("P1 Alpha 2000 on r2", A.post("/auction/bid", {"roundId": r2, "amount": 2000}))
            time.sleep(0.55)
            show("P1 Alpha 1000 on r3 (third lead, cap is 2)", A.post("/auction/bid", {"roundId": r3, "amount": 1000}))
        if len(batches) == 2 and len(rounds) >= 3:
            s1, s2, s3 = rounds[0]["roundId"], rounds[1]["roundId"], rounds[2]["roundId"]
            show("P2 Delta 100 on s2", D_.post("/auction/bid", {"roundId": s2, "amount": 100}))
            show("P2 Gamma 60000 on s1", G.post("/auction/bid", {"roundId": s1, "amount": 60000}))
            time.sleep(0.55)
            show("P2 Gamma 60000 on s2 (cannot afford both)", G.post("/auction/bid", {"roundId": s2, "amount": 60000}))
            show("P2 Epsilon 100000 on s3 (whole balance)", Ep.post("/auction/bid", {"roundId": s3, "amount": 100000}))
        cur = {}
        if len(batches) >= 3:
            break
    time.sleep(4.5)
    for e in sa.events[idx:]:
        if e[1] == "auction" and e[2]["status"] == "CLOSED":
            closed[e[2]["roundId"]] = e[2]
    for b in batches[:2]:
        for rid, name, zones, _ in b:
            d = closed.get(rid)
            owner = next((s["owner"] for s in alpha.get("/game/state")[1]["stores"] if s["name"] == name), None)
            print(f"  round {rid} {name}: winOutcome={d and d['winOutcome']} currentLeader={d and d['currentLeader']} high={d and d['currentHighBid']} -> owner={owner}")
    print("balances:", {n: C[n].get("/teams/me")[1]["balance"] for n in ("Team Alpha", "Team Beta", "Team Gamma", "Team Delta", "Team Epsilon")})
    show("cancel game", a.post(f"/admin/game/{gid}/cancel"))
    time.sleep(0.3)
    last_tick = [e for e in sa.events if e[1] == "tick"][-1]
    print("tick event after cancel:", json.dumps(last_tick[2])[:200])


def part_playbots():
    cancel_running()
    teams = ["Team Alpha", "Team Beta", "Team Gamma", "Team Delta"]
    gid = new_game("probe-playbots", ticks=50, tick_ms=500, auction_s=2, teams=teams)
    procs = []
    for n in teams:
        f = open(f"{SCR}/playbot_{n.split()[-1]}.log", "w")
        p = subprocess.Popen([f"{SCR}/playbot_bin", "--api-key", KEYS[n], "--log-level", "info"], stderr=f, stdout=f)
        procs.append((n, p, f))
    time.sleep(1.5)
    spec = Stream(SPECTATOR, "spectator")
    spec.start()
    spec.connected.wait(5)
    show("start-auction", a.post(f"/admin/game/{gid}/start-auction"))
    t0 = time.time()
    while time.time() - t0 < 120:
        ticks = spec.of("tick")
        if ticks and ticks[-1][2]["phase"] == "FINISHED":
            break
        time.sleep(0.5)
    time.sleep(1)
    res = a.get(f"/admin/game/{gid}/results")[1]
    print("playbot standings:", json.dumps([{k: s[k] for k in ("rank", "teamName", "finalScore", "balance", "totalRevenue", "ownedStores")} for s in res["standings"]]))
    wins = [(e[2]["storeName"], e[2]["currentLeader"], e[2]["currentHighBid"]) for e in spec.of("auction") if e[2]["status"] == "CLOSED" and e[2]["winOutcome"] != "NO_BIDS"]
    print("auction wins:", wins)
    lb = spec.of("tick")[-1][2]["leaderboard"]
    print("final leaderboard:", json.dumps(lb))
    for n, p, f in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.terminate()
        f.close()
        lines = open(f.name).read().splitlines()
        bids = [l for l in lines if "placing bid" in l]
        fails = [l for l in lines if "failed" in l]
        print(f"--- {n}: {len(lines)} log lines, bids placed={len(bids)}, failures={len(fails)}")
        for l in (bids[:3] + fails[:2] + [l for l in lines if "submitting" in l][:1] + [l for l in lines if "setting price" in l][:1] + lines[-1:]):
            print("    ", l[:230])


if part in ("all", "parallel"):
    part_map_and_parallel()
if part in ("all", "playbots"):
    part_playbots()
