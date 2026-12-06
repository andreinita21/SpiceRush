"""apex_predator, module ``auction``: the auction while one round is open at a time.

The auction is a sequence of sealed first-price sales (a bid placed in the last instants cannot be
answered) to buyers with public budgets and a public number of free slots. This module bids in it
by the textbook recipe, written out in docs/apex/auction.md:

1. **What a store is worth.** A customer earns a known profit over the game; cash left after the
   auction is working capital, worth much more than its face value while it is short
   (:meth:`AuctionMixin._auction_cash_worth`).
2. **What rivals will bid.** :class:`RivalModel` keeps what this auction has shown: what stores
   like this one closed at, and how many rivals could pay each price then and can pay it now (their
   cash and slots are public). From that it gives, for any bid, the chance that no rival bids as
   much; a bid no rival can afford is certain.
3. **What waiting is worth.** A Bellman recursion over the stores still to come, in sampled orders,
   with those chances (:func:`plan`): the value of every (free slots, cash) state.
4. **The bid.** The amount that maximises chance of winning x value of winning + chance of losing
   x value of waiting; no bid when waiting is worth more.

It decides only where ``enhanced_v2`` would call ``_single_bid``: one round open, the map known, and
not a first store that the existing protection considers at risk (that one stays with the adaptive
logic; with ``auction_first_store_raise`` this module may only raise that bid, never lower it).
Without enough comparable sales, without trustworthy standings, or on anything unexpected, the
decision is the one of ``enhanced_v3``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from spicebot.core.model import Observation, RoundInfo

if TYPE_CHECKING:
    from spicebot.strategy.enhanced_v3 import EnhancedV3Agent as _Base
else:
    _Base = object

#: Price levels, as shares of the starting balance, at which the number of rivals able to pay is
#: remembered for every sale: dense at the bottom, where most stores close, then every 5 %.
_LEVELS: tuple[float, ...] = (
    0.0025, 0.01, 0.03, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5,
    0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0,
)  # fmt: skip
#: The weight of a sale halves every ``auction_memory`` rounds.
_HALVING = 0.5
#: How many times, and by how much, the span of comparable stores is widened for a store with too
#: few comparable sales.
_WIDENINGS = 3
_WIDEN = 2.0
#: Stores whose values differ by less than this (in logarithm) share one price curve in the plan.
_BUCKET_STEP = 0.1
#: A sale whose weight has fallen under this share of a fresh comparable one is ignored.
_NEGLIGIBLE = 0.02
#: The chance of winning is never taken as certain from sales alone: only a bid no rival can pay is.
_ALMOST_SURE = 0.98
#: Under this chance that the price is above the bid in view, the sales say nothing about how far
#: above it will end; the price is then spread evenly up to what the richest rival can pay.
_SURPRISE = 0.05
#: A candidate bid must improve the expected result by this share of the store's worth to replace a
#: cheaper one: it keeps noise in the estimates from buying a chance with real money.
_WORTHWHILE = 0.002
#: The premium of working capital falls with the square of the cash still missing, so its sum
#: over the cash in hand is a cube (the integral of that square).
_CUBE = 3
#: The square root of two, of the normal distribution written with the error function.
_ROOT_TWO = math.sqrt(2.0)
#: Divisor of a bisection, and of the middle of a sorted list.
_BISECT = 2
#: Bids tried over a rival bid in view, as raises of it (besides the usual price levels).
_RAISES: tuple[float, ...] = (0.02, 0.05, 0.1, 0.2, 0.35, 0.6, 1.0, 2.0)
#: Laplace's rule of succession: after k events in n trials the next one has chance (k + 1) / (n + 2).
_SUCCESSION = 2


class Sale(NamedTuple):
    """One closed round, as it looked from our seat."""

    index: int  # rounds closed before it
    store_id: int
    value: float  # customers it would have added to our stores
    price: int  # the highest bid; 0 when nobody bid
    exposure: tuple[float, ...]  # rivals able to pay each of _LEVELS when its round opened
    winner: str | None


class RivalModel:
    """What one auction has taught about rival bidding.

    Kept apart from the agent, and made only of public facts, so that a later stage can carry it to
    the next game against the same teams on the same map: ``sales`` (what every store closed at and
    how many rivals could pay each price), ``paid`` (per rival: the value of each store it bought,
    the price, and its cash before), ``late`` (the rival bid in view at our final call against the
    closing price: how much of the bidding lands after the last state we see).
    """

    def __init__(self) -> None:
        self.sales: list[Sale] = []
        self.paid: dict[str, list[tuple[float, int, int]]] = {}
        self.late: list[tuple[int, int]] = []

    def record(self, sale: Sale, cash_before: int | None, seen: int | None) -> None:
        self.sales.append(sale)
        if sale.winner is not None and cash_before is not None:
            self.paid.setdefault(sale.winner, []).append((sale.value, sale.price, cash_before))
        if seen is not None:
            self.late.append((seen, sale.price))

    def raised(self, quiet: bool | None, prior: float, weight: float) -> float:
        """Share of the rounds in which the price ended above the bid in view at our final call:
        of the rounds with nothing in view (``quiet``), of those with a bid in view (``False``) or
        of all (``None``), counted with ``weight`` rounds' worth of ``prior``."""
        pairs = [(seen, price) for seen, price in self.late if quiet is None or (seen <= 0) == quiet]
        return (sum(1 for seen, price in pairs if price > seen) + prior * weight) / (len(pairs) + weight)

    def weights(
        self, index: int, value: float, span: float, memory: float, enough: float = 0.0
    ) -> list[tuple[Sale, float]]:
        """Sales of stores like one of ``value``, each with its weight: 1 for a store of the same
        value sold just now, less the more its value differs and the older it is.

        A sale stops counting when the values differ by ``span`` (in logarithm). When that leaves
        less than ``enough`` weight, the span is doubled, up to ``_WIDENINGS`` times: a store unlike
        any sold so far is judged by the nearest ones, not by nothing."""
        out: list[tuple[Sale, float]] = []
        if value <= 0 or span <= 0 or memory <= 0:
            return out
        for _ in range(_WIDENINGS + 1):
            out = []
            for sale in self.sales:
                if sale.value <= 0:
                    continue
                alike = 1.0 - abs(math.log(sale.value / value)) / span
                if alike <= 0:
                    continue
                weight = alike * _HALVING ** (max(0, index - sale.index) / memory)
                if weight >= _NEGLIGIBLE:
                    out.append((sale, weight))
            if sum(w for _, w in out) >= enough:
                break
            span *= _WIDEN
        return out

    def evidence(self, index: int, value: float, span: float, memory: float) -> float:
        """How many comparable sales the model has for a store of ``value``, in weight."""
        return sum(w for _, w in self.weights(index, value, span, memory))

    def prices(
        self,
        index: int,
        value: float,
        cap: int,
        floor: int,
        levels: Sequence[float],
        *,
        span: float,
        memory: float,
        margin: float,
        prior: float,
        enough: float,
        spread: float = 0.0,
    ) -> Prices:
        """What comparable sales say a store of ``value`` goes for, before counting who can pay now.

        ``bids`` are the amounts worth considering (just above every comparable price, and the
        price levels in between); ``under`` the chance that the price is under each, from the
        sales alone: a past price counts as beaten by a bid above it by ``margin``, and ``prior``
        sales' worth of ignorance says the price may be anything between the cheapest of them and
        ``cap``; ``then`` is how many rivals could pay each bid at those sales. With ``spread`` each
        past price stands for a log-normal of that standard deviation around it instead of a
        single amount: the next store of the kind may go for less than any did, or for more."""
        used = self.weights(index, value, span, memory, enough)
        total = sum(w for _, w in used)
        then = [0.0] * len(levels)
        edges = []
        for sale, weight in used:
            edges.append((sale.price * (value / sale.value) * (1.0 + margin), weight))
            then = [t + weight * able for t, able in zip(then, sale.exposure, strict=True)]
        edges.sort()
        wanted = {max(floor, math.floor(edge) + 1) for edge, _ in edges} | {max(floor, math.ceil(x)) for x in levels}
        bids = sorted(b for b in wanted if b <= cap)
        under = []
        before = []
        below = 0.0
        position = 0
        lowest = edges[0][0] if edges else 0.0
        for bid in bids:
            if spread > 0:
                below = sum(weight * _lognormal(bid, edge, spread) for edge, weight in edges)
            else:
                while position < len(edges) and edges[position][0] < bid:
                    below += edges[position][1]
                    position += 1
            unknown = (bid - lowest) / (cap - lowest) if cap > lowest else 1.0
            under.append((below + prior * max(0.0, unknown)) / (total + prior))
            before.append(_at(levels, then, bid) / total if total > 0 else 0.0)
        return Prices(tuple(bids), tuple(under), tuple(before), floor)

    def curve(
        self,
        index: int,
        value: float,
        exposure: Sequence[float],
        levels: Sequence[float],
        cap: int,
        floor: int,
        *,
        span: float,
        memory: float,
        margin: float,
        prior: float,
        power: float,
        enough: float,
        spread: float = 0.0,
    ) -> list[tuple[int, float]]:
        """Bids worth considering for a store of ``value``, ascending, each with the chance that no
        rival bids as much: :meth:`prices` with the rivals able to pay now (:func:`chances`)."""
        found = self.prices(
            index, value, cap, floor, levels, span=span, memory=memory, margin=margin, prior=prior, enough=enough,
            spread=spread,
        )
        return chances(found, exposure, levels, cap, power)


