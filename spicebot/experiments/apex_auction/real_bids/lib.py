"""Loader for the four auction exports (read-only). Standard library only."""
import csv
import collections
from datetime import datetime
from pathlib import Path

BASE = Path("/home/razvan/SpiceRush/spicebot/battles/exports")
EXPORTS = [
    ("g7", "20261205-234255-game7-practice-fixed"),
    ("g12", "20261206-010602-game12-practice-fixed"),
    ("g13", "20261206-015024-game13-practice-base"),
    ("g17", "20261206-023059-game17-practice-base"),
]
EPOCH = datetime(2026, 12, 5)
START_CASH = 100_000
MAX_STORES = 2


def ts(text):
    if "." not in text:
        text += ".0"
    return (datetime.strptime(text, "%Y-%m-%d %H:%M:%S.%f") - EPOCH).total_seconds()


class Match:
    def __init__(self, key, folder):
        self.key = key
        self.path = BASE / folder
        self.teams = {r["ID"]: r["NAME"] for r in self._rows("db/teams.csv")}
        self.names = list(self.teams.values())
        zs = collections.defaultdict(list)
        for r in self._rows("db/zone_stores.csv"):
            zs[int(r["ZONE_ID"])].append(int(r["STORE_ID"]))
        self.zones = {int(r["ID"]): (r["NAME"], int(r["POPULATION"]), tuple(sorted(zs[int(r["ID"])])))
                      for r in self._rows("db/zones.csv")}
        self.stores = {int(r["ID"]): (r["NAME"], int(r["SHELF_CAPACITY"])) for r in self._rows("db/stores.csv")}
        self.zones_of = {sid: [zid for zid, z in self.zones.items() if sid in z[2]] for sid in self.stores}
        bids = collections.defaultdict(list)
        for b in self._rows("db/auction_bids.csv"):
            bids[b["ROUND_ID"]].append((ts(b["TIMESTAMP"]), self.teams[b["TEAM_ID"]], int(b["AMOUNT"]), int(b["ID"])))
        self.rounds = []
        for n, r in enumerate(sorted(self._rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"])), 1):
            self.rounds.append({
                "n": n, "id": int(r["ID"]), "store": int(r["STORE_ID"]), "start": ts(r["START_TIME"]),
                "end": ts(r["END_TIME"]), "bids": sorted(bids.get(r["ID"], [])),
                "winner": self.teams.get(r["WINNER_TEAM_ID"]), "price": int(r["WINNING_BID"] or 0),
                "outcome": r["WIN_OUTCOME"],
            })
        # cash and free slots of every team when each round opens
        cash = dict.fromkeys(self.names, START_CASH)
        slots = dict.fromkeys(self.names, MAX_STORES)
        for r in self.rounds:
            r["cash"] = dict(cash)
            r["slots"] = dict(slots)
            if r["winner"]:
                cash[r["winner"]] -= r["price"]
                slots[r["winner"]] -= 1
        self.final_cash, self.final_slots = cash, slots
        self.owner = {r["store"]: r["winner"] for r in self.rounds}
        res = sorted(self._rows("db/team_results.csv"), key=lambda r: -float(r["FINAL_SCORE"]))
        self.rank = {r["TEAM_NAME"]: i for i, r in enumerate(res, 1)}
        self.score = {r["TEAM_NAME"]: float(r["FINAL_SCORE"]) for r in res}
        # quality classes: best quarter by quality = "top"
        order = sorted(self.stores, key=lambda s: -self.quality(s))
        self.qrank = {s: i for i, s in enumerate(order, 1)}
        ntop = len(order) // 4
        self.top_cut = self.quality(order[ntop - 1])
        self.cls = {s: ("top" if self.quality(s) >= self.top_cut - 1e-9 else "rest") for s in self.stores}

    def _rows(self, name):
        with (self.path / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def quality(self, sid):
        return sum(self.zones[z][1] / len(self.zones[z][2]) for z in self.zones_of[sid])

    def customers(self, sid, owner=None):
        owner = self.owner if owner is None else owner
        return sum(self.zones[z][1] / max(1, sum(1 for s in self.zones[z][2] if owner.get(s))) for z in self.zones_of[sid])


def load_all():
    return [Match(k, f) for k, f in EXPORTS]


def quantile(xs, q):
    """Linear-interpolation quantile (same as numpy default)."""
    xs = sorted(xs)
    if not xs:
        return float("nan")
    pos = (len(xs) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def short(name):
    return (name.replace("Andreea (Andrei era ocupat)", "Andreea").replace(" House", "H").replace("Byte M3 Pro", "Byte")
            .replace("Rival Leader", "RivalL").replace("Erikobot", "Eriko").replace("Wildcard", "Wild")
            .replace("Octabot", "Octa").replace("Echipa ", "Ech").replace("Q Jumper", "QJump").replace("Cardamom", "Cardam"))


def family(name):
    for pre, fam in (("Stefan", "Stefan"), ("Diana", "Diana"), ("Ioan", "Ioan"), ("Andre", "Andrei"), ("Echipa", "Echipa"),
                     ("Octabot", "Octabot"), ("Erikobot", "Erikobot"), ("Byte", "Byte(own)"), ("Wildcard", "Wildcard"),
                     ("Bot ", "BotN"), ("Sniper", "Sniper"), ("Q Jumper", "QJumper"), ("Rival", "RivalLeader"), ("Moto", "Moto1")):
        if name.startswith(pre):
            return fam
    if name.endswith("House"):
        return "House"
    return "Greek"


def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    rk = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            rk[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return rk


def pearson(a, b):
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return num / den if den else float("nan")


def spearman(a, b):
    return pearson(_ranks(a), _ranks(b))
