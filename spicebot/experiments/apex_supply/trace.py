"""Tick-by-tick trace of the focus team's first ticks in one probe game (start-up with little cash).

    cd spicebot; PYTHONPATH=src:. python experiments/apex_supply/trace.py --spec '<spec>' --cell arena20:sunday40:seq \
        --seed supply-dev9 --game 0 --cash-after 5000 --ticks-shown 30
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd()))
import arena.supply_probe as probe
from arena.apex_bench import FIELDS
from arena.core import merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster
from spicebot.rules.engine import QUEUED

ROWS: list[str] = []
SHOWN = 30


class TracingWorld(probe.RecordingWorld):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.focus: str | None = None
        self.signed: dict[int, list[str]] = defaultdict(list)

    def submit_contract(self, team, supplier_id, store_id, qty, price, duration):  # type: ignore[no-untyped-def]
        c = super().submit_contract(team, supplier_id, store_id, qty, price, duration)
        if team == self.focus:
            lst = self.suppliers[supplier_id].price
            self.signed[self.tick].append(f"s{supplier_id}({lst}) {qty}x{price}x{duration}")
        return c

    def step(self):  # type: ignore[no-untyped-def]
        t = self.tick
        report = super().step()
        team = self.focus
        if team is not None and self.tick <= SHOWN:
            stores = [s for s in self.stores.values() if s.owner == team]
            parts = []
            for s in stores:
                st = report.stores.get(s.id)
                if st is None:
                    continue
                parts.append(f"st{s.id} p={s.price} r={s.rating:.2f} deliv={st.delivered} sold={st.sold}/{st.willing} stock={s.stock}")
            queued = sum(1 for c in self.contracts.values() if c.team == team and c.status == QUEUED)
            ROWS.append(f"t{self.tick:3d} cash {self.balance[team]:7,} score {self.score(team):8,} queued {queued} | "
                        + " | ".join(parts) + f" | signed@{t}: " + ", ".join(self.signed.get(t, [])))
        return report


def main() -> int:
    global SHOWN
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--cell", default="arena20:sunday40:seq")
    ap.add_argument("--seed", default="supply-dev9")
    ap.add_argument("--game", type=int, default=0)
    ap.add_argument("--cash-after", type=int, default=None)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--ticks-shown", type=int, default=30)
    args = ap.parse_args()
    SHOWN = args.ticks_shown
    field, game_map, auction = args.cell.split(":")
    params = merged_params({"map": game_map, "playingTicks": args.ticks,
                            "auctionStrategy": {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = json.loads(args.spec)
    focus_team = next(s["team"] for s in seats if s["entry"] == FOCUS)

    class Focused(TracingWorld):
        def __init__(self, *a: Any, **k: Any) -> None:
            super().__init__(*a, **k)
            self.focus = focus_team

    probe.RecordingWorld = Focused  # type: ignore[misc]
    original_play_world = probe.sim_game
    job = {"index": args.game, "seed": f"{args.seed}/{args.cell}/{args.ticks}/g{args.game}", "seats": seats,
           "params": params, "cash_after": args.cash_after}
    # play() sets sim_game.World = RecordingWorld (the name it sees at call time)
    rec = probe.play(job)
    del original_play_world
    print("\n".join(ROWS))
    sheet = next(s for s in rec["sheets"] if s["team"] == FOCUS)
    print(f"final {sheet['final_score']:,} rank {sheet['rank']} natural cash {rec['natural_cash']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
