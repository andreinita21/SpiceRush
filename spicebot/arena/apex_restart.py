"""What a restart changes in a strategy's decisions: the same observation, two agent objects.

    .venv/bin/python -m arena.apex_restart --spec '{"kind":"spicebot","strategy":"apex_predator"}' --at 100 --games 6

A live bot that is restarted in the middle of a game builds its strategy again; the new object sees
the same world (stores, contracts, prices, cash) but remembers nothing (E10, live run R2 of the
post-mortem: the restarted bot cancelled young contracts at once). Here the focus seat plays whole
games in the simulator; at its first decision at or after tick ``--at`` it is asked twice, by the
object that played until then and by a fresh one built from the same spec, on the very same
observation. Every cancellation either returns is traced to the line of the strategy that made it,
with the contract's state, its age (signed at ``end_tick - duration``) and what cancelling it costs.
The fresh object plays the rest of the game, as after a real restart.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from typing import Any

import arena.fastsim as fastsim
from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
from arena.core import merged_params
from arena.duel import FOCUS
from spicebot.core.model import CancelContract, SetPrice, SubmitContract
from spicebot.strategy import baseline

#: Share of the unused prepaid ticks a cancellation refunds (server default, GAME_RULES.md).
REFUND_SHARE = 0.8

_RECORDS: list[dict[str, Any]] = []
_build = fastsim.build_agent


def _traced_decision(agent: Any, obs: Any) -> tuple[list[Any], dict[int, str]]:
    """The agent's actions, and for each cancellation the strategy line that made it."""
    origin: dict[int, str] = {}
    real = baseline.CancelContract

    def traced(contract_id: int) -> CancelContract:
        frame = sys._getframe(1)
        origin[contract_id] = f"{frame.f_code.co_name}:{frame.f_lineno}"
        return real(contract_id)

    baseline.CancelContract = traced  # type: ignore[misc,assignment]
    try:
        return list(agent.actions(obs)), origin
    finally:
        baseline.CancelContract = real  # type: ignore[misc]


def _contract_row(obs: Any, cid: int) -> dict[str, Any]:
    c = next((k for k in obs.contracts if k.id == cid), None)
    if c is None:
        return {"id": cid}
    signed = c.end_tick - c.duration
    # The refund counts the ticks left from activation (GAME_RULES.md, cancellation): all of them for a
    # queued contract, duration - (tick - start_tick) for an active one. The penalty is what is lost.
    unused = c.duration if c.start_tick is None else max(0, c.duration - (obs.tick - c.start_tick))
    cost = round((1 - REFUND_SHARE) * unused * c.qty * c.price)
    return {"id": cid, "store": c.store_id, "supplier": c.supplier_id, "state": "active" if c.active else "queued",
            "age": obs.tick - signed, "qty": c.qty,
            "price": c.price, "duration": c.duration, "left": c.end_tick - obs.tick, "cost": cost}


#: Ticks before and after the restart over which every cancellation is traced to its rule.
WINDOW = 10
_AROUND: list[dict[str, Any]] = []


class _Restarted:
    def __init__(self, inner: Any, spec: dict[str, Any], args: tuple[Any, ...], at: int, label: str,
                 hold_first: bool = False) -> None:
        self._inner, self._spec, self._args, self._at, self._label = inner, spec, args, at, label
        self._done = False
        self._hold_first = hold_first

    def _around(self, obs: Any) -> Any:
        """A decision near the restart, its cancellations traced (rule, cost)."""
        acts, origin = _traced_decision(self._inner, obs)
        for a in acts:
            if isinstance(a, CancelContract):
                _AROUND.append({"game": self._label, "dt": obs.tick - self._at, **_contract_row(obs, a.contract_id),
                                "rule": origin.get(a.contract_id, "?")})
        return acts

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> Any:
        return self._inner.auction_bid(obs, rnd, final=final)

    def actions(self, obs: Any) -> Any:
        if self._done or obs.tick < self._at:
            if abs(obs.tick - self._at) <= WINDOW:
                return self._around(obs)
            return self._inner.actions(obs)
        self._done = True
        fresh = _build(self._spec, *self._args)
        kept_actions, kept_origin = _traced_decision(self._inner, obs)
        fresh_actions, fresh_origin = _traced_decision(fresh, obs)

        def summary(actions: list[Any], origin: dict[int, str]) -> dict[str, Any]:
            return {
                "prices": {a.store_id: a.price for a in actions if isinstance(a, SetPrice)},
                "orders": [(a.supplier_id, a.store_id, a.qty, a.price, a.duration) for a in actions
                           if isinstance(a, SubmitContract)],
                "cancels": [{**_contract_row(obs, a.contract_id), "rule": origin.get(a.contract_id, "?")}
                            for a in actions if isinstance(a, CancelContract)],
            }

        _RECORDS.append({"game": self._label, "tick": obs.tick, "contracts": len(obs.contracts),
                         "own_prices": {s: o.price for s, o in obs.own.items()},
                         "stock": {s: o.stock for s, o in obs.own.items()},
                         "kept": summary(kept_actions, kept_origin), "fresh": summary(fresh_actions, fresh_origin)})
        self._inner = fresh
        for a in fresh_actions:
            if isinstance(a, CancelContract):
                _AROUND.append({"game": self._label, "dt": 0, **_contract_row(obs, a.contract_id),
                                "rule": fresh_origin.get(a.contract_id, "?"), "held": self._hold_first})
        if self._hold_first:  # the runtime's option: no cancellation before one tick of sales has been seen
            return [a for a in fresh_actions if not isinstance(a, CancelContract)]
        return fresh_actions