class Prices(NamedTuple):
    """The price of one kind of store as comparable sales give it (:meth:`RivalModel.prices`)."""

    bids: tuple[int, ...]
    under: tuple[float, ...]
    then: tuple[float, ...]
    floor: int


def chances(
    prices: Prices, exposure: Sequence[float], levels: Sequence[float], cap: int, power: float
) -> list[tuple[int, float]]:
    """(bid, chance that no rival bids as much), ascending, for rivals able to pay as ``exposure``
    says (their number at each of ``levels``) and the richest of them holding ``cap``.

    The chance from the sales is raised to the power (rivals able to pay the bid now) / (rivals
    able to pay it at those sales): every rival able to pay is one more independent chance of being
    outbid, and fewer of them remain as the auction goes. A bid that no rival can pay is certain;
    the last entry, one credit above ``cap``, always is."""
    out: list[tuple[int, float]] = []
    best = 0.0
    for bid, under, then in zip(prices.bids, prices.under, prices.then, strict=True):
        if bid > cap:
            break
        now = _at(levels, exposure, bid)
        chance = under
        if now <= 0:
            chance = 1.0
        elif then > 0 and power > 0:
            chance **= min(1.0, now / then) ** power
        best = max(best, min(chance, _ALMOST_SURE))
        out.append((bid, best))
    out.append((max(prices.floor, cap + 1), 1.0))
    return out


