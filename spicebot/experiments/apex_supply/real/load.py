# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""Loader for the full server exports of the practice matches (read-only, python3 -I)."""
import csv
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "battles", "exports"))
MATCHES = {
    "g7": "20261205-234255-game7-practice-fixed",
    "g12": "20261206-010602-game12-practice-fixed",
    "g13": "20261206-015024-game13-practice-base",
    "g17": "20261206-023059-game17-practice-base",
    "g20": "20261206-030035-game20-practice-base",
}


def rows(match, name):
    with open(os.path.join(ROOT, MATCHES[match], name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Contract:
    __slots__ = ("id", "team", "sup", "store", "qty", "offer", "start", "end", "dur", "status", "sub", "cancel")

    def __init__(self, r, teams):
        self.id = int(r["ID"]); self.team = teams[r["TEAM_ID"]]; self.sup = int(r["SUPPLIER_ID"])
        self.store = int(r["STORE_ID"]); self.qty = int(r["QUANTITY_PER_TICK"]); self.offer = int(r["OFFERED_PRICE"])
        self.start = int(r["START_TICK"]) if r["START_TICK"] else None
        self.end = int(r["END_TICK"]) if r["END_TICK"] else None
        self.dur = int(r["DURATION_TICKS"]); self.status = r["STATUS"]
        self.sub = int(r["SUBMITTED_TICK"]) if r["SUBMITTED_TICK"] else None
        self.cancel = int(r["CANCELLED_TICK"]) if r["CANCELLED_TICK"] else None

    # --- derived (the rules: end = submitted + duration; first queue step at sub+1; delivers start+1..end)
    @property
    def last_active(self):
        """Last tick whose delivery this contract made (inclusive), or None."""
        if self.start is None:
            return None
        last = self.end
        if self.cancel is not None:
            last = min(last, self.cancel)   # cancelled in the decision after tick `cancel`: delivered at `cancel`, not after
        return last

    @property
    def deliveries(self):
        if self.start is None:
            return 0
        return max(0, self.last_active - self.start)

    @property
    def wait(self):
        """Queue steps missed before activation (None if never activated)."""
        return None if self.start is None else self.start - (self.sub + 1)

    @property
    def paid(self):
        return self.offer * self.qty * self.dur

    def refund(self, rho=0.8):
        if self.cancel is None:
            return 0.0
        if self.start is None or self.start > self.cancel:
            return rho * self.paid if self.cancel < self.end else 0.0
        remaining = self.dur - (self.cancel - self.start)
        return rho * self.offer * self.qty * max(0, remaining)

    @property
    def net(self):
        return self.paid - self.refund()


class Match:
    def __init__(self, key):
        self.key = key
        self.teams = {r["ID"]: r["NAME"] for r in rows(key, "db/teams.csv")}
        self.sup = {int(r["ID"]): (r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"])) for r in rows(key, "db/suppliers.csv")}
        self.contracts = [Contract(r, self.teams) for r in rows(key, "db/contracts.csv")]
        self.results = {r["TEAM_NAME"]: int(float(r["FINAL_SCORE"])) for r in rows(key, "db/team_results.csv")}
        self.rank = {t: i + 1 for i, (t, _) in enumerate(sorted(self.results.items(), key=lambda kv: -kv[1]))}
        self.last_tick = max(c.end or 0 for c in self.contracts if c.sub is not None and c.cancel is not None) if self.contracts else 0
        self._tbt = None
        self._sbt = None

    def teams_by_tick(self):
        if self._tbt is None:
            out = {}
            for r in rows(self.key, "teams_by_tick.csv"):
                out.setdefault(r["team"], {})[int(r["tick"])] = {k: (float(v) if v not in ("", None) else None) for k, v in r.items() if k not in ("team", "tick")}
            self._tbt = out
        return self._tbt

    def stores_by_tick(self):
        if self._sbt is None:
            out = {}
            for r in rows(self.key, "stores_by_tick.csv"):
                d = {}
                for k, v in r.items():
                    if k in ("store", "owner"):
                        d[k] = v
                    elif k in ("tick", "store_id"):
                        continue
                    else:
                        d[k] = float(v) if v not in ("", None) else None
                out.setdefault(int(r["store_id"]), {})[int(r["tick"])] = d
            self._sbt = out
        return self._sbt

    def ladder(self):
        return sorted(self.sup.items(), key=lambda kv: (kv[1][1], kv[0]))
