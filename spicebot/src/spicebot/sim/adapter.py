"""Bridge between the rules engine and agents: build observations, apply actions.

The observation given to an agent contains exactly what the real API would let that team see:
public standings, ratings, owners and suppliers, plus its own stock, prices and contracts.
Rivals' prices, stock and contracts are never included (the server hides them by default).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from spicebot.api.contract import PHASE_AUCTION, PHASE_FINISHED, PHASE_PLAYING
from spicebot.core.model import (
    Action,
    AuctionRules,
    CancelContract,
    ContractInfo,
    Observation,
    OwnStore,
    RoundInfo,
    SetPrice,
    Standing,
    StoreInfo,
    SubmitContract,
    SupplierInfo,
    ZoneInfo,
)
from spicebot.rules.engine import RuleViolation, World
from spicebot.rules.formulas import GameParams, playing_ticks_range


@dataclass(frozen=True, slots=True)
class SharedView:
    """The public part of an observation. It is identical for every team at a given moment, so a
    simulator builds it once per decision point and reuses it for all agents."""

    stores: Mapping[int, StoreInfo]
    zones: Mapping[int, ZoneInfo]
    suppliers: Mapping[int, SupplierInfo]
    standings: tuple[Standing, ...]


def shared_view(world: World, classifications: Mapping[str, str] | None = None) -> SharedView:
    zone_ids_by_store: dict[int, list[int]] = {}
    for z in world.zones:
        for sid in z.store_ids:
            zone_ids_by_store.setdefault(sid, []).append(z.id)
    stores = {
        s.id: StoreInfo(s.id, s.name, s.capacity, tuple(zone_ids_by_store.get(s.id, ())), s.owner, s.rating)
        for s in world.stores.values()
    }
    zones = {z.id: ZoneInfo(z.id, z.name, z.population, tuple(z.store_ids), True) for z in world.zones}
    suppliers = {
        s.id: SupplierInfo(s.id, s.name, s.price, s.capacity, s.used) for s in world.suppliers.values()
    }
    labels = classifications or {}
    standings = tuple(
        sorted(
            (
                Standing(t, world.score(t), world.balance[t], world.revenue[t], labels.get(t))
                for t in world.balance
            ),
            key=lambda s: -s.score,
        )
    )
    return SharedView(stores, zones, suppliers, standings)


def mask_membership(view: SharedView, seen: Iterable[int]) -> SharedView:
    """The public view when the server publishes no map geometry: which zones a store serves is
    learned only from its auction round (and, during PLAYING, from the zone statistics).

    ``seen`` are the stores whose round has opened so far. That is the situation on the organizers'
    Default map (docs/API_ANALYSIS.md: ``GET /game/map`` answers ``data: null`` there)."""
    known = frozenset(seen)
    stores = {
        sid: s if sid in known else StoreInfo(s.id, s.name, None, None, s.owner, s.rating)
        for sid, s in view.stores.items()
    }
    zones = {
        zid: ZoneInfo(z.id, z.name, z.population, tuple(i for i in z.store_ids if i in known), False)
        for zid, z in view.zones.items()
    }
    return SharedView(stores, zones, view.suppliers, view.standings)


def observe(
    world: World,
    team: str,
    *,
    auction: AuctionRules | None,
    phase: str | None = None,
    beliefs: GameParams | None = None,
    reveal_game_length: bool = True,
    open_rounds: Sequence[RoundInfo] = (),
    rounds_closed: int | None = None,
    auctioned_store_ids: Iterable[int] | None = None,
    classifications: Mapping[str, str] | None = None,
    closing_bids: Sequence[int] = (),
    closing_prices: Mapping[int, int] | None = None,
    shared: SharedView | None = None,
) -> Observation:
    """What ``team`` can know about ``world`` right now.

    ``beliefs`` lets a test hand the agent wrong parameter beliefs; by default it gets the truth.
    ``reveal_game_length=True`` models organizers announcing the game length: it is known exactly
    from the start. With ``False`` the agent learns only the contract-duration limit and a lower
    bound for the game length, and only once PLAYING has begun (a real bot reads the limit from the
    server's refusal of an over-long contract).
    ``shared`` is an optional pre-built public view (see :func:`shared_view`).
    """
    view = shared or shared_view(world, classifications)
    own = {
        s.id: OwnStore(s.id, s.stock or 0, s.price, s.capacity)
        for s in world.stores.values()
        if s.owner == team
    }
    contracts = tuple(
        ContractInfo(
            c.id, c.supplier_id, c.store_id, c.qty, c.price, c.duration, c.start_tick, c.end_tick, c.status
        )
        for c in sorted(world.live_contracts(team), key=lambda c: c.id)
    )
    all_auctioned = frozenset(world.stores) if auctioned_store_ids is None else frozenset(auctioned_store_ids)
    current_phase = phase or (PHASE_FINISHED if world.finished else PHASE_PLAYING)
    duration_limit: int | None = world.max_duration
    playing_ticks: int | None
    if reveal_game_length:
        playing_ticks, exact = world.playing_ticks, True
    elif current_phase == PHASE_AUCTION:
        # A real bot can only read the limit from a refused contract, and contracts need PLAYING.
        duration_limit, playing_ticks, exact = None, None, False
    else:
        # The limit is observed; turning it into a game length uses the fraction the agent believes.
        believed = beliefs or world.params
        playing_ticks = playing_ticks_range(world.max_duration, believed.max_contract_duration_fraction)[0]
        exact = False
    return Observation(
        me=team,
        phase=current_phase,
        tick=world.tick,
        balance=world.balance[team],
        auction=auction,
        team_count=len(world.balance),
        stores=view.stores,
        zones=view.zones,
        suppliers=view.suppliers,
        own=own,
        contracts=contracts,
        standings=view.standings,
        params=beliefs or world.params,
        max_contract_duration=duration_limit,
        playing_ticks=playing_ticks,
        playing_ticks_exact=exact,
        open_rounds=tuple(open_rounds),
        rounds_closed=len(world.stores) if rounds_closed is None else rounds_closed,
        auctioned_store_ids=all_auctioned,
        closing_bids=tuple(closing_bids),
        closing_prices=dict(closing_prices or {}),
    )


def apply(world: World, team: str, actions: Iterable[Action]) -> list[tuple[Action, RuleViolation]]:
    """Carry out ``actions`` in order. Returns the ones the rules rejected, with the reason."""
    rejected: list[tuple[Action, RuleViolation]] = []
    for action in actions:
        try:
            if isinstance(action, SetPrice):
                world.set_price(team, action.store_id, action.price)
            elif isinstance(action, SubmitContract):
                world.submit_contract(
                    team, action.supplier_id, action.store_id, action.qty, action.price, action.duration
                )
            elif isinstance(action, CancelContract):
                world.cancel_contract(team, action.contract_id)
            else:
                raise RuleViolation("INVALID", f"unknown action {action!r}")
        except RuleViolation as violation:
            rejected.append((action, violation))
    return rejected