def _lognormal(x: float, median: float, spread: float) -> float:
    """Chance that a log-normal amount of that ``median`` and log standard deviation is under ``x``."""
    if median <= 0:
        return 1.0
    if x <= 0:
        return 0.0
    return _HALVING * (1.0 + math.erf(math.log(x / median) / (spread * _ROOT_TWO)))


def _at(levels: Sequence[float], values: Sequence[float], x: float) -> float:
    """``values`` (given at ``levels``) at ``x``, by linear interpolation; flat outside."""
    if x <= levels[0]:
        return values[0]
    last = len(levels) - 1
    if x >= levels[last]:
        return values[last]
    low, high = 0, last
    while high - low > 1:
        middle = (low + high) // _BISECT
        if levels[middle] <= x:
            low = middle
        else:
            high = middle
    share = (x - levels[low]) / (levels[high] - levels[low])
    return values[low] + share * (values[high] - values[low])


def thin(curve: Sequence[tuple[int, float]], count: int) -> list[tuple[int, float]]:
    """At most ``count`` entries of a price curve, spread evenly over the chance of winning (the
    cheapest bid reaching each step), the certain one always kept."""
    if len(curve) <= count or count < 1:
        return list(curve)
    out: list[tuple[int, float]] = []
    position = 0
    for step in range(1, count):
        target = step / count
        while position < len(curve) - 1 and curve[position][1] < target:
            position += 1
        if not out or out[-1][0] != curve[position][0]:
            out.append(curve[position])
    if out[-1][0] != curve[-1][0]:
        out.append(curve[-1])
    return out


