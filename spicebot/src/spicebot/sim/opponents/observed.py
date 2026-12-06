"""Observed: opponents that play the way real rival bots played on the teams' practice server.

On 5-6 December 2026 the team's bots played practice matches on the unofficial server the teams
run among themselves, and the full exports of two matches (docs/EXPERIMENTS.md, E42 and E43) show
what the bots that finished above ours do. These three opponents reproduce those behaviours, so
that a change to SpiceBot can be measured against them in the simulator:

  * ``house_leader``: the "House" bots that filled the top of both matches (Nutmeg, Clove, Anise,
    Cumin House). They sell at about 0.8 of the profit price from the first ticks to the last
    (31-35 where the profit price is about 41), buy at list price from the cheapest suppliers and
    hold them with rolled contracts that grow from 5 ticks to the maximum within 60 ticks.
  * ``human_leader``: the teams' own bots that finished next to them (Stefan 1, Diana 1-3, Ioan 1).
    A lower price still while their rating is below the maximum (27-30, then 31-34), the profit
    price once it gets there (38-40); list + 1 at the cheapest suppliers.
  * ``high_pricer``: the teams at the bottom of both matches (Sniper, Q Jumper, Echipa 13 and 14).
    The one-tick profit price whatever the zone charges, so that next to the others their rating
    falls towards the minimum and their customers move to the zone's other stores; cheap stores.

  * ``rating_investor``: the bots that came back from the bottom of practice game 20 to win it
    (Diana 1 and 3, Erikobot-1; E47). 0.64 of the profit price (26 where it is 41) until the
    middle of the game, while the zone's other stores sell at 29-31, so their rating climbs
    0.006-0.007 a tick; then up in a straight line to the profit price in the last ticks.

They are arena opponents (group ``observed``), never part of the development set. Like every
opponent they decide from the :class:`Observation` alone. The numbers are read off the exports:
they describe a few matches on two maps, not a law.
"""

from __future__ import annotations

from spicebot.core.model import Observation
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.challengers import _Challenger

#: (first tick of the stage, longest contract signed from then on): 5, 10, 25, then the maximum,
#: the medians of the leaders' contracts in ticks 0-10, 11-30, 31-60 and later (E42, E43).
_CONTRACT_STAGES = ((0, 5), (11, 10), (31, 25), (61, 10_000))


class _Observed(_Challenger):
    assumed_ticks = 500
    snipe = True
    value_share = 1.0             # cash, not value, limits them: they pay 75-92% for two stores
    cash_share_first = 0.6
    cash_share_next = 0.9
    reserve_share = 0.05
    min_quality = 0.7
    roll = True
    buffer = 1.03

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        duration = super()._duration(obs, qty, budget)
        if duration is None:
            return None
        cap = max(length for start, length in _CONTRACT_STAGES if obs.tick >= start)
        return max(2, min(duration, cap))

    def _at_top(self, obs: Observation, store_id: int) -> bool:
        store = obs.stores.get(store_id)
        return store is not None and store.rating >= obs.params.max_rating - 0.05


class HouseLeader(_Observed):
    name = "house_leader"
    description = "As the House bots at the top of the practice matches: 0.8 of the profit price all game, list price at the cheapest suppliers, rolled contracts 5 -> max in 60 ticks"

    premium = 0
    price_factor = 0.8

    def _pricing_factor(self, obs: Observation, store_id: int) -> float:
        if not self._rivals_in_zones(obs, store_id):
            return 1.0
        return 0.84 if self._at_top(obs, store_id) else 0.78


class HumanLeader(_Observed):
    name = "human_leader"
    description = "As the teams' bots next to them (Stefan 1, Diana): 0.7-0.8 of the profit price until rating 5, the profit price after; list + 1 at the cheapest suppliers"

    premium = 1
    contested_util = 0.0          # always pays the +1

    def _pricing_factor(self, obs: Observation, store_id: int) -> float:
        if not self._rivals_in_zones(obs, store_id):
            return 1.0
        if self._at_top(obs, store_id):
            return 0.96
        return 0.70 if obs.tick < 100 else 0.79


class RatingInvestor(_Observed):
    name = "rating_investor"
    description = "As the bots that came back to win practice game 20 (Diana 1 and 3, Erikobot-1): 0.64 of the profit price until mid-game so the rating climbs, then up in a straight line to the profit price at the end; list price at the cheapest suppliers"

    premium = 0
    invest_factor = 0.64          # 26 where the profit price is 41
    invest_share = 0.45           # of the game at that price (they held it to ticks 200-250 of 500)
    final_factor = 0.96           # 39-40 in the last ticks

    def _pricing_factor(self, obs: Observation, store_id: int) -> float:
        if not self._rivals_in_zones(obs, store_id):
            return 1.0
        done = obs.tick / max(1, self._game_length(obs))
        if done <= self.invest_share:
            return self.invest_factor
        ramp = min(1.0, (done - self.invest_share) / (1.0 - self.invest_share))
        return self.invest_factor + (self.final_factor - self.invest_factor) * ramp


class HighPricer(_Challenger):
    name = "high_pricer"
    description = "As the teams at the bottom of the practice matches: cheap stores, the one-tick profit price whatever the zone charges, so its rating sinks next to cheaper rivals"

    assumed_ticks = 500
    cash_share_first = 0.12
    cash_share_next = 0.08
    value_share = 1.0
    min_quality = 0.3
    roll = False
    premium = 0
    price_factor = 1.0


OPPONENTS: tuple[type[BaseOpponent], ...] = (HouseLeader, HumanLeader, RatingInvestor, HighPricer)
