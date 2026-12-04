"""Bridge between the rules engine and agents: build observations, apply actions.

The observation given to an agent contains exactly what the real API would let that team see:
public standings, ratings, owners and suppliers, plus its own stock, prices and contracts.
Rivals' prices, stock and contracts are never included (the server hides them by default).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from spicebot.api.contract import PHASE_FINISHED, PHASE_PLAYING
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
from spicebot.rules.formulas import GameParams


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
    classifications: dict[str, str] | None = None,
    closing_bids: Sequence[int] = (),
) -> Observation:
    """What ``team`` can know about ``world`` right now.

    ``beliefs`` lets a test hand the agent wrong parameter beliefs; by default it gets the truth.
    With ``reveal_game_length=False`` the agent only learns the contract-duration limit, as a real
    bot would from the server's error message, and a lower bound for the game length.
    """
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
    all_auctioned = frozenset(world.stores) if auctioned_store_ids is None else frozenset(auctioned_store_ids)
    if reveal_game_length:
        playing_ticks, exact = world.playing_ticks, True
    else:
        from spicebot.rules.formulas import playing_ticks_range

        playing_ticks = playing_ticks_range(world.max_duration, world.params.max_contract_duration_fraction)[
            0
        ]
        exact = False
    return Observation(
        me=team,
        phase=phase or (PHASE_FINISHED if world.finished else PHASE_PLAYING),
        tick=world.tick,
        balance=world.balance[team],
        auction=auction,
        team_count=len(world.balance),
        stores=stores,
        zones=zones,
        suppliers=suppliers,
        own=own,
        contracts=contracts,
        standings=standings,
        params=beliefs or world.params,
        max_contract_duration=world.max_duration,
        playing_ticks=playing_ticks,
        playing_ticks_exact=exact,
        open_rounds=tuple(open_rounds),
        rounds_closed=len(world.stores) if rounds_closed is None else rounds_closed,
        auctioned_store_ids=all_auctioned,
        closing_bids=tuple(closing_bids),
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
            else:  # pragma: no cover - guards against a new action type being forgotten here
                raise TypeError(f"unknown action {action!r}")
        except RuleViolation as violation:
            rejected.append((action, violation))
    return rejected
