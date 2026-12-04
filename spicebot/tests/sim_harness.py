"""Helpers for testing agents in the in-process engine (shared by strategy and opponent tests)."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import Agent, AuctionRules, Observation, RoundInfo, SubmitContract
from spicebot.rules.engine import RuleViolation, Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import apply, observe

#: The server's default rule parameters (GameProperties.java), as used by the recorded server trace.
DEFAULT_PARAMS = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
DEFAULT_RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)


def random_world(
    seed: int,
    *,
    teams: int = 4,
    ticks: int = 60,
    balance: int = 100_000,
    owned: bool = True,
    params: GameParams = DEFAULT_PARAMS,
) -> World:
    """A random but plausible map. With ``owned`` every team holds two stores (as after an auction)."""
    rng = random.Random(seed)
    names = [f"T{i}" for i in range(teams)]
    n_stores = max(2 * teams + 1, rng.randint(2 * teams, 3 * teams))
    n_zones = max(2, n_stores // 3)
    members: dict[int, list[int]] = {z: [] for z in range(1, n_zones + 1)}
    for sid in range(1, n_stores + 1):
        home = rng.randint(1, n_zones)
        members[home].append(sid)
        if rng.random() < 0.2:
            other = rng.choice([z for z in members if z != home])
            members[other].append(sid)
    zones = [
        Zone(z, f"Zone {z}", rng.randint(150, 500), tuple(sorted(set(ids))))
        for z, ids in members.items()
        if ids
    ]
    ids = list(range(1, n_stores + 1))
    rng.shuffle(ids)
    owner = {sid: names[i % teams] for i, sid in enumerate(ids[: 2 * teams])} if owned else {}
    stores = [
        Store(
            sid, f"Store {sid}", rng.choice((220, 310, 350, 400, 440)), owner.get(sid), params.initial_rating
        )
        for sid in range(1, n_stores + 1)
    ]
    population = sum(z.population for z in zones)
    count = rng.randint(3, 7)
    prices = sorted(rng.randint(16, 26) for _ in range(count))
    total_capacity = population * 1.66 * 1.13
    suppliers = [
        Supplier(i + 1, f"Supplier {i + 1}", p, max(20, round(total_capacity * p / sum(prices))))
        for i, p in enumerate(prices)
    ]
    return World(
        params,
        playing_ticks=ticks,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(names, balance),
    )


@dataclass
class PlayResult:
    rejected: dict[str, list[tuple[object, RuleViolation]]] = field(default_factory=dict)
    scores: dict[str, int] = field(default_factory=dict)
    wasted: int = 0
    sold: int = 0
    overspend: list[str] = field(default_factory=list)

    @property
    def rejected_total(self) -> int:
        return sum(len(v) for v in self.rejected.values())


def play(
    world: World,
    agents: Mapping[str, Agent],
    *,
    seed: int = 0,
    rules: AuctionRules = DEFAULT_RULES,
    reveal_game_length: bool = True,
    on_tick: Callable[[World], None] | None = None,
) -> PlayResult:
    """Run the PLAYING phase to the end with one agent per team. Teams without an agent stay idle."""
    rng = random.Random(seed)
    result = PlayResult(rejected={t: [] for t in agents})
    order = list(agents)
    while not world.finished:
        rng.shuffle(order)  # on the real server requests arrive in arbitrary order
        for team in order:
            obs = observe(world, team, auction=rules, reveal_game_length=reveal_game_length)
            actions = list(agents[team].actions(obs))
            if sum(a.cost for a in actions if isinstance(a, SubmitContract)) > obs.balance:
                result.overspend.append(f"{team}@{world.tick}")
            result.rejected[team].extend(apply(world, team, actions))
        report = world.step()
        for st in report.stores.values():
            result.wasted += st.wasted
            result.sold += st.sold
        if on_tick is not None:
            on_tick(world)
    result.scores = {t: world.score(t) for t in world.balance}
    return result


def auction_observation(
    world: World,
    team: str,
    *,
    rules: AuctionRules = DEFAULT_RULES,
    rounds_closed: int = 0,
    auctioned: tuple[int, ...] = (),
    closing_bids: tuple[int, ...] = (),
    open_rounds: tuple[RoundInfo, ...] = (),
) -> Observation:
    """What ``team`` sees in the middle of an auction (no playing has happened yet)."""
    return observe(
        world,
        team,
        auction=rules,
        phase=PHASE_AUCTION,
        rounds_closed=rounds_closed,
        auctioned_store_ids=auctioned,
        closing_bids=closing_bids,
        open_rounds=open_rounds,
    )


def round_for(
    world: World,
    store_id: int,
    *,
    high_bid: int = 0,
    leader: str | None = None,
    round_id: int = 1,
    ends_at_ms: int = 1_800_000_010_000,
) -> RoundInfo:
    zones = tuple(z.name for z in world.zones if store_id in z.store_ids)
    store = world.stores[store_id]
    return RoundInfo(round_id, store.name, store_id, store.capacity, zones, high_bid, leader, ends_at_ms)