def plan(
    stores: Sequence[tuple[float, Sequence[tuple[int, float]]]],
    free: int,
    cash: int,
    keep: Sequence[int],
    gain: float,
    worth: Callable[[float], float],
    no_store: float,
    steps: int,
    takeover: tuple[Sequence[float], float, float] | None = None,
    impatience: float = 0.0,
    informed: float = 0.0,
) -> list[list[float]]:
    """The value of every state before the stores of ``stores`` are sold in that order.

    ``stores`` gives each store's value (customers) and its price curve (bid, chance of winning).
    The result is ``table[slots][i]``: what is expected with ``slots`` free slots and cash
    ``i * cash / steps`` when playing each round at best, in credits of final score:
    ``gain`` per customer bought plus ``worth(cash left)``, less ``no_store`` when all ``free``
    slots are still free at the end. ``keep[slots]`` is the cash a purchase made with that many
    slots free must leave. This is the Bellman recursion of a budget-constrained sequential
    first-price auction with independent rival prices:

        V(slots, cash) = max over bids b of  p(b) (gain v + V'(slots - 1, cash - b)) + (1 - p(b)) V'(slots, cash)

    ``takeover`` describes the first-store protection of the adaptive logic, which decides instead
    of this plan once it sees the first store at risk: (chance, for each position of ``stores``,
    that it takes over at that round, share of the cash it then pays, customers of the store it
    gets). It applies to the state with all ``free`` slots free.

    ``impatience`` is the share of what the future promises beyond the present holdings that is
    written off for every round of waiting: the allowance for a plan that is too hopeful (its
    prices are independent draws and its order of stores is known, and both flatter waiting).

    ``informed`` is the share of rounds in which the price is in view before the final bid (no
    rival bids after our last look). In those the bidder pays what the store goes for and no
    more, and buys only when that is worth it:

        V(slots, cash) = W + sum over price levels b of  P(price in level b) max(0, gain v + V'(slots - 1, cash - b) - W)

    with W = V'(slots, cash); in the others the bid is sealed, as in the first formula.
    """
    unit = cash / steps if steps > 0 else 0.0
    spent = [worth(i * unit) for i in range(steps + 1)]
    table = [spent] + [list(spent) for _ in range(free)]
    table[free] = [x - no_store for x in spent]
    ends = table
    patience = 1.0 - impatience
    if unit <= 0:
        return table
    for position in range(len(stores) - 1, -1, -1):
        value, curve = stores[position]
        prize = gain * value
        cheapest = curve[0][0] if curve else math.inf
        forced = takeover[0][position] if takeover is not None else 0.0
        updated = [spent]
        for slots in range(1, free + 1):
            stay, below = table[slots], table[slots - 1]
            row = []
            for i in range(steps + 1):
                waiting = stay[i]
                best = waiting
                limit = i * unit - keep[slots]
                if cheapest <= limit:
                    seen = 0.0
                    before = 0.0
                    for bid, chance in curve:
                        if bid > limit:
                            break
                        at = (i * unit - bid) / unit
                        j = int(at)
                        after = below[j] + (at - j) * (below[j + 1] - below[j]) if j < steps else below[steps]
                        surplus = prize + after - waiting
                        if waiting + chance * surplus > best:
                            best = waiting + chance * surplus
                        if surplus > 0:
                            seen += (chance - before) * surplus
                        before = chance
                    best += informed * (waiting + seen - best)
                if forced > 0 and slots == free and takeover is not None:
                    at = i * (1.0 - takeover[1])
                    j = int(at)
                    after = below[j] + (at - j) * (below[j + 1] - below[j]) if j < steps else below[steps]
                    best += forced * (gain * takeover[2] + after - best)
                if impatience > 0:
                    best = ends[slots][i] + patience * (best - ends[slots][i])
                row.append(best)
            updated.append(row)
        table = updated
    return table


def takeover_chances(rounds: int, margin: int, unsold: float, last: int) -> list[float]:
    """For each of the next ``rounds`` rounds, the chance that the first-store protection takes
    over at that round, given that it has not before.

    It does once the stores still to come no longer exceed the free slots of rivals: ``margin`` is
    how many more of them than slots there are now, and every round that finds no buyer (chance
    ``unsold``) takes one away. It also does in the ``last`` rounds, whatever the margin."""
    out = []
    # ways[k]: chance that exactly k rounds found no buyer so far and the protection is not on yet
    ways = [1.0] + [0.0] * max(0, margin - 1)
    for position in range(rounds):
        alive = sum(ways)
        if margin < 1 or rounds - position - 1 < last or alive <= 0:
            out.append(1.0)
            continue
        hit = ways[-1] * unsold  # one more unsold round uses up the margin
        for k in range(len(ways) - 1, 0, -1):
            ways[k] = ways[k] * (1.0 - unsold) + ways[k - 1] * unsold
        ways[0] *= 1.0 - unsold
        out.append(hit / alive)
    return out


