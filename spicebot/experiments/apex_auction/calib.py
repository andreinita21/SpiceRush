"""Offline calibration of the price model on recorded auctions (real exports and auction_lab output).

For every round (after a warm-up) the model predicts the distribution of the highest rival bid from
what was public before the round; we score the prediction against what happened.
"""
import json, math, sys, statistics as st
from pathlib import Path

LEVELS = [0.0005, 0.001, 0.0025, 0.005, 0.01, 0.02, 0.035] + [0.05 + 0.025 * i for i in range(39)]

class Model:
    def __init__(self, start, span=0.5, half_life=12.0, noise=0.05, prior=1.0, kappa=1.0, zeta=0.85, use_exposure=True, min_weight=0.0):
        self.start, self.span, self.half_life, self.noise, self.prior, self.kappa, self.zeta = start, span, half_life, noise, prior, kappa, zeta
        self.use_exposure = use_exposure
        self.sales = []      # (index, value, price, exposure tuple)
        self.passed = {}     # team -> [(value, price)]
        self.levels = [f * start for f in LEVELS]

    def exposure(self, value, eligible):
        """Rivals able to pay each level (those that let a similar store go for less count kappa)."""
        out = []
        ceil = {}
        for team in eligible:
            lows = [p * math.exp(self.noise) for v, p in self.passed.get(team, ()) if v >= self.zeta * value]
            ceil[team] = min(lows) if lows else None
        for level in self.levels:
            n = 0.0
            for team, cash in eligible.items():
                if cash >= level:
                    n += self.kappa if (ceil[team] is not None and level > ceil[team]) else 1.0
            out.append(n)
        return out

    def record(self, index, value, price, winner, eligible):
        self.sales.append((index, value, price, self.exposure(value, eligible)))
        for team, cash in eligible.items():
            if team != winner and cash > price:
                self.passed.setdefault(team, []).append((value, price))

    def weights(self, index, value):
        out = []
        for i, v, p, expo in self.sales:
            k = 1.0 - abs(math.log(v / value)) / self.span if v > 0 and value > 0 else 0.0
            if k <= 0: continue
            w = k * 0.5 ** ((index - i) / self.half_life)
            out.append((p * value / v, w, expo))
        return out

    def interp(self, arr, b):
        lv = self.levels
        if b <= lv[0]: return arr[0]
        if b >= lv[-1]: return arr[-1]
        lo, hi = 0, len(lv) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if lv[mid] <= b: lo = mid
            else: hi = mid
        t = (b - lv[lo]) / (lv[hi] - lv[lo])
        return arr[lo] + t * (arr[hi] - arr[lo])

    def win_chance(self, index, value, bid, eligible):
        """P(highest rival bid < bid)."""
        cap = max(eligible.values(), default=0)
        if bid > cap: return 1.0
        ws = self.weights(index, value)
        total = sum(w for _, w, _ in ws)
        below = 0.0
        for a, w, _ in ws:
            if a <= 0: below += w
            else:
                z = (math.log(bid / a) + self.noise) / (2 * self.noise) if bid > 0 else 0.0
                below += w * min(1.0, max(0.0, z))
        f = (below + self.prior * min(1.0, bid / max(1, cap))) / (total + self.prior)
        if self.use_exposure and total > 0:
            then = sum(w * self.interp(e, bid) for _, w, e in ws) / total
            now = self.interp(self.exposure(value, eligible), bid)
            if now <= 0: return 1.0
            if then > 0:
                f = f ** min(3.0, now / then)
        return f

    def evidence(self, index, value):
        return sum(w for _, w, _ in self.weights(index, value))

    def quantile(self, index, value, q, eligible):
        cap = max(eligible.values(), default=0)
        lo, hi = 0, cap + 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.win_chance(index, value, mid, eligible) >= q: hi = mid
            else: lo = mid
        return hi

def real_rounds(directory):
    sys.path.insert(0, "/home/razvan/SpiceRush-wt/apex-auction/spicebot")
    import arena.apex_auction_replay as R
    ex = R.load_export(Path(directory))
    start = int(ex.game["startingBalance"])
    cash = dict.fromkeys(ex.teams, start); owned = dict.fromkeys(ex.teams, 0)
    rounds = []
    for r in ex.rounds:
        value = sum(ex.zones[z][1] / len(ex.zones[z][2]) for z in ex.zones_of(r.store_id))
        eligible = {t: c for t, c in cash.items() if owned[t] < 2}
        rounds.append((value, r.price, r.winner, dict(eligible)))
        if r.winner:
            cash[r.winner] -= r.price; owned[r.winner] += 1
    return start, rounds

