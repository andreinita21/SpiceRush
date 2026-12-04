#!/usr/bin/env python3
"""Throwaway probe harness for validating Spice Rush server behaviour locally.

Stdlib only. Talks ONLY to a local development server (127.0.0.1).
Usage: python3 probe.py <scenario> [args]
"""
import http.client
import json
import sys
import threading
import time
import urllib.parse

BASE = "http://127.0.0.1:8080"
ADMIN = "changeme-local"
KEYS = {
    "Team Alpha": "alpha-key-0000000100000000000000",
    "Team Beta": "beta-key-00000000200000000000000",
    "Team Gamma": "gamma-key-0000000300000000000000",
    "Team Delta": "delta-key-0000000400000000000000",
    "Team Epsilon": "epsilon-key-00000050000000000000",
    "Team Zeta": "zeta-key-00000006000000000000000",
    "Team Eta": "eta-key-000000007000000000000000",
    "Team Theta": "theta-key-0000000800000000000000",
}
SPECTATOR = "spectator00000000000000000000000"


class Client:
    def __init__(self, api_key=None, admin=None, base=BASE):
        u = urllib.parse.urlparse(base)
        self.host, self.port = u.hostname, u.port
        self.key, self.admin = api_key, admin
        self.local = threading.local()

    def _conn(self):
        c = getattr(self.local, "c", None)
        if c is None:
            c = http.client.HTTPConnection(self.host, self.port, timeout=15)
            self.local.c = c
        return c

    def req(self, method, path, body=None, raw_body=None):
        headers = {}
        if self.key:
            headers["X-Api-Key"] = self.key
        if self.admin:
            headers["X-Admin-Secret"] = self.admin
        data = None
        if raw_body is not None:
            data = raw_body.encode()
            headers["Content-Type"] = "application/json"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        t0 = time.time()
        r = raw = None
        for attempt in (0, 1):
            c = self._conn()
            try:
                c.request(method, path, body=data, headers=headers)
                r = c.getresponse()
                raw = r.read()
                break
            except (http.client.HTTPException, OSError) as e:
                # stale keep-alive connection closed by the server: reconnect once (probe only)
                c.close()
                self.local.c = None
                self.stale = getattr(self, "stale", 0) + 1
                if attempt:
                    return 0, {"transport_error": repr(e)}, {}, (time.time() - t0) * 1000
        dt = (time.time() - t0) * 1000
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = raw.decode(errors="replace")
        return r.status, parsed, {k.lower(): v for k, v in r.getheaders()}, dt

    def get(self, path):
        return self.req("GET", path)

    def post(self, path, body=None):
        return self.req("POST", path, body)

    def put(self, path, body=None):
        return self.req("PUT", path, body)

    def delete(self, path):
        return self.req("DELETE", path)


class Stream(threading.Thread):
    """Collects SSE events with local arrival timestamps."""

    def __init__(self, api_key, label, base=BASE):
        super().__init__(daemon=True)
        u = urllib.parse.urlparse(base)
        self.host, self.port = u.hostname, u.port
        self.key, self.label = api_key, label
        self.events = []
        self.status = None
        self.stop = False
        self.connected = threading.Event()
        self.cond = threading.Condition()

    def run(self):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=120)
        try:
            conn.request("GET", "/stream", headers={"X-Api-Key": self.key, "Accept": "text/event-stream"})
            r = conn.getresponse()
            self.status = r.status
            self.connected.set()
            if r.status != 200:
                self.error = r.read().decode(errors="replace")
                return
            ev, data = None, []
            while not self.stop:
                line = r.readline()
                if not line:
                    break
                line = line.decode().rstrip("\r\n")
                if line == "":
                    if ev is not None or data:
                        try:
                            payload = json.loads("\n".join(data)) if data else None
                        except ValueError:
                            payload = "\n".join(data)
                        with self.cond:
                            self.events.append((time.time(), ev, payload))
                            self.cond.notify_all()
                    ev, data = None, []
                elif line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
        except Exception as e:  # noqa: BLE001 - probe only
            self.error = repr(e)
            self.connected.set()

    def wait_for(self, pred, timeout=30.0, start=0):
        """Return (index, event) of the first event at index >= start matching pred."""
        deadline = time.time() + timeout
        i = start
        with self.cond:
            while True:
                while i < len(self.events):
                    if pred(self.events[i]):
                        return i, self.events[i]
                    i += 1
                left = deadline - time.time()
                if left <= 0:
                    return None, None
                self.cond.wait(left)

    def of(self, name):
        return [e for e in list(self.events) if e[1] == name]


def admin():
    return Client(admin=ADMIN)


def j(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=False)


def show(label, res):
    status, body, headers, dt = res
    extra = {k: headers[k] for k in ("retry-after", "x-limit-budget") if k in headers}
    print(f"{label}: HTTP {status} ({dt:.0f} ms) {j(body) if body is not None else ''} {extra if extra else ''}")
    return res


def new_game(name="probe", ticks=40, tick_ms=500, auction_s=2, teams=None, balance=100000, **extra):
    a = admin()
    st, body, _, _ = a.get("/admin/teams")
    all_teams = [t for t in body if not t.get("spectator")]
    if teams is not None:
        all_teams = [t for t in all_teams if t["name"] in teams]
    req = {"name": name, "tickIntervalMs": tick_ms, "playingTicks": ticks,
           "auctionRoundDurationSeconds": auction_s, "startingBalance": balance,
           "participatingTeamIds": [t["id"] for t in all_teams], "mapId": None}
    req.update(extra)
    st, body, _, _ = a.post("/admin/game/init", req)
    if st != 200:
        raise SystemExit(f"init failed: {st} {body}")
    gid = body["gameId"]
    st, body, _, _ = a.post(f"/admin/game/{gid}/publish")
    if st != 200:
        raise SystemExit(f"publish failed: {st} {body}")
    return gid


def cancel_running():
    a = admin()
    st, games, _, _ = a.get("/admin/games")
    for g in games or []:
        if g["status"] in ("CREATED", "AUCTION", "PLAYING"):
            print("cancelling game", g["gameId"], g["status"], a.post(f"/admin/game/{g['gameId']}/cancel")[0])
    for g in games or []:
        if g["status"] == "DRAFT":
            a.delete(f"/admin/game/{g['gameId']}")


if __name__ == "__main__":
    print("library module; import scenarios from probe_scenarios.py")