class Forecast:
    """Price curves for the rounds to come, with rivals spending as they go.

    The rounds are cut in ``phases``. In each, every store of the sampled order is taken to sell
    at its typical price (the bid that wins half the time) to the richest rival able to pay, which
    is then poorer by that much and has one slot less: so later phases see fewer rivals able to
    pay, and prices that fall as slots fill."""

    def __init__(
        self,
        order: Sequence[tuple[float, int]],
        prices: dict[int, Prices],
        rivals: Sequence[tuple[int, int]],
        levels: Sequence[float],
        phases: int,
        power: float,
        count: int,
    ) -> None:
        self._prices, self._levels, self._power, self._count = prices, levels, power, count
        self.span = max(1, math.ceil(len(order) / max(1, phases)))
        self._states: list[tuple[tuple[float, ...], int]] = []
        self._curves: dict[tuple[int, int], list[tuple[int, float]]] = {}
        purses = sorted(([cash, slots] for cash, slots in rivals if cash > 0 and slots > 0), reverse=True)
        for start in range(0, max(1, len(order)), self.span):
            phase = len(self._states)
            self._states.append((able([p[0] for p in purses], levels), purses[0][0] if purses else 0))
            for _, bucket in order[start : start + self.span]:
                typical = next((bid for bid, chance in self.curve(bucket, phase) if chance >= _HALVING), 0)
                if purses and prices[bucket].floor < typical <= purses[0][0]:
                    purses[0][0] -= typical
                    purses[0][1] -= 1
                    if purses[0][0] <= 0 or purses[0][1] <= 0:
                        purses.pop(0)
                    purses.sort(reverse=True)

    def curve(self, bucket: int, phase: int) -> list[tuple[int, float]]:
        phase = min(phase, len(self._states) - 1)
        if (bucket, phase) not in self._curves:
            exposure, cap = self._states[phase]
            full = chances(self._prices[bucket], exposure, self._levels, cap, self._power)
            self._curves[bucket, phase] = thin(full, self._count)
        return self._curves[bucket, phase]


def able(cash: Sequence[int], levels: Sequence[float]) -> tuple[float, ...]:
    """How many of the amounts in ``cash`` reach each of ``levels`` (ascending)."""
    ordered = sorted(cash)
    out = []
    position = 0
    for level in levels:
        while position < len(ordered) and ordered[position] < level:
            position += 1
        out.append(float(len(ordered) - position))
    return tuple(out)


@dataclass(slots=True)
class _Opening:
    """What was public when a round opened (kept until the round is closed and recorded)."""

    index: int
    values: dict[int, float]  # customers each store still unsold would add to ours
    rivals: dict[str, tuple[int, int]]  # (cash, free slots) of every rival with a free slot
    levels: tuple[float, ...]  # the price levels, in credits
    exposure: tuple[float, ...]  # rivals able to pay each level
    cap: int  # the cash of the richest of them
    seen: int | None = None  # the rival bid in view at our final call


@dataclass(slots=True)
class _Plan:
    """The values of waiting computed for one round (see :func:`plan`)."""

    key: tuple[int, int, int, int]
    table: list[list[float]]
    curve: list[tuple[int, float]]
    gain: float
    worth: Callable[[float], float]


