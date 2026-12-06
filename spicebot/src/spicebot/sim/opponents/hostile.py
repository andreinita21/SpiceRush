"""Hostile opponents: rivals written to play against SpiceBot on purpose (the red team of apex_predator).

Every other arena opponent plays its own game. These play ours. Each takes one decision rule of
``enhanced_v3`` (read in its source, as an adversary who had watched many of its matches could have
worked out) and plays the legal moves of the game that turn that rule against the team in the
measured seat: bids, contracts, cancellations and prices, nothing else. They are stress tests for
the simulator: what they find is handed to the owners of the strategy's modules as defences to
build (docs/apex/redteam.md).

Rules they keep, like every opponent:

* decisions use the :class:`~spicebot.core.model.Observation` only: no access to another team's
  agent object, to the simulator or to anything a real team could not see;
* the team to play against is known by name (:data:`TARGET_NAMES`: the arena calls the measured
  seat ``Focus``), which a real rival knows after one match; where a model of its bids is needed,
  it is a private copy of the strategy fed with public data (:class:`_Shadow`), the upper bound of
  what a rival who has modelled the bot can know;
* members of a coalition recognise each other by the team-name prefix ``hostile`` and follow a
  plan fixed in advance from public data; they exchange nothing during a game.

Two kinds, kept apart in the report: *exploiters* play to win and use a weakness on the way;
*griefers* and *coalitions* give up their own result to lower the target's.
"""

from __future__ import annotations

