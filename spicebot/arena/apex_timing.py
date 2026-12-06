"""How long a strategy thinks: the time of every decision of one seat, in the simulator.

    .venv/bin/python -m arena.apex_timing --spec '{"kind":"spicebot","strategy":"apex_predator"}' --games 4

On a real server every action of a tick has to leave within ``playing.decision_fraction`` of the
tick interval (0.6 of 500 ms on the local practice game), and an auction decision is taken a few
tens of milliseconds before the deadline. A strategy that plans ahead must fit in that time on a
slower machine than this one, in the worst tick and not only on average. This plays whole games in
one process with the focus seat's ``actions`` and ``auction_bid`` timed, and prints the
distribution; ``--budget-ms`` makes the run fail when the slowest decision exceeds it.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from typing import Any

import arena.fastsim as fastsim
from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
from arena.core import merged_params
from arena.duel import FOCUS

_SINK: dict[str, list[float]] = {"tick": [], "auction": []}
_build = fastsim.build_agent


class _Timed:
    """The focus seat's agent with its two entry points timed; everything else passes through."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def actions(self, obs: Any) -> Any:
        started = time.perf_counter()
        out = list(self._inner.actions(obs))
        _SINK["tick"].append(time.perf_counter() - started)
        return out

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> Any:
        started = time.perf_counter()
        out = self._inner.auction_bid(obs, rnd, final=final)
        _SINK["auction"].append(time.perf_counter() - started)
        return out


def _timed_build(spec: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
    agent = _build({k: v for k, v in spec.items() if k != "timed"}, *args, **kwargs)
    return _Timed(agent) if spec.get("timed") else agent


def _q(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))] if s else 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description="Timpul de decizie al unei strategii, în simulator")
    ap.add_argument("--spec", default='{"kind": "spicebot", "strategy": "apex_predator"}')
    ap.add_argument("--cells", default="arena20:sunday40:seq,arena20:generated:par")
    ap.add_argument("--games", type=int, default=3, help="jocuri pe celulă")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="timing")
    ap.add_argument("--budget-ms", type=float, default=None, help="eșuează dacă cea mai lentă decizie depășește")
    args = ap.parse_args()
    spec = {**json.loads(args.spec), "timed": True}
    fastsim.build_agent = _timed_build
    worst = 0.0
    print(f"{'celulă':34s} {'fel':8s} {'decizii':>8s} {'medie':>8s} {'p50':>8s} {'p95':>8s} {'p99':>8s} {'max':>8s}  (ms)")
    for cell in args.cells.split(","):
        field, game_map, auction, scenario = _split(cell)
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **SCENARIOS.get(scenario or "", {})})
        seats = fastsim.expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
        for seat in seats:
            if seat["entry"] == FOCUS:
                seat["spec"] = spec
        for key in _SINK:
            _SINK[key].clear()
        for i in range(args.games):
            seed = f"{args.seed}/{cell}/g{i}"
            rec = fastsim.play_one({"index": i, "series": i, "seed": seed, "map_seed": seed, "seats": seats,
                                    "params": params})
            if rec.get("error"):
                print(f"{cell}: joc eșuat: {rec['error'].splitlines()[0]}")
                return 2
        for kind, values in _SINK.items():
            if not values:
                continue
            ms = [1000 * v for v in values]
            worst = max(worst, max(ms))
            print(f"{cell:34s} {kind:8s} {len(ms):8d} {statistics.fmean(ms):8.2f} {_q(ms, 0.5):8.2f} "
                  f"{_q(ms, 0.95):8.2f} {_q(ms, 0.99):8.2f} {max(ms):8.2f}", flush=True)
    if args.budget_ms is not None and worst > args.budget_ms:
        print(f"cea mai lentă decizie: {worst:.1f} ms, peste bugetul de {args.budget_ms:.0f} ms")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