def main() -> int:
    ap = argparse.ArgumentParser(description="What a restart in mid-game changes in a strategy's decisions")
    ap.add_argument("--spec", default='{"kind": "spicebot", "strategy": "apex_predator"}')
    ap.add_argument("--cells", default="arena20:sunday40:seq,arena20:generated:par")
    ap.add_argument("--games", type=int, default=6, help="games per cell")
    ap.add_argument("--at", type=int, default=100, help="tick of the restart (past the end: no restart, the control)")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="restart")
    ap.add_argument("--hold-first", action="store_true", help="drop the fresh object's cancellations at its first decision")
    ap.add_argument("--out", default=None, help="write every record (JSON)")
    args = ap.parse_args()
    spec = json.loads(args.spec)

    def build(s: dict[str, Any], *rest: Any) -> Any:
        if not s.get("restarted"):
            return _build(s, *rest)
        clean = {k: v for k, v in s.items() if k not in ("restarted", "label_")}
        return _Restarted(_build(clean, *rest), clean, rest, args.at, s["label_"], args.hold_first)

    fastsim.build_agent = build
    for cell in args.cells.split(","):
        field, game_map, auction, scenario = _split(cell)
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **SCENARIOS.get(scenario or "", {})})
        for i in range(args.games):
            seed = f"{args.seed}/{cell}/g{i}"
            seats = fastsim.expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
            for seat in seats:
                if seat["entry"] == FOCUS:
                    seat["spec"] = {**spec, "restarted": True, "label_": f"{cell}/g{i}"}
            rec = fastsim.play_one({"index": i, "series": i, "seed": seed, "map_seed": seed, "seats": seats,
                                    "params": params})
            if rec.get("error"):
                print(f"{cell} g{i}: game failed: {rec['error'].splitlines()[0]}")
            focus = next((r for r in rec.get("rows", []) if r["entry"] == FOCUS), None)
            if focus is not None:
                print(f"{cell} g{i}: focus rank {focus['rank']} score {focus['score']} stores {focus['stores']} "
                      f"wasted {focus['wasted']}", flush=True)
    random.seed(0)
    by_rule: dict[str, Counter[str]] = {"kept": Counter(), "fresh": Counter()}
    cost = {"kept": 0, "fresh": 0}
    for r in _RECORDS:
        print(f"{r['game']} tick {r['tick']}: {r['contracts']} contracts, prices before {r['own_prices']}, stock {r['stock']}")
        for arm in ("kept", "fresh"):
            d = r[arm]
            print(f"   {arm:5s} prices {d['prices']} orders {len(d['orders'])} cancels {len(d['cancels'])}")
            for c in d["cancels"]:
                print(f"         cancel {c}")
                by_rule[arm][c.get("rule", "?")] += 1
                cost[arm] += c.get("cost", 0)
    before = [c for c in _AROUND if c["dt"] < 0]
    first = [c for c in _AROUND if c["dt"] == 0]
    after = [c for c in _AROUND if c["dt"] > 0]
    for name, rows in (("ticks -10..-1 (old object)", before), ("restart tick (fresh)", first),
                       ("ticks +1..+10 (fresh)", after)):
        rules = Counter(c["rule"] for c in rows)
        print(f"{name}: {len(rows)} cancellations, by rule {dict(rules)}, cost {sum(c.get('cost', 0) for c in rows)}"
              + (" (held back, not sent)" if rows is first and args.hold_first else ""))
    n = len(_RECORDS)
    print(f"\n{n} restarts. cancellations by rule: kept {dict(by_rule['kept'])}; fresh {dict(by_rule['fresh'])}")
    print(f"cost of those cancellations (credits, all games): kept {cost['kept']}, fresh {cost['fresh']}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"restarts": _RECORDS, "around": _AROUND}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