import copy
import dataclasses
import math
import os
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from spicebot.api.contract import PHASE_AUCTION
from spicebot.config import load_settings
from spicebot.core.model import (
    Action,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SubmitContract,
    SupplierInfo,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.challengers import _Challenger
from spicebot.strategy.registry import make_agent_from

#: Names of the seat to play against, in order of preference (arena/duel.py: ``FOCUS``).
TARGET_NAMES = ("Focus",)
#: Team-name prefix by which coalition members recognise each other.
ALLY_PREFIX = "hostile"
#: Environment variable naming the SpiceBot strategy the shadow model copies (default below). Not under
#: the ``SPICEBOT_`` prefix: the settings loader rejects any unknown variable that has it.
SHADOW_ENV = "REDTEAM_SHADOW"
SHADOW_DEFAULT = "enhanced_v3"
#: Environment variable naming the strategy the mirror opponents play themselves (same default).
MIRROR_ENV = "REDTEAM_MIRROR"
#: Cash a store needs for its first contracts, as a share of the starting budget (SpiceBot's own figure).
SEED_SHARE = 0.03

_CONFIG_DIR = Path(__file__).resolve().parents[4] / "config"
_STRATEGY_TABLE: dict[str, Any] | None = None


def _strategy_table() -> dict[str, Any]:
    """SpiceBot's ``[strategy]`` table as shipped (config/defaults.toml), read once per process."""
    global _STRATEGY_TABLE
    if _STRATEGY_TABLE is None:
        settings = load_settings("simulation", config_dir=_CONFIG_DIR, require_server=False)
        _STRATEGY_TABLE = dict(settings.strategy)
    return _STRATEGY_TABLE


def spicebot_copy(strategy: str | None = None) -> Any:
    """A private SpiceBot agent with the shipped settings; ``strategy`` defaults to the one named
    by :data:`SHADOW_ENV`, else ``enhanced_v3``."""
    name = strategy or os.environ.get(SHADOW_ENV) or SHADOW_DEFAULT
    return make_agent_from({**_strategy_table(), "name": name})


def find_target(obs: Observation) -> str | None:
    """The team to play against, if it is in this game."""
    teams = {s.team for s in obs.standings}
    for name in TARGET_NAMES:
        if name in teams and name != obs.me:
            return name
    return None


def allies(obs: Observation, prefix: str = ALLY_PREFIX) -> list[str]:
    """Teams whose name starts with ``prefix`` (ourselves included), in a fixed order."""
    return sorted(s.team for s in obs.standings if s.team.startswith(prefix))


def cash_of(obs: Observation, team: str) -> int | None:
    return next((s.balance for s in obs.standings if s.team == team), None)


def stores_of(obs: Observation, team: str) -> list[int]:
    return sorted(sid for sid, s in obs.stores.items() if s.owner == team)


def zones_of(obs: Observation, store_id: int | None) -> frozenset[int]:
    store = obs.stores.get(store_id) if store_id is not None else None
    return frozenset(store.zone_ids or ()) if store is not None else frozenset()


def round_zones(obs: Observation, rnd: RoundInfo) -> frozenset[int]:
    """Zones the store on offer serves (by its published membership, else by the names of the round)."""
    known = zones_of(obs, rnd.store_id)
    if known:
        return known
    by_name = {z.name: z.id for z in obs.zones.values()}
    return frozenset(by_name[n] for n in rnd.zone_names if n in by_name)


def free_slots(obs: Observation, team: str) -> int:
    limit = obs.auction.max_stores_per_team if obs.auction is not None else 0
    return max(0, limit - len(stores_of(obs, team)))


class _Shadow:
    """What the target is about to bid, from public data.

    A private copy of the target's strategy is shown the auction as the target sees it: the same
    public state, with the target's name and its published cash in place of ours. The strategy's
    auction decisions depend on nothing else, so the copy answers what the target answers. A real
    rival has no such copy; it has a model fitted on the target's past bids (every round the target
    wins publishes one of them), which is at best this good. Calls change the copy's memory exactly
    as the target's own calls change the target's; questions about states that have not happened
    (:meth:`probe`, :meth:`ceiling`) are put to a throw-away copy of the copy.
    """

    def __init__(self) -> None:
        self.agent = spicebot_copy()
        self.errors = 0

    @staticmethod
    def view(obs: Observation, target: str, rounds: Sequence[RoundInfo] | None = None) -> Observation | None:
        cash = cash_of(obs, target)
        if cash is None:
            return None
        changes: dict[str, Any] = {"me": target, "balance": cash, "own": {}, "contracts": ()}
        if rounds is not None:
            changes["open_rounds"] = tuple(rounds)
        return dataclasses.replace(obs, **changes)

    def _ask(self, agent: Any, view: Observation, *, final: bool) -> dict[int, int]:
        out: dict[int, int] = {}
        for rnd in view.open_rounds:
            try:
                amount = agent.auction_bid(view, rnd, final=final)
            except Exception:
                self.errors += 1
                continue
            if amount is not None:
                out[rnd.round_id] = amount
        return out

    def plan(self, obs: Observation, target: str, *, final: bool) -> dict[int, int]:
        """Round id -> amount the target bids now, over every open round."""
        view = self.view(obs, target)
        return {} if view is None else self._ask(self.agent, view, final=final)

    def probe(self, obs: Observation, target: str, shown: Mapping[int, tuple[int, str | None]] | None = None,
              *, final: bool = True) -> dict[int, int]:
        """What the target would bid if the rounds in ``shown`` (round id -> (high bid, leader)) looked
        like that; asked of a throw-away copy, so the shadow's memory stays the target's."""
        rounds = [dataclasses.replace(r, high_bid=shown[r.round_id][0], leader=shown[r.round_id][1])
                  if shown and r.round_id in shown else r for r in obs.open_rounds]
        view = self.view(obs, target, rounds)
        return {} if view is None else self._ask(copy.deepcopy(self.agent), view, final=final)

    def ceiling(self, obs: Observation, target: str, rnd: RoundInfo, leader: str, cap: int) -> tuple[int, int] | None:
        """(h, answer): the highest bid ``h`` (at most ``cap``) that ``leader`` can show on ``rnd`` and
        still be topped by the target at the final call, and what the target then bids. ``None`` if
        the target does not top even the lowest bid."""
        def answer(h: int) -> int | None:
            got = self.probe(obs, target, {rnd.round_id: (h, leader)}).get(rnd.round_id)
            return got if got is not None and got > h else None

        lo = rnd.high_bid + 1
        if cap < lo:
            return None
        best = answer(lo)
        if best is None:
            return None
        top = answer(cap)
        if top is not None:
            return cap, top
        hi = cap  # answer(lo) holds, answer(hi) does not
        while hi - lo > max(1, cap // 1000):
            mid = (lo + hi) // 2
            got = answer(mid)
            if got is None:
                hi = mid
            else:
                lo, best = mid, got
        return lo, best


class _GameAware:
    """Starts clean when the same object is given another game: the auction is back (after play, or
    with fewer rounds closed), or the tick has gone back."""

    _seen_rounds = -1
    _seen_tick = -1
    counters: dict[str, int]

    def _reset(self) -> None:
        """Forget everything about the game that has just ended."""
        self.counters = {}

    def _count(self, key: str, n: int = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + n

    def _fresh_game(self, obs: Observation) -> None:
        if obs.phase == PHASE_AUCTION:
            if obs.rounds_closed < self._seen_rounds or self._seen_tick >= 0:
                self._reset()
                self._seen_tick = -1
            self._seen_rounds = obs.rounds_closed
        else:
            if obs.tick < self._seen_tick:
                self._reset()
            self._seen_tick = obs.tick


class _Watcher(_GameAware):
    """Asks the shadow, once per published state of the auction, what the target is about to bid."""

    _shadow: _Shadow | None = None
    _plan_key: Any = None
    _plan: dict[int, int]

    def _reset(self) -> None:
        super()._reset()
        self._shadow, self._plan_key, self._plan = None, None, {}

    def _the_shadow(self) -> _Shadow:
        if self._shadow is None:
            self._shadow = _Shadow()
        return self._shadow

    def _target_plan(self, obs: Observation, target: str | None, *, final: bool) -> dict[int, int]:
        """Round id -> the target's bid at this call. Asked on every call of ours, whether we use the
        answer or not: the shadow then hears what the target hears."""
        if target is None:
            return {}
        key = (obs.rounds_closed, final, tuple((r.round_id, r.high_bid, r.leader) for r in obs.open_rounds))
        if key != self._plan_key:
            self._plan_key, self._plan = key, self._the_shadow().plan(obs, target, final=final)
        return self._plan


class _Hostile(_GameAware, _Challenger):
    """Hostile opponents that run their own shop: SpiceBot's auction (a private copy of the strategy
    bids for us, so that such an opponent differs at the auction from the bot it copies in what
    its docstring says and in nothing else) and the arena challengers' shop."""

    #: "exploiter", "griefer", "coalition" or "control": how the report files it.
    kind = "exploiter"
    #: Our own queued contracts wait: cancelling one costs the penalty on all of its ticks.
    patience = 10_000

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._reset()

    def _reset(self) -> None:
        super()._reset()
        self._bidder = spicebot_copy(SHADOW_DEFAULT)
        self._queued_since = {}
        self._submitted = 0

    # ------------------------------------------------------------------ auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self._fresh_game(obs)
        return self._move(obs, rnd, self._own_bid(obs, rnd, final=final), final=final)

    def _own_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        """The bid SpiceBot's strategy would place in our seat."""
        amount = self._bidder.auction_bid(obs, rnd, final=final)
        return None if amount is None else self.legal_bid(obs, rnd, amount)

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        """The bid to place, given the one our own interest asks for. Subclasses add theirs."""
        return own

    def _seed(self, obs: Observation) -> int:
        """Cash a store needs for its first contracts."""
        return math.floor(SEED_SHARE * obs.auction.starting_balance) if obs.auction is not None else 0

    def _scarce(self, obs: Observation) -> bool:
        """Fewer stores still to be sold than rivals have room for: somebody will be left without."""
        return self.rounds_to_come(obs) + len(obs.open_rounds) <= self.rival_open_slots(obs)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        self._fresh_game(obs)
        return super().auction_phase_actions(obs)

    # ------------------------------------------------------------------ playing

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._fresh_game(obs)
        return super().playing_actions(obs)


class _Mirror(_GameAware, BaseOpponent):
    """SpiceBot itself: a private copy of the strategy decides everything, at the auction and in the
    shop. A subclass adds one move at the auction, so what that move is worth is the difference
    between this opponent and the plain copy of SpiceBot whose seat it takes."""

    kind = "exploiter"

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._reset()

    def _reset(self) -> None:
        super()._reset()
        self._inner = spicebot_copy(os.environ.get(MIRROR_ENV) or SHADOW_DEFAULT)

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self._fresh_game(obs)
        return self._move(obs, rnd, self._inner.auction_bid(obs, rnd, final=final), final=final)

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        return own

    def actions(self, obs: Observation) -> Sequence[Action]:
        self._fresh_game(obs)
        return self._inner.actions(obs)


class HostilePlain(_Hostile):
    """The control: the common ground of the shop-running hostile opponents with no hostile move."""

    name = "hostile_plain"
    description = "Control of the red team: SpiceBot's auction and the challengers' shop, nothing aimed at anybody"
    kind = "control"


class HostileMirror(_Mirror):
    """The control of the opponents built on SpiceBot itself: the same copy of the strategy with no
    move added. Several of them in the seats that several such opponents take measure what those
    seats change by themselves (more copies of our bot in the field), apart from the move."""

    name = "hostile_mirror"
    description = "Control of the red team: a plain copy of SpiceBot (auction and shop), nothing aimed at anybody"
    kind = "control"


# ====================================================================== auction: one credit more


class HostileSniper(_Watcher, _Mirror):
    """SpiceBot with one move added: it knows what the target is about to bid.

    `enhanced_v3` places one bid per store, at the final call, and the amount is a function of
    public data (cash, the map, what has been sold). Whoever has that function bids one credit more
    in the same instant and takes the store; the target cannot answer, because nobody can answer a
    bid of the final call. This opponent does it only for stores it wants itself (its own copy of
    the strategy bids on them) and only while the price stays within ``over`` of its own bid, so it
    plays to win: between two SpiceBots that want the same store, it is always the one that gets it.
    """

    name = "hostile_sniper"
    description = ("SpiceBot plus one move: where both it and the target are about to bid for a store, "
                   "it bids the target's (predicted) final bid plus one credit")
    #: It pays at most this much over its own bid to stay ahead of the target.
    over = 0.25

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        theirs = self._target_plan(obs, target, final=final).get(rnd.round_id)
        if own is None or theirs is None or theirs < own:
            return own
        top = theirs + 1
        if top > obs.balance or top > math.floor(own * (1.0 + self.over)):
            return own
        self._count("topped")
        return top


class HostileRaider(_Watcher, _Mirror):
    """SpiceBot with the auction of the teams that won the practice matches, aimed at the target.

    In the exported practice matches (battles/exports, E44) the winners put 80-90% of their budget
    on one of the best stores and took a second one for a few thousand at the end. `enhanced_v3`
    splits its budget between two stores, so its ceiling for the first one is 40-70% of its cash
    and it is known in advance. This opponent takes one of the best stores still to come at one
    credit over that ceiling (and over the bid in view), up to ``raid_share`` of its cash; its
    second store is whatever SpiceBot's own rules then buy with what is left. Several raiders take
    the best stores one after another: the one first in name among those that have not raided yet.
    """

    name = "hostile_raider"
    description = ("SpiceBot plus the auction of the practice-match winners: one of the best stores at one credit "
                   "over the target's ceiling and the bid in view, up to 90% of its cash; then a cheap second store")
    #: "One of the best": expected customers at least this share of the best store still to come.
    top_quality = 0.9
    #: The most it pays for that store, as a share of its cash.
    raid_share = 0.9

    def _quality(self, obs: Observation, store_id: int) -> float:
        """Customers of a store if every store of its zones gets an owner."""
        return sum(obs.zones[z].population / max(1, len(obs.zones[z].store_ids))
                   for z in zones_of(obs, store_id) if z in obs.zones)

    def _is_top(self, obs: Observation, rnd: RoundInfo) -> bool:
        if rnd.store_id is None:
            return False
        open_ids = {r.store_id for r in obs.open_rounds}
        to_come = [sid for sid, st in obs.stores.items()
                   if st.owner is None and (sid in open_ids or sid not in obs.auctioned_store_ids)]
        best = max((self._quality(obs, sid) for sid in to_come), default=0.0)
        return best > 0 and self._quality(obs, rnd.store_id) >= self.top_quality * best

    def _my_turn(self, obs: Observation) -> bool:
        waiting = [team for team in allies(obs, self.name) if free_slots(obs, team) >= 2]
        return bool(waiting) and waiting[0] == obs.me

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        theirs = self._target_plan(obs, target, final=final).get(rnd.round_id)
        if target is None or not final or self.slots_left(obs) < 2 or rnd.leader == obs.me:
            return own
        if not self._is_top(obs, rnd) or not self._my_turn(obs):
            return own
        bid = max(own or 0, (theirs or 0) + 1, rnd.high_bid + 1)
        if bid > math.floor(self.raid_share * obs.balance) or (theirs is None and own is None and rnd.high_bid == 0):
            return own
        self._count("raids")
        return bid


class HostileShill(_Watcher, _Mirror):
    """SpiceBot with one move added: it makes the target pay its ceiling.

    Where `enhanced_v3` does not simply bid its ceiling (a first store that must not be missed, a
    map whose zones are not published, rounds open together), its bid is a step above the bid in
    view, up to a ceiling it does not show. This opponent asks its model for that ceiling and, as
    the round opens, shows a bid just below it. The target tops it at the final call and pays about
    its ceiling instead of a step over nothing. If the target does not come, the shill owns a store
    at a price the target itself was ready to pay; it never risks more than ``max_risk`` of its cash.
    """

    name = "hostile_shill"
    description = ("SpiceBot plus one move: as a round opens it shows a bid just under the ceiling its model "
                   "of the target gives, so that the target's last-moment bid pays that ceiling")
    #: The push must be worth this share of the starting budget, or the round is left alone.
    min_gain = 0.02
    #: Cash put at risk in one shill bid, as a share of what we hold.
    max_risk = 0.6
    #: Credits kept between our bid and the highest the target still tops.
    margin = 1

    def _reset(self) -> None:
        super()._reset()
        self._asked: set[int] = set()

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        self._target_plan(obs, target, final=final)  # keeps the shadow's memory in step
        first = rnd.round_id not in self._asked
        self._asked.add(rnd.round_id)
        if (target is None or final or own is not None or not first or rnd.high_bid > 0
                or self.slots_left(obs) <= 0 or free_slots(obs, target) <= 0 or obs.auction is None):
            return own
        shadow = self._the_shadow()
        unprovoked = shadow.probe(obs, target).get(rnd.round_id)
        if unprovoked is None:
            return None  # it is not going to bid here: nothing to push, and we could be left with the store
        cap = min(math.floor(self.max_risk * obs.balance), cash_of(obs, target) or 0, obs.auction.max_bid)
        found = shadow.ceiling(obs, target, rnd, obs.me, cap)
        if found is None:
            return None
        shown, answer = found
        shown = max(rnd.high_bid + 1, shown - self.margin)
        if answer - unprovoked < self.min_gain * obs.auction.starting_balance:
            return None  # it pays its ceiling anyway
        bid = self.legal_bid(obs, rnd, shown)
        if bid is not None:
            self._count("shill_bids")
            self._count("shill_push", answer - unprovoked)
        return bid


# ====================================================================== auction: the coalition


class HostileDenier(_Watcher, _Hostile):
    """A coalition that keeps the target out of the stores it would win.

    Members know what the target is about to bid (the same model as ``hostile_sniper``). Whenever it
    is about to bid, one member bids a credit more: the one with a free slot and the cash, poorest
    first, so that the richer ones are still there when the target's bids grow. Every round a member
    wins this way is a round the target would have won, so no slot is spent in vain. A bid the
    target shows early (it does that when stores have sold for more than all it meant to spend) is
    answered at the final call; a bid of all its cash can only be met by the same amount in the
    same instant, and then chance decides who arrived first. Members keep their slots for this while
    the target can still buy; they buy for themselves when stores are about to run out. They pay
    what the target was ready to pay, for stores the target wanted: denying costs them little.
    """

    name = "hostile_denier"
    description = ("Coalition: whenever the target is about to bid, the member with a free slot and the cash "
                   "(poorest first) bids one credit more; slots are kept for that while the target can still buy")
    kind = "coalition"
    #: Members buy for themselves once this few rounds per free slot of theirs are still to come.
    own_rounds = 2
    #: Meet a bid of all the target's cash with all of ours (chance decides between equal bids).
    all_in = True

    def _designated(self, obs: Observation, amount: int) -> str | None:
        """The member that places a bid of ``amount``: free slot, enough cash, poorest first."""
        able = []
        for team in allies(obs, self.name):
            cash = cash_of(obs, team)
            if cash is not None and cash >= amount and free_slots(obs, team) > 0:
                able.append((cash, team))
        return min(able)[1] if able else None

    def _holding(self, obs: Observation, target: str) -> bool:
        """Whether our free slots are still kept for the target's bids."""
        if free_slots(obs, target) <= 0:
            return False
        to_come = self.rounds_to_come(obs) + len(obs.open_rounds)
        return to_come > self.own_rounds * self.slots_left(obs)

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        theirs = self._target_plan(obs, target, final=final).get(rnd.round_id)
        if target is None or self.slots_left(obs) <= 0:
            return own
        shown = rnd.high_bid if rnd.leader == target else None
        if theirs is not None and theirs > rnd.high_bid:
            # It bids now: at the final call, or early with everything it has.
            who = self._designated(obs, theirs + 1)
            if who == obs.me:
                self._count("topped")
                return self.legal_bid(obs, rnd, theirs + 1)
            if who is None and self.all_in and self._designated(obs, theirs) == obs.me:
                # Nobody has a credit more than it bids: the same amount, and chance decides.
                self._count("met")
                return self.legal_bid(obs, rnd, theirs)
        elif final and shown is not None and self._designated(obs, shown + 1) == obs.me:
            self._count("answered")
            return self.legal_bid(obs, rnd, shown + 1)
        return None if self._holding(obs, target) else own


class HostileCloser(HostileDenier):
    """A coalition that leaves the target its first store and takes every chance at its second.

    With one slot left, `enhanced_v3` bids only for a store about as good as the second best still
    to come (``EnhancedV2Agent._single_bid``: ``value >= similar x future[free]``), at 60% of what it
    can spend while four such stores remain, and passes every lesser store, even one that closes
    with no bid at all. Its second store therefore comes from a handful of rounds, mostly late, at
    an amount that follows from its public cash. The members keep their slots and their whole
    budget until the target owns a store; from then on, whenever the target is about to bid, the
    poorest member that can pay bids one credit more. Where the field would have outbid the target
    anyway the member's bid costs nothing (first price: only the winner pays); where it wins, the
    member owns a store the target judged among the best left, at the target's price. Members buy
    for themselves once few rounds are left per free slot, and never end the auction without a store.
    """

    name = "hostile_closer"
    description = ("Coalition: leaves the target its first store, then tops by one credit every bid it places "
                   "for a second (the poorest member that can pay); slots and budget are kept for that")
    #: The target's stores from which its bids are topped (1: its second store only).
    deny_from = 1
    #: A member without a store bids for one once this few rounds are left (the last-resort purchase).
    last_resort_rounds = 3
    #: A member without a store takes a store that is about to close with no bid in view, and that
    #: the target is not about to bid for, at this share of the starting budget (stores close unbid
    #: in most sequential auctions on plentiful maps; one slot is all the denial needs).
    free_store_share = 0.02

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        theirs = self._target_plan(obs, target, final=final).get(rnd.round_id)
        if target is None or self.slots_left(obs) <= 0:
            return own
        if len(stores_of(obs, target)) >= self.deny_from:
            bid = super()._move(obs, rnd, own, final=final)
            if bid is None and theirs is None:
                bid = self._free_store(obs, rnd, own, final=final)
        else:
            bid = None if self._holding(obs, target) else own
        return bid if bid is not None else self._last_resort(obs, rnd, own, final=final)

    def _free_store(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        """With no store yet, a store nobody has bid on by the final call, for a small sum."""
        if not final or self.owned(obs) > 0 or rnd.high_bid > 0 or obs.auction is None:
            return None
        bid = self.legal_bid(obs, rnd, max(own or 0, math.floor(self.free_store_share * obs.auction.starting_balance)))
        if bid is not None:
            self._count("free_store_bids")
        return bid

    def _last_resort(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        """A member must own a store: with none and few rounds left, it bids for what is in front of it."""
        to_come = self.rounds_to_come(obs) + len(obs.open_rounds)
        if not final or self.owned(obs) > 0 or to_come > self.last_resort_rounds:
            return None
        return self.legal_bid(obs, rnd, max(own or 0, rnd.high_bid + 1))


# ====================================================================== zone-parallel: the wall


class HostileFlooder(_Watcher, _Hostile):
    """ZONE_PARALLEL: a wall of bids over every store of a batch, paid for once.

    When the rounds of a batch are open together, a bid must top the bid in view, and a round
    whose leader cannot pay (or has no slot left) at closing goes to the next bidder who can. Our
    bot bids once per batch, at the final call, and only where its amount tops the bid in view
    (``EnhancedV2Agent._choose_in_batch``; ``ParallelMixin._choose_bid``). This opponent asks its
    model of the target, as the batch opens, whether the target is about to bid in it; if so it
    finds the lowest bid that, shown on every store of the batch, leaves the target with nothing to
    bid, and places that wall early (one store per cooldown window: four per batch at the arena's
    timing), a credit more on the store it wants for itself. At closing it pays for that store (and
    for the next if the wall is under half its cash, which fills both its slots); the others fall to
    whoever bid before the wall, or to nobody. The target cannot bid
    under a wall, so it leaves the batch with nothing. The unpaid bids of the wall also stand as
    the closing bids of their rounds in what the simulator publishes (``AuctionResult.closing_bids``):
    whether the real server publishes them too is not known, so that part of the effect is the
    simulator's. Members of a coalition take turns (the richest with a free slot first); a member
    keeps its slots for walls and buys for itself only when the auction is about to end. In a
    sequential auction it plays SpiceBot's own auction.
    """

    name = "hostile_flooder"
    description = ("ZONE_PARALLEL griefer: where the target is about to bid in a batch, an early wall of bids "
                   "on every store of it, just high enough to silence the target; it pays for one or two of them")
    kind = "griefer"
    #: Most a wall may cost (the bid at its top), as a share of the member's cash.
    max_share = 1.0
    #: A member without a store buys for itself once this few stores are still to come after the batch.
    last_resort_stores = 4
    #: Bisection of the wall stops at this share of the starting budget.
    resolution = 0.005

    def _reset(self) -> None:
        super()._reset()
        self._walls: dict[frozenset[int], dict[int, int]] = {}

    def auction_slice(self, index: int, slices: int) -> bool:
        """Asked at every slice it may bid in (the simulator then shows it every open round): a
        wall is built one store per cooldown window."""
        return True

    def _batch_key(self, obs: Observation) -> frozenset[int]:
        return frozenset(r.round_id for r in obs.open_rounds)

    def _designated(self, obs: Observation, amount: int) -> str | None:
        """The member that builds this wall: a free slot and the cash, richest first."""
        able = [(-(cash_of(obs, t) or 0), t) for t in allies(obs, self.name)
                if (cash_of(obs, t) or 0) >= amount and free_slots(obs, t) > 0]
        return min(able)[1] if able else None

    def _silences(self, obs: Observation, target: str, level: int) -> bool:
        """Whether a bid of ``level`` in view on every store of the batch leaves the target silent."""
        shown = {r.round_id: (max(level, r.high_bid), obs.me if level > r.high_bid else r.leader)
                 for r in obs.open_rounds}
        return not self._the_shadow().probe(obs, target, shown, final=True)

    def _plan_wall(self, obs: Observation, target: str) -> dict[int, int]:
        """Store id -> bid of the wall for the batch now open ({} = no wall)."""
        if obs.auction is None or self.slots_left(obs) <= 0:
            return {}
        if not self._the_shadow().probe(obs, target, final=True):
            return {}  # it is not about to bid here
        n = len(obs.open_rounds)
        top_cap = math.floor(self.max_share * obs.balance)
        hi = top_cap - (n - 1)
        if hi < obs.auction.min_bid or not self._silences(obs, target, hi):
            return {}  # no wall we can pay for keeps it out
        lo = max(obs.auction.min_bid, max(r.high_bid for r in obs.open_rounds) + 1)
        step = max(1, math.floor(self.resolution * obs.auction.starting_balance))
        if self._silences(obs, target, lo):
            hi = lo
        while hi - lo > step:
            mid = (lo + hi) // 2
            if self._silences(obs, target, mid):
                hi = mid
            else:
                lo = mid
        level = hi
        if self._designated(obs, level + n - 1) != obs.me:
            return {}
        # The store we want most gets the top of the wall: that is the one we pay for.
        order = sorted((r.store_id for r in obs.open_rounds if r.store_id is not None),
                       key=lambda sid: (-self.expected_customers(obs, next(r for r in obs.open_rounds if r.store_id == sid)), sid))
        return {sid: level + n - 1 - i for i, sid in enumerate(order)}

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        if len(obs.open_rounds) <= 1 or obs.auction is None:
            return own  # sequential: SpiceBot's own auction
        self._target_plan(obs, target, final=final)  # every call, so the shadow hears what the target hears
        key = self._batch_key(obs)
        if key not in self._walls:
            self._walls[key] = self._plan_wall(obs, target) if target is not None else {}
            if self._walls[key]:
                self._count("walls")
                self._count("wall_stores", len(self._walls[key]))
        wall = self._walls[key]
        if wall:
            if rnd.store_id in wall and rnd.leader != obs.me:
                bid = self.legal_bid(obs, rnd, wall[rnd.store_id])
                if bid is not None:
                    self._count("wall_bids")
                return bid
            return None
        # No wall here: the slots are kept for later walls; a member without a store buys one in
        # the last batches (it must own a store), above the bid in view if need be.
        if self.owned(obs) == 0 and self.rounds_to_come(obs) <= self.last_resort_stores:
            bid = self.legal_bid(obs, rnd, max(own or 0, rnd.high_bid + 1))
            if bid is not None:
                self._count("last_resort_bids")
            return bid
        return None


# ====================================================================== zone: the dumper


class HostileDumper(_Hostile):
    """A rival that moves in next door and sells at cost.

    Rating follows the price against the zone's sales-weighted average, and customers follow
    rating. A store that shares a zone with the target's and sells full shelves at what the goods
    cost pulls that average down: the target either keeps its price and loses rating and customers
    every tick, or follows the price down and earns nothing there. The dumper earns nothing either
    (that is what makes it a griefer): it keeps its cash and takes a middling place.

    At the auction it waits for the target to buy and then takes a store that serves one of the
    target's zones, at whatever that costs; with several dumpers, each of the target's stores gets
    one neighbour. Elsewhere it plays the ordinary game.
    """

    name = "hostile_dumper"
    description = ("Zone griefer: buys a store in a zone of each of the target's stores and sells there at cost "
                   "with full shelves, so that the target loses rating or its margin")
    kind = "griefer"
    roll = True
    #: Slots kept for stores next to the target's while stores are plentiful (one where they are scarce).
    follow_slots = 2
    #: What a store next to the target's may cost, as a share of the starting budget: any store of
    #: the zone will do, and selling at cost with full shelves needs the cash more than the store.
    follow_share = 0.3
    #: Price in a zone shared with the target: unit cost x (1 + this).
    dump_margin = 0.0
    #: Members buy for themselves once this few rounds per free slot of theirs are still to come.
    own_rounds = 2

    # ------------------------------------------------------------------ auction

    def _open_targets(self, obs: Observation, target: str) -> list[frozenset[int]]:
        """Zones of each store of the target that no member's store serves yet."""
        ours: set[int] = set()
        for team in allies(obs, self.name):
            for sid in stores_of(obs, team):
                ours |= zones_of(obs, sid)
        return [z for z in (zones_of(obs, sid) for sid in stores_of(obs, target)) if z and not z & ours]

    def _designated(self, obs: Observation) -> str | None:
        """The member that goes for a store next to the target's: free slot, richest first."""
        able = [(-(cash_of(obs, team) or 0), team) for team in allies(obs, self.name) if free_slots(obs, team) > 0]
        return min(able)[1] if able else None

    def _reserved(self, obs: Observation) -> int:
        return 1 if self._scarce(obs) else self.follow_slots

    def _still_to_follow(self, obs: Observation, target: str) -> bool:
        """Whether a store next to the target's may still come up."""
        if free_slots(obs, target) > 0:
            return True
        wanted = set().union(*self._open_targets(obs, target))
        open_ids = {r.store_id for r in obs.open_rounds}
        return any(
            s.owner is None and sid not in obs.auctioned_store_ids and sid not in open_ids and wanted & set(s.zone_ids or ())
            for sid, s in obs.stores.items()
        )

    def _move(self, obs: Observation, rnd: RoundInfo, own: int | None, *, final: bool) -> int | None:
        target = find_target(obs)
        if target is None or self.slots_left(obs) <= 0 or obs.auction is None:
            return own
        zones = round_zones(obs, rnd)
        if any(zones & wanted for wanted in self._open_targets(obs, target)):
            if not final or self._designated(obs) != obs.me:
                return None
            limit = math.floor(self.follow_share * obs.auction.starting_balance)
            bid = self.legal_bid(obs, rnd, min(max(own or 0, limit), limit, obs.balance - self._seed(obs)))
            if bid is not None:
                self._count("follow_bids")
            return bid
        to_come = self.rounds_to_come(obs) + len(obs.open_rounds)
        keep = min(self._reserved(obs), self.slots_left(obs))
        if self.slots_left(obs) > keep or to_come <= self.own_rounds * self.slots_left(obs):
            return own
        return None if self._still_to_follow(obs, target) else own

    # ------------------------------------------------------------------ the shop

    def _contact(self, obs: Observation, store_id: int) -> bool:
        """Whether this store of ours serves a zone that a store of the target serves."""
        target = find_target(obs)
        if target is None:
            return False
        mine = zones_of(obs, store_id)
        return any(mine & zones_of(obs, sid) for sid in stores_of(obs, target))

    def _dumping(self, obs: Observation, store_id: int) -> bool:
        return self._contact(obs, store_id)

    def _dump_price(self, cost: float) -> int:
        return max(1, math.ceil(cost * (1.0 + self.dump_margin)))

    def _price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int:
        if stock <= 0 or not self._dumping(obs, store_id):
            return super()._price(obs, store_id, stock, cost)
        # Never below the price that empties the shelf: unserved customers cost us rating.
        return self.clamp_price(max(self._dump_price(cost), self._sell_out_price(obs, store_id, stock)))

    def _target_units(self, obs: Observation, store_id: int, cost: float) -> int:
        own = obs.own.get(store_id)
        if own is None or not self._dumping(obs, store_id):
            return super()._target_units(obs, store_id, cost)
        return min(own.capacity, math.ceil(self.willing(obs, store_id, self._dump_price(cost)) * self.buffer))


class HostilePredator(HostileDumper):
    """The dumper that means to win: cheap until its rating is at the top, then it collects.

    Next to one store of the target it sells a little above cost with full shelves until its
    rating is high; the target's rating has fallen meanwhile (or its margin has). Then it prices
    for profit with most of the zone's customers, and goes back to the low price when its rating
    has worn down. Its other store plays the ordinary game.
    """

    name = "hostile_predator"
    description = ("Zone exploiter: next to one store of the target it sells just above cost until its rating "
                   "is at the top, then prices for profit with most of the zone's customers, and repeats")
    kind = "exploiter"
    follow_slots = 1
    follow_share = 0.35
    dump_margin = 0.03
    #: Rating at which the low price ends, and the one at which it comes back.
    harvest_at = 4.7
    rebuild_at = 3.9

    def _reset(self) -> None:
        super()._reset()
        self._harvesting: set[int] = set()

    def _dumping(self, obs: Observation, store_id: int) -> bool:
        if not self._contact(obs, store_id):
            return False
        rating = obs.stores[store_id].rating
        if rating >= self.harvest_at:
            self._harvesting.add(store_id)
        elif rating < self.rebuild_at:
            self._harvesting.discard(store_id)
        return store_id not in self._harvesting


# ====================================================================== supply: the queue trap

#: A block lasts this long: signed when room shows, it is ACTIVE through the three queue steps a
#: bot with ``queue_patience_ticks = 2`` waits before it cancels, runs out after the third, and so
#: shows the room again at the very decision in which that bot cancels and orders again.
BLOCK_TICKS = 3
#: Deliveries of such a block: a contract of D ticks delivers D - 1 times.
BLOCK_DELIVERIES = BLOCK_TICKS - 1


class HostileBlinker(_Hostile):
    """The queue trap, played by a team that gives up part of its own margin for it.

    `enhanced_v3` (like most arena bots) orders where a supplier shows free room, and cancels a
    contract that has waited two ticks in the queue. Cancelling a QUEUED contract costs the penalty
    (20%) on *all* its prepaid ticks. So: whenever a cheap supplier shows room, this bot takes all
    of it with a three-tick contract at an offer above anybody's (the next dearer list price plus
    one beats SpiceBot's capped premium). Orders placed into that room by others stay queued; two
    ticks later they are cancelled at a 20% loss, in the same decision the block runs out and shows
    the room again, and the next order walks into it. The goods of the blocks are sold in our
    stores (they cost 1.5 x the offer per unit, about what customers pay), so the trap costs the
    margin on those units and nothing more.
    """

    name = "hostile_blinker"
    description = ("Queue trap: takes all visible room of the cheapest suppliers with 3-tick contracts at a top "
                   "offer, so that orders placed into that room wait, are cancelled at the 20% penalty and walk in again")
    kind = "griefer"
    #: Suppliers trapped: this many of the cheapest.
    trap_suppliers = 2
    #: Blocks held at once, as a multiple of what our stores sell per tick (a block delivers on two
    #: ticks of three, so 1.5 means every unit we sell comes from a block).
    block_share = 1.5
    #: Units the smallest block worth holding has (orders below a bot's reorder tolerance are not repeated).
    min_block = 3
    #: Offer over the next dearer list price, and how much it rises after a block failed to activate.
    top_margin = 1
    raise_step = 2
    #: The offer never exceeds this multiple of the list price.
    max_offer_factor = 2.0

    def _reset(self) -> None:
        super()._reset()
        self._raised: dict[int, int] = {}      # supplier -> extra credits after lost queues
        self._blocks: set[int] = set()         # ids of our live blocks
        self._failed: set[int] = set()         # ... of those that did not activate at once
        self._pending: list[tuple[int, int, int, int]] = []  # (tick, supplier, store, qty) just submitted

    # --- which suppliers, what offer

    def _trap_ids(self, obs: Observation) -> list[int]:
        return [s.id for s in self.by_price(obs)[: self.trap_suppliers]]

    def _top_offer(self, obs: Observation, sup: SupplierInfo) -> int:
        dearer = [s.price for s in obs.suppliers.values() if s.price > sup.price]
        base = (min(dearer) if dearer else sup.price) + self.top_margin
        offer = base + self._raised.get(sup.id, 0)
        return max(sup.price, min(offer, math.floor(self.max_offer_factor * sup.price)))

    # --- the shop sees the blocks as a steady stream

    def _is_block(self, c: ContractInfo) -> bool:
        return c.id in self._blocks

    def _track_blocks(self, obs: Observation) -> None:
        """Give ids to the blocks submitted last tick (an order's id is not returned by the server)."""
        live = {c.id for c in obs.contracts}
        self._blocks &= live
        self._failed &= live
        if self._pending:
            known = set(self._blocks)
            wanted = {(s, st, q) for _, s, st, q in self._pending}
            for c in obs.contracts:
                if c.id in known or c.duration != BLOCK_TICKS:
                    continue
                if (c.supplier_id, c.store_id, c.qty) in wanted and c.end_tick == obs.tick - 1 + BLOCK_TICKS:
                    self._blocks.add(c.id)
            self._pending = []

    def _block_rate(self, obs: Observation, store_id: int) -> float:
        """Units per tick the blocks of this store deliver on average."""
        held = sum(c.qty for c in obs.contracts if self._is_block(c) and c.store_id == store_id)
        return held * BLOCK_DELIVERIES / BLOCK_TICKS

    def _target_units(self, obs: Observation, store_id: int, cost: float) -> int:
        # Ordinary supply covers what the blocks do not bring.
        return max(0, super()._target_units(obs, store_id, cost) - math.ceil(self._block_rate(self._full, store_id)))

    def _suppliers(self, obs: Observation) -> list[SupplierInfo]:
        # Ordinary supply stays away from the trapped suppliers.
        trapped = set(self._trap_ids(obs))
        return [s for s in super()._suppliers(obs) if s.id not in trapped]

    def _arriving(self, obs: Observation, store_id: int, cancelled: set[int]) -> int:
        return super()._arriving(self._full, store_id, cancelled)

    def unit_cost(self, obs: Observation, store_id: int) -> float:
        return super().unit_cost(self._full, store_id)

    # --- the decision

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._fresh_game(obs)
        self._track_blocks(obs)
        self._full = obs
        acts: list[Action] = []
        dropped: set[int] = set()
        for c in obs.contracts:
            if not self._is_block(c) or c.active:
                continue
            if obs.tick >= c.end_tick - BLOCK_TICKS + 1 and c.id not in self._failed:
                # Did not activate when it could: somebody offered more. Offer more next time.
                self._failed.add(c.id)
                self._raised[c.supplier_id] = self._raised.get(c.supplier_id, 0) + self.raise_step
                self._count("blocks_failed")
            if c.end_tick - obs.tick <= 1:  # would run out in the queue, lost whole
                acts.append(CancelContract(c.id))
                dropped.add(c.id)
        ordinary = dataclasses.replace(obs, contracts=tuple(c for c in obs.contracts if not self._is_block(c)))
        shop = list(_Challenger.playing_actions(self, ordinary))
        spent = sum(a.cost for a in shop if isinstance(a, SubmitContract))
        acts += shop
        acts += self._new_blocks(obs, obs.balance - spent, dropped)
        return acts

    def _new_blocks(self, obs: Observation, cash: int, dropped: set[int]) -> list[Action]:
        if not obs.my_store_ids or (obs.max_contract_duration or 0) < BLOCK_TICKS:
            return []
        if obs.playing_ticks is not None and obs.playing_ticks_exact and obs.tick + BLOCK_TICKS > obs.playing_ticks:
            return []
        sales = {}
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.unit_cost(obs, sid)
            sales[sid] = _Challenger._target_units(self, obs, sid, cost)
        if not sales:
            return []
        held = {sid: 0 for sid in sales}
        for c in obs.contracts:
            if self._is_block(c) and c.id not in dropped and c.store_id in held:
                held[c.store_id] += c.qty
        out: list[Action] = []
        budget = math.floor(cash * self.max_cash_share)
        for sup_id in self._trap_ids(obs):
            sup = obs.suppliers[sup_id]
            room = sup.free
            offer = self._top_offer(obs, sup)
            # The store that can still take most goods gets the block.
            for sid in sorted(sales, key=lambda s: held[s] - self.block_share * sales[s]):
                want = math.floor(self.block_share * sales[sid]) - held[sid]
                qty = min(room, want, budget // (offer * BLOCK_TICKS))
                if qty < self.min_block:
                    continue
                out.append(SubmitContract(sup_id, sid, qty, offer, BLOCK_TICKS))
                self._pending.append((obs.tick, sup_id, sid, qty))
                self._count("blocks_signed")
                held[sid] += qty
                room -= qty
                budget -= qty * offer * BLOCK_TICKS
        return out


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    HostilePlain,
    HostileMirror,
    HostileSniper,
    HostileRaider,
    HostileShill,
    HostileDenier,
    HostileCloser,
    HostileFlooder,
    HostileDumper,
    HostilePredator,
    HostileBlinker,
)
