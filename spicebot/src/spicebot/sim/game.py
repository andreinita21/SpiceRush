"""One complete simulated game: auction, then the playing ticks, then the result sheet."""

from __future__ import annotations

import random
import time
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from spicebot.api.contract import CLASS_DNQ
from spicebot.core.model import Agent, AuctionRules
from spicebot.rules.engine import Limits, World
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import apply, observe, shared_view
from spicebot.sim.auction import SEQUENTIAL, AuctionResult, run_auction
from spicebot.sim.mapgen import GameMap


@dataclass(frozen=True, slots=True)
class GameConfig:
    params: GameParams
    playing_ticks: int
    rules: AuctionRules
    auction_strategy: str = SEQUENTIAL
    #: True = the organizers announced the game length, so bots know it exactly from the start.
    reveal_game_length: bool = False
    limits: Limits | None = None
    #: Rule parameters the bots *believe* (``None`` = the truth). Lets a run test wrong priors.
    beliefs: GameParams | None = None
    #: False = the server publishes no map geometry: during the auction a store's zones are
    #: learned only when its round opens.
    membership_known: bool = True


@dataclass(slots=True)
class TeamResult:
    team: str
    agent: str
    score: int
    rank: int  # competition order: unclassified teams first, then by score
    classification: str | None
    stores: int
    paid_at_auction: int
    revenue: int
    #: Customers its stores attract when play begins (zone population split among owned stores).
    customers: float = 0.0
    units_sold: int = 0
    units_wasted: int = 0
    short_store_ticks: int = 0  # store-ticks served below the fulfilment target
    rejected_actions: int = 0
    refused_bids: int = 0
    agent_errors: int = 0
    decisions: int = 0
    decision_ms_total: float = 0.0
    decision_ms_max: float = 0.0
    #: Every decision time in ms, kept only for the teams named in ``run_game(track=...)``.
    decision_samples: list[float] = field(default_factory=list)


@dataclass(slots=True)
class GameResult:
    teams: dict[str, TeamResult]
    auction: AuctionResult
    ticks: int
    stores_total: int
    stores_owned: int
    population: int = 0
    final_ratings: dict[int, float] = field(default_factory=dict)

    def ranking(self) -> list[TeamResult]:
        return sorted(self.teams.values(), key=lambda t: t.rank)


def run_game(
    game_map: GameMap,
    agents: Mapping[str, Agent],
    config: GameConfig,
    rng: random.Random,
    *,
    track: Collection[str] = (),
) -> GameResult:
    """Play one game. ``agents`` maps team name to its agent; every team starts with the same cash.

    An agent that raises is treated as silent for that call and counted in ``agent_errors``: one
    broken bot must not end the game for the others (on the real server it would simply send nothing).
    """
    tracked = frozenset(track)
    zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
    world = World(
        config.params,
        playing_ticks=config.playing_ticks,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(agents, config.rules.starting_balance),
        limits=config.limits,
    )
    auction = run_auction(
        world,
        agents,
        config.rules,
        rng,
        strategy=config.auction_strategy,
        reveal_game_length=config.reveal_game_length,
        membership_known=config.membership_known,
        beliefs=config.beliefs,
    )
    owned = {t: len(world.stores_of(t)) for t in agents}
    classification = {t: CLASS_DNQ for t in agents if owned[t] == 0}
    results = {
        t: TeamResult(
            t,
            getattr(agents[t], "name", type(agents[t]).__name__),
            0,
            0,
            classification.get(t),
            owned[t],
            auction.paid[t],
            0,
            refused_bids=auction.refused_bids[t],
            agent_errors=auction.agent_errors[t],
        )
        for t in agents
    }
    for zone in world.zones:
        open_stores = [world.stores[i] for i in zone.store_ids if world.stores[i].owner is not None]
        for store in open_stores:
            assert store.owner is not None
            results[store.owner].customers += zone.population / len(open_stores)
    order = list(agents)
    closing_prices = auction.closing_prices
    target = config.params.fulfillment_target
    while not world.finished:
        view = shared_view(world, classification)
        rng.shuffle(order)  # on the real server requests reach the lock in arbitrary order
        for team in order:
            r = results[team]
            obs = observe(
                world,
                team,
                auction=config.rules,
                beliefs=config.beliefs,
                reveal_game_length=config.reveal_game_length,
                classifications=classification,
                shared=view,
                closing_bids=auction.closing_bids,
                closing_prices=closing_prices,
            )
            started = time.perf_counter()
            try:
                actions = list(agents[team].actions(obs))
            except Exception:
                r.agent_errors += 1
                actions = []
            took = (time.perf_counter() - started) * 1000.0
            r.decisions += 1
            r.decision_ms_total += took
            r.decision_ms_max = max(r.decision_ms_max, took)
            if team in tracked:
                r.decision_samples.append(took)
            r.rejected_actions += len(apply(world, team, actions))
        report = world.step()
        for store_id, st in report.stores.items():
            owner = world.stores[store_id].owner
            if owner is None:
                continue
            r = results[owner]
            r.units_sold += st.sold
            r.units_wasted += st.wasted
            r.short_store_ticks += st.willing > 0 and st.sold < target * st.willing
    for team, r in results.items():
        r.score, r.revenue = world.score(team), world.revenue[team]
    # Competition order (GameService.getCompetitionClassification): unclassified before DNQ, then by score.
    ordered = sorted(results.values(), key=lambda r: (r.classification is not None, -r.score, r.team))
    for position, r in enumerate(ordered, 1):
        r.rank = position
    return GameResult(
        teams=results,
        auction=auction,
        ticks=world.tick,
        stores_total=len(world.stores),
        stores_owned=sum(owned.values()),
        population=game_map.population,
        final_ratings={s.id: s.rating for s in world.stores.values() if s.owner},
    )