class AuctionMixin(_Base):
    """The sequential auction of ``apex_predator`` (the module text has the method)."""

    def __init__(self, cfg) -> None:  # type: ignore[no-untyped-def]
        super().__init__(cfg)
        #: What this auction has shown about rival bidding. A separate object on purpose: see RivalModel.
        self.rivals = RivalModel()
        self._auction_seen = 0  # rounds closed at the last call
        self._auction_open: dict[int, _Opening] = {}
        self._auction_plan: _Plan | None = None
        #: Decisions handed back to enhanced_v3 because something unexpected happened here.
        self.auction_faults = 0

    # ------------------------------------------------------------------ entry points

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.cfg.auction_playing_teams:
            obs = self._auction_teams(obs)
        return super().auction_bid(obs, rnd, final=final)

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if not self.cfg.auction_lookahead:
            return super()._choose_bid(obs, rnd, final=final)
        try:
            opening = self._auction_watch(obs, rnd, final=final)
        except (ArithmeticError, LookupError, ValueError, TypeError):
            self.auction_faults += 1
            self._auction_open.clear()
            opening = None
        usual = super()._choose_bid(obs, rnd, final=final)
        if (
            opening is None
            or not final
            or not self.cfg.auction_first_store_raise
            or obs.my_store_ids
            or rnd.leader == obs.me
            or rnd.store_id is None
            or obs.auction is None
            or not self._first_store_at_risk(obs)
        ):
            return usual
        # A first store at risk: the existing protection has decided. Ours may only add to it.
        ours, known = self._auction_decide(obs, rnd, rnd.store_id, obs.auction.max_stores_per_team)
        if known and ours is not None and (usual is None or ours > usual):
            return ours
        return usual

    def _single_bid(self, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> int | None:
        if not self.cfg.auction_lookahead:
            return super()._single_bid(obs, rnd, store_id, free)
        if self.cfg.auction_selection:
            amount, known = self._auction_decide(obs, rnd, store_id, free)
            return amount if known else super()._single_bid(obs, rnd, store_id, free)
        # Shading only: the stores and the ceilings of enhanced_v3, the bid of this module under them.
        usual = super()._single_bid(obs, rnd, store_id, free)
        if usual is None:
            return None
        amount, known = self._auction_decide(obs, rnd, store_id, free, usual)
        return amount if known and amount is not None else usual

    # ------------------------------------------------------------------ what is public

    @staticmethod
    def _auction_teams(obs: Observation) -> Observation:
        """The observation with the number of teams the standings list, when that is fewer than the
        count we were given. The lobby can hold teams that do not play this game (24 and 27 seen
        in the practice matches where 20 played): counted as rivals with free slots, they make
        every first store look at risk. A list without us, or without an owner of a store, is not
        trusted."""
        listed = {s.team for s in obs.standings}
        if not 1 < len(listed) < obs.team_count or obs.me not in listed:
            return obs
        if any(s.owner is not None and s.owner not in listed for s in obs.stores.values()):
            return obs
        return replace(obs, team_count=len(listed))

    def _auction_rivals(self, obs: Observation) -> dict[str, tuple[int, int]] | None:
        """(cash, free slots) of every rival that can still buy a store, or ``None`` when the standings do not
        list every team with our own cash right (then nothing is assumed about rivals).

        A rival's cash is the smaller of what the standings say and what its purchases leave of
        the starting balance: the standings can be one sale late, never early."""
        rules = obs.auction
        if rules is None or len(obs.standings) <= 1 or len(obs.standings) < obs.team_count:
            return None
        if not any(s.team == obs.me and s.balance == obs.balance for s in obs.standings):
            return None
        owned: dict[str, int] = {}
        spent: dict[str, int] = {}
        for sid, store in obs.stores.items():
            if store.owner is None:
                continue
            owned[store.owner] = owned.get(store.owner, 0) + 1
            spent[store.owner] = spent.get(store.owner, 0) + obs.closing_prices.get(sid, 0)
        out = {}
        for standing in obs.standings:
            if standing.team == obs.me or owned.get(standing.team, 0) >= rules.max_stores_per_team:
                continue
            booked = rules.starting_balance - spent.get(standing.team, 0)
            slots = rules.max_stores_per_team - owned.get(standing.team, 0)
            out[standing.team] = (max(0, min(standing.balance, booked)), slots)
        return out

    def _auction_watch(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> _Opening | None:
        """Learn from the rounds that have closed and note what is public as this one opens.

        Returns the opening of this round when this module may decide it, ``None`` otherwise."""
        if obs.rounds_closed < self._auction_seen:  # a new auction with the same agent
            self.rivals = RivalModel()
            self._auction_open.clear()
            self._auction_plan = None
        self._auction_seen = obs.rounds_closed
        for sid in [s for s in self._auction_open if s in obs.auctioned_store_ids]:
            opening = self._auction_open.pop(sid)
            store = obs.stores.get(sid)
            value = opening.values.get(sid, 0.0)
            if store is None or store.owner == obs.me or value <= 0:
                continue  # our own purchase hides what rivals would have paid
            price = obs.closing_prices.get(sid, 0)
            sale = Sale(opening.index, sid, value, price, opening.exposure, store.owner)
            before = opening.rivals[store.owner][0] if store.owner in opening.rivals else None
            self.rivals.record(sale, before, opening.seen)
        sid = rnd.store_id
        if sid is None or obs.auction is None or len(obs.open_rounds) != 1 or sid not in obs.stores:
            return None
        opening = self._auction_open.get(sid)
        if opening is None or opening.index != obs.rounds_closed:
            if not self._map_known(obs):
                return None
            rivals = self._auction_rivals(obs)
            if rivals is None:
                return None
            entries = self._entries(obs)
            values = {
                other: self._adds(obs, other, entries)
                for other, store in obs.stores.items()
                if store.owner is None and other not in obs.auctioned_store_ids and store.zone_ids
            }
            levels = tuple(level * obs.auction.starting_balance for level in _LEVELS)
            cash = [amount for amount, _ in rivals.values()]
            opening = _Opening(obs.rounds_closed, values, rivals, levels, able(cash, levels), max(cash, default=0))
            self._auction_open = {sid: opening}
        if final and rnd.leader != obs.me:
            opening.seen = rnd.high_bid
        elif not final and len(obs.my_store_ids) < obs.auction.max_stores_per_team:
            # The round has just opened: the plan is computed now, so that the final call is quick.
            self._auction_planned(obs, rnd, sid, opening, obs.auction.max_stores_per_team - len(obs.my_store_ids))
        return opening

    # ------------------------------------------------------------------ values

    def _auction_gain(self, obs: Observation, rnd: RoundInfo) -> float | None:
        """Score a customer brings over the game: the operating profit the adaptive strategy
        expects per customer, over the length announced or the one this auction assumes."""
        value = self._store_value(obs, rnd)
        appeal = self._appeal(obs, rnd.zone_names, rnd.store_id)
        believed = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.assumed_ticks
        if value is None or value <= 0 or appeal <= 0 or believed <= 0:
            return None
        ticks = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.auction_ticks
        return self.cfg.auction_customer_worth * value / appeal / believed * ticks

    def _auction_cash_worth(self, obs: Observation, customers: float) -> Callable[[float], float]:
        """Score that cash left after the auction is worth: itself, plus what it earns as working
        capital. A team starts by buying goods with what the auction left; short of about
        ``auction_capital_ticks`` ticks of full stock it grows more slowly, and a credit is then
        worth ``auction_capital_worth`` credits more at nothing, a premium that falls with the
        square of the share still missing and is gone once the need is covered (measured:
        docs/apex/auction.md)."""
        need = self.cfg.auction_capital_ticks * customers * obs.params.demand_per_customer * obs.wholesale_mean
        premium = self.cfg.auction_capital_worth
        if need <= 0 or premium <= 0:
            return float

        def worth(cash: float) -> float:
            missing = max(0.0, 1.0 - cash / need)
            return cash + premium * need / _CUBE * (1.0 - missing**_CUBE)

        return worth

    # ------------------------------------------------------------------ the plan and the bid

    def _auction_prices(self, obs: Observation, opening: _Opening, value: float) -> Prices:
        """What the sales seen so far say a store of ``value`` goes for (:meth:`RivalModel.prices`)."""
        assert obs.auction is not None
        cfg = self.cfg
        return self.rivals.prices(
            opening.index,
            value,
            opening.cap,
            obs.auction.min_bid,
            opening.levels,
            span=cfg.auction_alike_span,
            memory=cfg.auction_memory,
            margin=cfg.auction_price_margin,
            prior=cfg.auction_prior_weight,
            enough=cfg.auction_min_evidence,
            spread=cfg.auction_price_spread,
        )

    def _auction_planned(
        self, obs: Observation, rnd: RoundInfo, store_id: int, opening: _Opening, free: int
    ) -> _Plan | None:
        """The plan for this round, computed once (the round's opening call) and reused."""
        rules = obs.auction
        assert rules is not None
        key = (obs.rounds_closed, store_id, obs.balance, free)
        if self._auction_plan is not None and self._auction_plan.key == key:
            return self._auction_plan
        self._auction_plan = None
        value = opening.values.get(store_id, 0.0)
        cfg = self.cfg
        if value <= 0 or free < 1 or obs.balance <= 0:
            return None
        if self.rivals.evidence(opening.index, value, cfg.auction_alike_span, cfg.auction_memory) < cfg.auction_min_evidence:
            return None
        gain = self._auction_gain(obs, rnd)
        if gain is None:
            return None
        later = sorted((v, sid) for sid, v in opening.values.items() if sid != store_id and v > 0)
        owned = len(obs.my_store_ids)
        wanted = sorted([value, *(v for v, _ in later)], reverse=True)[:free]
        customers = self._portfolio(obs, set(obs.my_store_ids), self._entries(obs)) if owned else 0.0
        worth = self._auction_cash_worth(obs, customers + sum(wanted))
        no_store = cfg.auction_no_store_cost * gain * wanted[0] if owned == 0 else 0.0
        seed = math.floor(cfg.seed_share * rules.starting_balance)
        keep = [0] + [seed * (owned + free - slots + 1) for slots in range(1, free + 1)]
        prices: dict[int, Prices] = {}
        order: list[tuple[float, int]] = []
        for v, _ in later:
            bucket = round(math.log(v) / _BUCKET_STEP)
            if bucket not in prices:
                prices[bucket] = self._auction_prices(obs, opening, math.exp(bucket * _BUCKET_STEP))
            order.append((v, bucket))
        takeover = None
        if owned == 0 and cfg.auction_takeover_share > 0 and order:
            sold = self.rivals.sales
            unsold = (sum(1 for sale in sold if sale.price <= 0) + 1) / (len(sold) + _SUCCESSION)
            margin = len(order) - self._rival_open_slots(obs)
            forced = takeover_chances(len(order), margin, unsold, cfg.safety_rounds - 1)
            takeover = (forced, cfg.auction_takeover_share, later[len(later) // _BISECT][0])
        table = [[0.0] * (cfg.auction_cash_steps + 1) for _ in range(free + 1)]
        rng = random.Random(f"{obs.rounds_closed}/{store_id}")
        orders = max(1, cfg.auction_orders)
        purses = list(opening.rivals.values())
        informed = 1.0 - self.rivals.raised(None, cfg.auction_late_share, cfg.auction_late_weight)
        for _ in range(orders):
            rng.shuffle(order)
            ahead = Forecast(
                order, prices, purses, opening.levels, cfg.auction_phases, cfg.auction_exposure, cfg.auction_bid_levels
            )
            stores = [(v, ahead.curve(bucket, at // ahead.span)) for at, (v, bucket) in enumerate(order)]
            one = plan(
                stores, free, obs.balance, keep, gain, worth, no_store, cfg.auction_cash_steps, takeover,
                cfg.auction_impatience, informed,
            )
            for slots in range(free + 1):
                for i, x in enumerate(one[slots]):
                    table[slots][i] += x / orders
        found = self._auction_prices(obs, opening, value)
        curve = chances(found, opening.exposure, opening.levels, opening.cap, cfg.auction_exposure)
        self._auction_plan = _Plan(key, table, curve, gain, worth)
        return self._auction_plan

    def _auction_decide(
        self, obs: Observation, rnd: RoundInfo, store_id: int, free: int, ceiling: int | None = None
    ) -> tuple[int | None, bool]:
        """(bid, known): the bid of this module for the round (at most ``ceiling``), or ``known``
        false when it has no opinion (not enough comparable sales, standings not usable, something
        unexpected) and the decision belongs to enhanced_v3."""
        try:
            return self._auction_best(obs, rnd, store_id, free, ceiling)
        except (ArithmeticError, LookupError, ValueError, TypeError):
            self.auction_faults += 1
            return None, False

    def _auction_best(
        self, obs: Observation, rnd: RoundInfo, store_id: int, free: int, ceiling: int | None
    ) -> tuple[int | None, bool]:
        rules = obs.auction
        opening = self._auction_open.get(store_id)
        if rules is None or opening is None or opening.index != obs.rounds_closed or free < 1:
            return None, False
        value = opening.values.get(store_id, 0.0)
        if value <= 0:
            return None, True  # it adds nothing to our stores
        made = self._auction_planned(obs, rnd, store_id, opening, free)
        if made is None:
            return None, False
        cfg = self.cfg
        steps = cfg.auction_cash_steps
        unit = obs.balance / steps
        stay, below = made.table[free], made.table[free - 1]
        waiting = stay[steps]
        prize = made.gain * value
        seen = rnd.high_bid if rnd.leader not in (None, obs.me) else 0
        limit = min(self._spendable(obs), rules.max_bid, obs.balance)
        worth = self._worth(obs, rnd)
        if worth is not None and cfg.auction_worth_cap:
            limit = min(limit, worth)
        if ceiling is not None:
            limit = min(limit, ceiling)
        # A rival bid lands after our last look in a share of the rounds only (learned as the
        # auction goes); in the others the bid in view is the price to beat.
        late = self.rivals.raised(seen <= 0, cfg.auction_late_share, cfg.auction_late_weight)
        tail = 1.0 / cfg.auction_raise_spread
        under = 0.0  # the chance, before the bid in view was known, that the price ends under it
        for bid, chance in made.curve:
            if bid > seen:
                break
            under = chance
        bids = {bid for bid, _ in made.curve if bid > seen}
        if seen > 0:
            bids |= {seen + rules.min_bid, *(math.ceil(seen * (1.0 + raise_)) for raise_ in _RAISES)}
        best, best_bid = waiting, None
        position, usual = 0, 0.0
        for bid in sorted(bids):
            if bid > limit:
                break
            while position < len(made.curve) and made.curve[position][0] <= bid:
                usual = made.curve[position][1]
                position += 1
            if bid > opening.cap:
                chance = 1.0
            elif seen > 0:
                if 1.0 - under > _SURPRISE:
                    beyond = 1.0 - (usual - under) / (1.0 - under)
                else:
                    beyond = 1.0 - min(1.0, (bid - seen) / max(1, opening.cap + 1 - seen))
                chance = 1.0 - late * min(beyond, (seen / bid) ** tail)
            else:
                chance = 1.0 - late * (1.0 - usual)
            at = (obs.balance - bid) / unit
            j = int(at)
            after = below[j] + (at - j) * (below[j + 1] - below[j]) if j < steps else below[steps]
            expected = waiting + chance * (prize + after - waiting)
            if expected > best + _WORTHWHILE * prize:
                best, best_bid = expected, bid
        if best_bid is None:
            return None, True
        amount = self._within_rival_cash(obs, int(best_bid))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None, True
        return amount, True