def lab_rounds(path, skip_focus=True):
    out = []
    for g in json.load(open(path)):
        pop = {int(k): v for k, v in g["pop"].items()}; zst = {int(k): v for k, v in g["zstores"].items()}
        teams = list(g["entry"]); cash = dict.fromkeys(teams, 100000); owned = dict.fromkeys(teams, 0)
        rounds = []
        for r in g["rounds"]:
            value = sum(pop[z] / len(zst[z]) for z in r["zones"])
            eligible = {t: c for t, c in cash.items() if owned[t] < 2}
            rounds.append((value, r["price"], r["winner"], dict(eligible)))
            if r["winner"]:
                cash[r["winner"]] -= r["price"]; owned[r["winner"]] += 1
        out.append((100000, rounds))
    return out

def score(auctions, warm=3.0, top_only=None, **kw):
    """Calibration: how often the realised price fell below the model's q-quantile; pinball loss."""
    qs = (0.1, 0.25, 0.5, 0.75, 0.9)
    hits = {q: 0 for q in qs}; n = 0; loss = 0.0; base_loss = 0.0
    for start, rounds in auctions:
        m = Model(start, **kw)
        prices_seen = []
        for i, (value, price, winner, eligible) in enumerate(rounds):
            best = max(v for v, *_ in rounds[i:])
            use = (top_only is None) or ((value >= 0.7 * max(v for v, *_ in rounds)) == top_only)
            if eligible and m.evidence(i, value) >= warm and use:
                n += 1
                for q in qs:
                    b = m.quantile(i, value, q, eligible)
                    if price < b: hits[q] += 1
                    loss += (q * (price - b) if price >= b else (1 - q) * (b - price))
                    similar = sorted(p * value / v for v, p in prices_seen if abs(math.log(v / value)) < 0.5) or [0]
                    bq = similar[min(len(similar) - 1, int(q * len(similar)))]
                    base_loss += (q * (price - bq) if price >= bq else (1 - q) * (bq - price))
            m.record(i, value, price, winner, eligible)
            prices_seen.append((value, price))
    return n, {q: hits[q] / max(1, n) for q in qs}, loss / max(1, n * len(qs)), base_loss / max(1, n * len(qs))

if __name__ == "__main__":
    B = "/home/razvan/SpiceRush-wt/apex-auction/spicebot/battles/"
    real = [real_rounds(B + "20261205-234047-enhanced_v2-Byte_M3_Pro/server_export"), real_rounds(B + "20261206-010025-enhanced_v2-Byte_M3_Pro/server_export")]
    sim = lab_rounds("/tmp/claude-1000/s/884759033213/scratchpad/lab/a20_s40_v3.json")
    variants = {
        "plain ECDF (no exposure)": dict(use_exposure=False),
        "exposure": dict(),
        "exposure, kappa .5": dict(kappa=0.5),
        "exposure, kappa .25": dict(kappa=0.25),
        "exposure, half-life 6": dict(half_life=6.0),
        "exposure, half-life 6, kappa .5": dict(half_life=6.0, kappa=0.5),
        "exposure, half-life 25": dict(half_life=25.0),
        "exposure, noise .10": dict(noise=0.10),
        "exposure, span .3": dict(span=0.3),
        "exposure, span .8": dict(span=0.8),
        "exposure, prior 2": dict(prior=2.0),
    }
    for label, data in (("REAL (2 auctions)", real), ("SIM arena20:sunday40 (8 auctions)", sim)):
        for top in (True, False):
            print(f"== {label}, {'top stores (two zones)' if top else 'ordinary stores'}: share of rounds whose price fell below the q-quantile (ideal = q); pinball loss model / naive")
            for name, kw in variants.items():
                n, cal, loss, base = score(data, top_only=top, **kw)
                print(f"  {name:34} n {n:3d}  " + "  ".join(f"q{int(q*100):02d}:{cal[q]:.2f}" for q in cal) + f"   loss {loss:7.0f} / {base:7.0f}")
