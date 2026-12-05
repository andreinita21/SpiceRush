"""`enhanced_v2`: the strategy (src/spicebot/strategy/enhanced_v2.py) and the arena prototype it was
measured as (arena/prototypes.py). One round at a time it is `prize_auction`; rounds open together
get its own logic."""

from __future__ import annotations

import dataclasses
import math

from arena.prototypes import EnhancedV2, PrizeAuction

from conftest import make_settings
from sim_harness import auction_observation, round_for
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent, EnhancedV2Config
from spicebot.strategy.registry import make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy


def v1() -> PrizeAuction:
    return PrizeAuction(AdaptiveConfig.from_strategy(STRATEGY))


def v2() -> EnhancedV2:
    return EnhancedV2(AdaptiveConfig.from_strategy(STRATEGY))


def strategy() -> EnhancedV2Agent:
    """The strategy the live bot can run (strategy.name = "enhanced_v2")."""
    agent = make_agent_from({**STRATEGY, "name": "enhanced_v2"})
    assert isinstance(agent, EnhancedV2Agent)
    return agent


def lone_stores(populations: dict[int, int], owners: dict[int, str] | None = None) -> World:
    """Three teams; every store alone in its own zone."""
    owners = owners or {}
    return World(
        P,
        playing_ticks=300,
        zones=[Zone(i, f"Z{i}", pop, (i,)) for i, pop in populations.items()],
        stores=[Store(i, f"S{i}", 1000, owners.get(i), P.initial_rating) for i in populations],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances={"A": 60_000, "B": 80_000, "C": 100_000},
    )


def one_zone_batch(batch_population: int, later_population: int) -> World:
    """Stores 1-3 share one zone and are auctioned together; stores 4-14 are alone in later zones."""
    zones = [Zone(1, "Batch", batch_population, (1, 2, 3))]
    zones += [Zone(i, f"Z{i}", later_population, (i,)) for i in range(4, 15)]
    return World(
        P,
        playing_ticks=300,
        zones=zones,
        stores=[Store(i, f"S{i}", 1000, None, P.initial_rating) for i in range(1, 15)],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )


def test_one_round_at_a_time_it_bids_exactly_what_version_one_bids() -> None:
    for closing in ((), (5_000,), (20_000, 22_000, 18_000), (60_000, 70_000)):
        for high_bid in (0, 3_000, 30_000):
            for populations in (
                dict.fromkeys(range(1, 15), 1000),
                dict.fromkeys(range(1, 15), 1000) | {4: 3000},
            ):
                w = lone_stores(populations, owners={1: "A", 2: "B", 3: "A"})
                obs = auction_observation(
                    w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 2, 3), closing_bids=closing
                )
                rnd = round_for(w, 4, high_bid=high_bid, leader="B" if high_bid else None)
                for final in (False, True):
                    old = v1().auction_bid(obs, rnd, final=final)
                    assert v2().auction_bid(obs, rnd, final=final) == old, (closing, high_bid, final)


def test_a_rival_leading_more_rounds_than_it_has_slots_does_not_crowd_the_zone() -> None:
    # Two rivals with room for all three stores between them: the zone will be full.
    w = one_zone_batch(batch_population=900, later_population=300)
    crowd = tuple(
        round_for(w, sid, round_id=sid, high_bid=5_000, leader="A" if sid < 3 else "B") for sid in (1, 2, 3)
    )
    obs = auction_observation(w, "C", rules=RULES, open_rounds=crowd)
    agent = v2()
    assert all(agent.auction_bid(obs, r, final=True) is None for r in crowd)
    # One rival with a single slot left leads all three: it can win only one of them.
    w = one_zone_batch(batch_population=900, later_population=300)
    w.stores[14].owner = "A"
    one_rival = tuple(round_for(w, sid, round_id=sid, high_bid=5_000, leader="A") for sid in (1, 2, 3))
    obs = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(14,), open_rounds=one_rival)
    agent = v2()
    placed = [b for b in (agent.auction_bid(obs, r, final=True) for r in one_rival) if b is not None]
    assert len(placed) == 1 and placed[0] > 5_000


def test_a_batch_gets_exactly_one_bid_and_equal_stores_cost_the_opening_sum() -> None:
    w = one_zone_batch(batch_population=900, later_population=400)
    rounds = tuple(round_for(w, sid, round_id=sid) for sid in (1, 2, 3))
    obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
    agent = v2()
    assert all(agent.auction_bid(obs, r, final=False) is None for r in rounds), (
        "nothing before the final call"
    )
    bids = [agent.auction_bid(obs, r, final=True) for r in rounds]
    placed = [b for b in bids if b is not None]
    assert len(placed) == 1, "one bid fits before the deadline"
    assert placed[0] == math.floor(EnhancedV2.bargain_share * obs.balance)


def test_a_batch_is_left_alone_when_later_zones_promise_more() -> None:
    w = one_zone_batch(batch_population=900, later_population=2000)
    rounds = tuple(round_for(w, sid, round_id=sid) for sid in (1, 2, 3))
    obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
    agent = v2()
    assert all(agent.auction_bid(obs, r, final=True) is None for r in rounds)


def test_a_zone_where_rivals_bid_on_every_store_is_not_worth_a_slot() -> None:
    w = one_zone_batch(batch_population=900, later_population=400)
    rounds = tuple(
        round_for(w, sid, round_id=sid, high_bid=5_000, leader="A" if sid < 3 else "B") for sid in (1, 2, 3)
    )
    obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
    agent = v2()
    assert all(agent.auction_bid(obs, r, final=True) is None for r in rounds)


