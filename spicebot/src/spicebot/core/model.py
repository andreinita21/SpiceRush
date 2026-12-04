"""The contract between decision logic and whatever it plays against.

An :class:`Agent` sees an :class:`Observation` and answers with bids and actions. The live
runtime (HTTP + SSE) and the simulator both build observations and both carry out the answers,
so the same agent code runs unchanged in either.

An observation holds only what a real participant can know: public data (standings, ratings,
owners, suppliers) plus the agent's own private data (cash, stock, prices, contracts). Fields
that may be unknown at a given moment are ``None``; agents must cope with that rather than
assume a value.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from spicebot.rules.formulas import GameParams


@dataclass(frozen=True, slots=True)
class AuctionRules:
    starting_balance: int
    round_duration_s: int
    poll_interval_ms: int
    bid_cooldown_ms: int
    max_stores_per_team: int
    min_bid: int
    max_bid: int


@dataclass(frozen=True, slots=True)
class StoreInfo:
    id: int
    name: str
    #: ``None`` until learned (store detail, auction event or market event).
    capacity: int | None
    #: Zones served. ``None`` while membership is unknown.
    zone_ids: tuple[int, ...] | None
    owner: str | None
    rating: float


@dataclass(frozen=True, slots=True)
class ZoneInfo:
    id: int
    name: str
    population: int
    #: Stores known to serve this zone; may be incomplete while ``complete`` is false.
    store_ids: tuple[int, ...]
    complete: bool


@dataclass(frozen=True, slots=True)
class SupplierInfo:
    id: int
    name: str
    price: int
    capacity: int
    used: int

    @property
    def free(self) -> int:
        return max(0, self.capacity - self.used)


@dataclass(frozen=True, slots=True)
class OwnStore:
    id: int
    stock: int
    #: ``None`` = no price set yet (the server would sell at 0).
    price: int | None
    capacity: int


@dataclass(frozen=True, slots=True)
class ContractInfo:
    id: int
    supplier_id: int
    store_id: int
    qty: int
    price: int
    duration: int
    start_tick: int | None
    end_tick: int
    status: str

    @property
    def active(self) -> bool:
        return self.start_tick is not None


@dataclass(frozen=True, slots=True)
class Standing:
    team: str
    score: int
    balance: int
    revenue: int
    classification: str | None


@dataclass(frozen=True, slots=True)
class RoundInfo:
    round_id: int
    store_name: str
    #: ``None`` if the name could not be matched to a known store.
    store_id: int | None
    capacity: int | None
    zone_names: tuple[str, ...]
    high_bid: int
    leader: str | None
    #: Server clock, milliseconds since the epoch.
    ends_at_ms: int


@dataclass(frozen=True, slots=True)
class Observation:
    me: str
    phase: str
    tick: int
    balance: int
    #: ``None`` if the server did not publish auction settings; agents must then not bid.
    auction: AuctionRules | None
    team_count: int
    stores: Mapping[int, StoreInfo]
    zones: Mapping[int, ZoneInfo]
    suppliers: Mapping[int, SupplierInfo]
    own: Mapping[int, OwnStore]
    #: Our QUEUED and ACTIVE contracts.
    contracts: tuple[ContractInfo, ...]
    standings: tuple[Standing, ...]
    #: Current beliefs about the rule parameters (announced, estimated or priors).
    params: GameParams
    #: Longest contract the server accepts; ``None`` until discovered.
    max_contract_duration: int | None
    #: Best knowledge of the game length; ``None`` if unknown. ``playing_ticks_exact`` tells
    #: whether it was announced (exact) or inferred (a lower bound).
    playing_ticks: int | None
    playing_ticks_exact: bool
    open_rounds: tuple[RoundInfo, ...]
    rounds_closed: int
    #: Stores whose auction round has already closed (sold or not); they will not come up again.
    auctioned_store_ids: frozenset[int]
    #: Highest bid of every round that has closed so far, in closing order (0 = nobody bid).
    closing_bids: tuple[int, ...]
    #: The same prices by store id, for the stores that could be matched to a round.
    closing_prices: Mapping[int, int] = field(default_factory=dict)

    @property
    def my_store_ids(self) -> tuple[int, ...]:
        return tuple(sorted(sid for sid, s in self.stores.items() if s.owner == self.me))

    @property
    def wholesale_mean(self) -> float:
        prices = [s.price for s in self.suppliers.values()]
        return sum(prices) / len(prices) if prices else 0.0

    @property
    def ticks_left(self) -> int | None:
        """Ticks still to be simulated after the current one, if the game length is known."""
        return None if self.playing_ticks is None else max(0, self.playing_ticks - self.tick)


# --------------------------------------------------------------------------- actions


@dataclass(frozen=True, slots=True)
class SetPrice:
    store_id: int
    price: int


@dataclass(frozen=True, slots=True)
class SubmitContract:
    supplier_id: int
    store_id: int
    qty: int
    price: int
    duration: int

    @property
    def cost(self) -> int:
        return self.qty * self.price * self.duration


@dataclass(frozen=True, slots=True)
class CancelContract:
    contract_id: int


Action = SetPrice | SubmitContract | CancelContract


class Agent(Protocol):
    """Decision logic. Implementations must be pure with respect to I/O: no network, no sleeping."""

    name: str

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        """Amount to bid on ``rnd`` right now, or ``None`` to stay out.

        Called with ``final=False`` when a round opens or its high bid changes, and once with
        ``final=True`` in the last moments before the deadline, when rivals can no longer react.
        """

    def actions(self, obs: Observation) -> Sequence[Action]:
        """Price changes, new contracts and cancellations to carry out now.

        Called after every tick during PLAYING, once when PLAYING begins (tick 0) and, during
        AUCTION, whenever a round closes (only price changes are legal then).
        """