def test_how_often_unbid_stores_sell_is_learned_from_the_auction() -> None:
    w = one_zone_batch(batch_population=900, later_population=2000)
    rounds = tuple(round_for(w, sid, round_id=sid) for sid in (1, 2, 3))
    agent = v2()
    before = agent._late_sale()
    assert before == EnhancedV2.late_sale_prior
    agent.auction_bid(auction_observation(w, "C", rules=RULES, open_rounds=rounds), rounds[0], final=True)
    for sid in (1, 2, 3):
        w.stores[sid].owner = "A"  # all three were sniped by a rival after all
    later = (round_for(w, 4, round_id=4), round_for(w, 5, round_id=5))
    sold = auction_observation(w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 2, 3), open_rounds=later)
    sold = dataclasses.replace(sold, closing_prices={1: 9_000, 2: 7_000, 3: 8_000})
    agent.auction_bid(sold, later[0], final=False)
    assert agent._late_sale() > before
    assert agent._late_prices == [9_000, 7_000, 8_000]


def test_the_strategy_reads_the_knobs_the_prototype_was_measured_with() -> None:
    cfg = EnhancedV2Config.from_strategy(STRATEGY)
    for key in STRATEGY["enhanced_v2"]:
        assert getattr(cfg, key) == getattr(EnhancedV2, key), key
    assert cfg.share_first == cfg.share_next == PrizeAuction.fallback_share


def test_the_strategy_bids_what_the_prototype_bids() -> None:
    # One round at a time.
    for closing in ((), (5_000,), (20_000, 22_000, 18_000), (60_000, 70_000)):
        for high_bid in (0, 3_000, 30_000):
            for populations in (
                dict.fromkeys(range(1, 15), 1000),
                dict.fromkeys(range(1, 15), 1000) | {4: 3000},
            ):
                w = lone_stores(populations, owners={1: "A", 2: "B", 3: "A"})
                obs = auction_observation(
                    w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 2, 3), closing_bids=closing
                )
                rnd = round_for(w, 4, high_bid=high_bid, leader="B" if high_bid else None)
                for final in (False, True):
                    assert strategy().auction_bid(obs, rnd, final=final) == v2().auction_bid(
                        obs, rnd, final=final
                    )
    # Rounds open together.
    for later in (300, 400, 2000):
        for leaders in ((None, None, None), ("A", None, None), ("A", "A", "B"), ("A", "A", "A")):
            w = one_zone_batch(batch_population=900, later_population=later)
            rounds = tuple(
                round_for(w, sid, round_id=sid, high_bid=5_000 if who else 0, leader=who)
                for sid, who in zip((1, 2, 3), leaders, strict=True)
            )
            obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
            new, old = strategy(), v2()
            for final in (False, True):
                assert [new.auction_bid(obs, r, final=final) for r in rounds] == [
                    old.auction_bid(obs, r, final=final) for r in rounds
                ], (later, leaders, final)


def test_no_method_of_the_strategies_it_builds_on_is_replaced_by_accident() -> None:
    """A helper that takes the name of a method of the adaptive or baseline strategy changes what
    their code calls (5 December: a new ``_chances`` made every bid for a first store at risk
    raise). Every override has to be listed here on purpose."""
    meant = {"__init__", "_choose_bid"}
    for cls, parents in ((EnhancedV2Agent, (AdaptiveAgent,)), (EnhancedV2, (PrizeAuction, AdaptiveAgent))):
        inherited = {name for parent in parents for klass in parent.__mro__ for name in vars(klass)}
        own = {
            name for name, value in vars(cls).items() if callable(value) or isinstance(value, staticmethod)
        }
        allowed = meant | ({"auction_bid"} if cls is EnhancedV2 else set())
        assert own & inherited <= allowed, sorted((own & inherited) - allowed)


def test_a_first_store_at_risk_in_the_last_rounds_gets_the_adaptive_bid_without_an_error() -> None:
    # Three teams, two stores left, we have none: the adaptive logic prices the bid from what the
    # last stores sold for (its ``_price_to_win``).
    w = lone_stores(dict.fromkeys(range(1, 5), 1000), owners={1: "A", 2: "B"})
    obs = auction_observation(
        w, "C", rules=RULES, rounds_closed=2, auctioned=(1, 2), closing_bids=(30_000, 40_000)
    )
    rnd = round_for(w, 3)
    plain = AdaptiveAgent(AdaptiveConfig.from_strategy(STRATEGY))
    for agent in (strategy(), v2()):
        assert agent._first_store_at_risk(obs)
        for final in (False, True):
            assert agent.auction_bid(obs, rnd, final=final) == plain.auction_bid(obs, rnd, final=final)


def test_where_zones_are_published_only_as_rounds_open_the_adaptive_logic_decides() -> None:
    w = lone_stores(dict.fromkeys(range(1, 15), 1000), owners={1: "A", 2: "B", 3: "A"})
    obs = auction_observation(
        w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 2, 3), closing_bids=(20_000,)
    )
    hidden = {sid: dataclasses.replace(s, zone_ids=None) if sid > 4 else s for sid, s in obs.stores.items()}
    blind = dataclasses.replace(obs, stores=hidden)
    rnd = round_for(w, 4)
    plain = AdaptiveAgent(AdaptiveConfig.from_strategy(STRATEGY))
    for agent in (strategy(), v2()):
        assert agent.auction_bid(blind, rnd, final=True) == plain.auction_bid(blind, rnd, final=True)
