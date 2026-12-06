"""Unit tests for ``gemini-carbon`` (src/spicebot/strategy/gemini_carbon.py)."""

from __future__ import annotations

import math
from dataclasses import replace

from conftest import make_settings
from sim_harness import auction_observation, round_for
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import apply, observe
from spicebot.sim.opponents import ALL_GROUPS, all_opponents
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent
from spicebot.strategy.gemini_carbon import GeminiCarbonAgent
from spicebot.strategy.registry import make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy


def make_gc(**overrides: object) -> GeminiCarbonAgent:
    table = {
        **STRATEGY,
        "name": "gemini-carbon",
        "gemini-carbon": {**STRATEGY["gemini-carbon"], **overrides},
    }
    agent = make_agent_from(table)
    assert isinstance(agent, GeminiCarbonAgent)
    return agent


def test_no_method_of_parent_strategies_is_replaced_by_accident() -> None:
    meant = {
        "__init__",
        "_portfolio",
        "_expected",
        "_choose_bid",
        "actions",
        "_learn_rival_prices",
        "_retiring",
        "_retire",
        "_price_plan",
        "_order",
        "_single_bid",
        "_store_value",
        "_duration",
    }
    inherited = {name for klass in EnhancedV2Agent.__mro__ for name in vars(klass)}
    own = {
        name
        for name, value in vars(GeminiCarbonAgent).items()
        if callable(value) or isinstance(value, staticmethod)
    }
    assert own & inherited <= meant, sorted((own & inherited) - meant)


def test_registered_both_as_strategy_and_as_arena_challenger() -> None:
    a1 = make_agent_from({**STRATEGY, "name": "gemini-carbon"})
    a2 = make_agent_from({**STRATEGY, "name": "gemini_carbon"})
    assert isinstance(a1, GeminiCarbonAgent) and isinstance(a2, GeminiCarbonAgent)
    assert "gemini-carbon" in all_opponents(ALL_GROUPS)


def test_rival_tomography_reads_rival_price_at_rating_cap() -> None:
    w = World(
        P,
        playing_ticks=500,
        zones=[Zone(1, "Z1", 500, (1, 2))],
        stores=[
            Store(1, "Ours", 600, "A", 5.0),
            Store(2, "Rival", 600, "B", 3.5),
        ],
        suppliers=[Supplier(1, "S1", 20, 5_000)],
        balances={"A": 200_000, "B": 200_000},
    )
    w.stores[1].stock = 500
    w.stores[2].stock = 500
    w.set_price("B", 2, 42)
    agent = make_gc(learn_demand=False, rival_price_memory=0.0)
    agent._rival_price[1] = 35.0

    for _ in range(3):
        obs = observe(w, "A", auction=RULES, reveal_game_length=True)
        acts = agent.actions(obs)
        apply(w, "A", acts)
        w.stores[1].stock = 500
        w.stores[2].stock = 500
        w.step()

    assert abs(agent._rival_price[1] - 42.0) <= 1.5



# ------------------------------------------- ULTIMATE_500_TICK_STRATEGY.md, section 10 (the upgrades over enhanced_v2)


def v2() -> EnhancedV2Agent:
    agent = make_agent_from({**STRATEGY, "name": "enhanced_v2"})
    assert type(agent) is EnhancedV2Agent
    return agent


def lone_stores(populations: dict[int, int], owners: dict[int, str] | None = None, capacity: int = 1000) -> World:
    """Three teams; every store alone in its own zone."""
    owners = owners or {}
    return World(
        P,
        playing_ticks=500,
        zones=[Zone(i, f"Z{i}", pop, (i,)) for i, pop in populations.items()],
        stores=[Store(i, f"S{i}", capacity, owners.get(i), P.initial_rating) for i in populations],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )


def one_zone_batch(batch_population: int, later_population: int) -> World:
    """Stores 1-3 share one zone and are auctioned together; stores 4-14 are alone in later zones."""
    zones = [Zone(1, "Batch", batch_population, (1, 2, 3))]
    zones += [Zone(i, f"Z{i}", later_population, (i,)) for i in range(4, 15)]
    return World(
        P,
        playing_ticks=500,
        zones=zones,
        stores=[Store(i, f"S{i}", 1000, None, P.initial_rating) for i in range(1, 15)],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )


def test_settings_are_those_of_sections_10_and_11_and_the_rest_is_enhanced_v2() -> None:
    cfg, base = make_gc().cfg, v2().cfg
    assert (cfg.assumed_ticks, cfg.value_bid_share, cfg.secure_zone_worth, cfg.tie_spread) == (500, 0.35, 1.08, 17)
    assert (cfg.parallel_seed_bar, cfg.seq_shade_min_alike, cfg.seq_shade_min_sales) == (1.0, base.plenty, base.market_memory)
    assert (cfg.uncap_free_after_tick, cfg.cliff_queue_premium, cfg.cliff_gap) == (2, 0, 3)
    assert (cfg.unpressured_free_ratio, cfg.seq_shade_max_price_share) == (2.0, 0.55)
    assert (cfg.endgame_exact_duration, cfg.endgame_drain_ticks) == (False, 8)
    assert cfg.shelf_aware_valuation and cfg.rival_tomography and cfg.endgame_arbitrage
    kept = ("seed_share", "max_cash_share", "buffer_ticks", "supply_margin", "reorder_tolerance", "queue_premium",
            "fair_share_factor", "split_low", "split_high", "patient_share", "rating_weight", "margin_aware_duration")
    assert all(getattr(cfg, k) == getattr(base, k) for k in kept)
    assert (cfg.seed_share, cfg.max_cash_share, cfg.buffer_ticks, cfg.supply_margin, cfg.reorder_tolerance) == (
        0.03, 0.7, 1.0, 0.05, 0.08)
    assert (cfg.queue_premium, cfg.fair_share_factor) == (1, 1.0)


def test_shelf_limits_what_a_store_is_worth_and_not_how_it_ranks() -> None:
    # 10.2 step 1: the cap sits in the worth ceiling (_store_value), not in the rankings (_adds).
    roomy = lone_stores(dict.fromkeys(range(1, 15), 1000), capacity=2000)
    tight = lone_stores(dict.fromkeys(range(1, 15), 1000), capacity=150)
    agent = make_gc(secure_zone_worth=1.0)
    for w in (roomy, tight):
        obs = auction_observation(w, "C", rules=RULES)
        assert agent._adds(obs, 1, agent._entries(obs)) == v2()._adds(obs, 1, v2()._entries(obs))
    worth_roomy = agent._store_value(auction_observation(roomy, "C", rules=RULES), round_for(roomy, 1))
    worth_tight = agent._store_value(auction_observation(tight, "C", rules=RULES), round_for(tight, 1))
    assert worth_roomy is not None and worth_tight is not None and 0 < worth_tight < 0.6 * worth_roomy
    off = make_gc(secure_zone_worth=1.0, shelf_aware_valuation=False)
    plain = off._store_value(auction_observation(tight, "C", rules=RULES), round_for(tight, 1))
    assert plain is not None and plain > worth_tight


def test_a_seed_bid_needs_a_store_as_good_as_the_best_still_to_come_or_the_final_batch() -> None:
    # 10.2 step 2 / 10.4: val >= 1.00 * best_future, or nothing still to come.
    def seeds(batch_population: int, later_population: int, later_closed: bool = False) -> list[int]:
        w = one_zone_batch(batch_population, later_population)
        w.stores[14].owner = "C"  # one slot left: a seed cannot burn two slots in one zone
        auctioned = (14,)
        if later_closed:  # every later round has closed (unsold): this is the final batch
            auctioned = tuple(range(4, 15))
        rounds = tuple(round_for(w, sid, round_id=sid) for sid in (1, 2, 3))
        obs = auction_observation(w, "C", rules=RULES, rounds_closed=len(auctioned), auctioned=auctioned, open_rounds=rounds)
        agent = make_gc(tie_spread=0, value_bid_share=0)
        return [b for b in (agent.auction_bid(obs, r, final=False) for r in rounds) if b is not None]

    assert seeds(900, 300) == [2_500], "better than anything later: one seed, 2.5% of the budget"
    assert seeds(900, 500) == [], "a later store adds more: the slot is kept"
    assert seeds(300, 500, later_closed=True) == [2_500], "final batch: nothing to wait for"


def test_sequential_bid_is_the_full_ceiling_unless_plenty_alike_and_the_market_has_shown_its_price() -> None:
    # 10.2 step 2: shade only with alike >= plenty (4) and market_memory (5) stores already sold.
    sold = dict.fromkeys(range(15, 20), "A") | {20: "B"}
    populations = dict.fromkeys(range(1, 21), 1000)

    def bid(closing: tuple[int, ...], pops: dict[int, int] = populations, **overrides: object) -> int | None:
        w = lone_stores(pops, owners={sid: sold[sid] for sid in list(sold)[: len(closing)]})
        w.balance["A"] = w.balance["B"] = 90_000
        auctioned = tuple(list(sold)[: len(closing)])
        obs = auction_observation(w, "C", rules=RULES, rounds_closed=len(closing), auctioned=auctioned, closing_bids=closing)
        agent = make_gc(tie_spread=0, value_bid_share=0, cap_at_rival_cash=False, **overrides)
        return agent.auction_bid(obs, round_for(w, 1, high_bid=2_000, leader="B"), final=True)

    ceiling = 48_500  # (100,000 - 3,000) * 0.5 among equals
    assert bid(()) == ceiling
    assert bid((10_000,) * 4) == ceiling, "four sales say too little"
    assert bid((10_000,) * 5) == 11_000, "market_markup over the dearest of the last five"
    assert bid((10_000,) * 5, seq_shade_min_alike=0) == ceiling
    scarce = dict.fromkeys(range(1, 21), 300) | {1: 1000, 2: 1000, 3: 1000}
    assert bid((10_000,) * 5, pops=scarce) == ceiling, "two equals only: a scarce store gets the ceiling"
    assert bid((60_000,) * 5) == ceiling, "a field that pays more than the ceiling is not a frugal one"
    # 11.2 instruction 3: shade only if no recent closing price is above 0.55 of the limit (26,675).
    markup = make_gc().cfg.market_markup  # the price to beat: this much over the dearest recent sale
    assert bid((26_000,) * 5) == math.ceil(markup * 26_000)
    assert bid((27_000,) * 5) == ceiling
    assert bid((10_000,) * 4 + (27_000,)) == ceiling, "one dear sale among the last five is enough"
    assert bid((27_000,) + (10_000,) * 5) == 11_000, "only the last market_memory sales count"
    assert bid((27_000,) * 5, seq_shade_max_price_share=1.0) == math.ceil(markup * 27_000), "1.0 = no check"


def supply_world(tick: int = 0) -> World:
    w = World(
        P,
        playing_ticks=500,
        zones=[Zone(1, "Z1", 300, (1,)), Zone(2, "Z2", 3000, (2, 3, 4))],
        stores=[
            Store(1, "Ours", 2000, "A", 3.0),
            Store(2, "R1", 2000, "B", 3.0),
            Store(3, "R2", 2000, "B", 3.0),
            Store(4, "R3", 2000, "C", 3.0),
        ],
        suppliers=[
            Supplier(1, "Sandfire", 18, 593),
            Supplier(2, "Mirage", 19, 621),
            Supplier(3, "Lantern", 22, 724),
            Supplier(4, "Amber", 23, 700),
            Supplier(5, "Dawnfire", 24, 700),
        ],
        balances={"A": 200_000, "B": 200_000, "C": 200_000},
    )
    while w.tick < tick:
        w.step()
    return w


def test_two_credits_over_the_price_only_right_below_a_cliff_when_switched_on() -> None:
    # 10.2 step 3: 21 on Mirage (19, next is 22); +1 elsewhere, never above the next dearer supplier.
    # 11.2 instruction 1: the switch is off (0) in the settings in use.
    obs = observe(supply_world(tick=2), "A", auction=RULES, reveal_game_length=True)
    orders, _ = make_gc(cliff_queue_premium=2)._order(obs, 1, 3000, 50, 10**9, {}, {}, 0.1, 10_000)
    assert {o.supplier_id: o.price for o in orders} == {1: 19, 2: 21, 3: 23, 4: 24, 5: 25}
    usual, _ = make_gc()._order(obs, 1, 3000, 50, 10**9, {}, {}, 0.1, 10_000)
    assert {o.supplier_id: o.price for o in usual} == {1: 19, 2: 20, 3: 23, 4: 24, 5: 25}
    quiet, _ = make_gc()._order(obs, 1, 3000, 50, 10**9, {}, {}, 0.1, 0)
    assert {o.supplier_id: o.price for o in quiet} == {1: 18, 2: 19, 3: 22, 4: 23, 5: 24}, "no rush: list prices"


def test_list_price_from_tick_two_on_a_supplier_with_twice_the_room_we_need() -> None:
    # 11.2 instruction 1: room >= unpressured_free_ratio * what is still needed -> no premium.
    def first(tick: int, qty: int, **overrides: object) -> tuple[int, int, int]:
        obs = observe(supply_world(tick=tick), "A", auction=RULES, reveal_game_length=True)
        orders, _ = make_gc(**overrides)._order(obs, 1, qty, 50, 10**9, {}, {}, 0.1, 10_000)
        return orders[0].supplier_id, orders[0].qty, orders[0].price

    assert first(2, 296) == (1, 296, 18), "593 free >= 2 x 296: list price"
    assert first(2, 297) == (1, 297, 19), "593 free < 2 x 297: the usual premium"
    assert first(2, 296, unpressured_free_ratio=0) == (1, 296, 19), "0 = always the premium"
    assert first(1, 40) == (1, 40, 19), "ticks 0-1: the first rush, the usual premium"


def test_fair_share_on_the_first_two_ticks_and_all_free_capacity_from_tick_two() -> None:
    for tick, expected in ((0, 59), (1, 59), (2, 593), (40, 593)):
        obs = observe(supply_world(tick=tick), "A", auction=RULES, reveal_game_length=True)
        orders, _ = make_gc()._order(obs, 1, 1000, 5, 10**9, {}, {}, 0.1, 10_000)
        assert (orders[0].supplier_id, orders[0].qty) == (1, expected), tick


def test_a_contract_signed_near_the_end_stops_at_the_last_tick_when_switched_on() -> None:
    # 7: an order at tick t >= 451 lasts 500 - t ticks; nothing from tick 498.
    agent = make_gc(endgame_exact_duration=True)
    for tick, expected in ((100, 50), (450, 50), (451, 49), (480, 20), (497, 3), (498, None), (499, None)):
        obs = observe(supply_world(), "A", auction=RULES, reveal_game_length=True)
        obs = replace(obs, tick=tick)
        assert agent._duration(obs) == expected, tick


def test_in_use_a_late_contract_ends_one_tick_after_the_game() -> None:
    # 11.2 instruction 2: endgame_exact_duration = false keeps the baseline's T + 1 - tick.
    agent = make_gc()
    for tick, expected in ((450, 50), (451, 50), (480, 21), (497, 4), (498, 3), (499, None)):
        obs = replace(observe(supply_world(), "A", auction=RULES, reveal_game_length=True), tick=tick)
        assert agent._duration(obs) == expected, tick


def test_no_shelf_buffer_and_no_supply_margin_in_the_last_eight_ticks() -> None:
    agent = make_gc()
    for tick, drained in ((491, False), (492, True), (499, True)):
        obs = replace(observe(supply_world(), "A", auction=RULES, reveal_game_length=True), tick=tick)
        cfg = agent._tick_cfg(obs)
        assert (cfg.buffer_ticks == 0 and cfg.supply_margin == 0) is drained, tick
    hidden = replace(observe(supply_world(), "A", auction=RULES, reveal_game_length=False), tick=495)
    assert agent._tick_cfg(hidden) is agent.cfg


def test_in_a_parallel_batch_the_worth_of_a_store_uses_the_batch_occupancy_model() -> None:
    # 11.2 instruction 4: with several rounds open, _store_value counts rivals by _owner_chances.
    def worth(leaders: dict[int, str], open_ids: tuple[int, ...] = (1, 2, 3)) -> float:
        w = one_zone_batch(900, 300)
        rounds = tuple(
            round_for(w, sid, round_id=sid, high_bid=5_000 if sid in leaders else 0, leader=leaders.get(sid))
            for sid in open_ids
        )
        obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
        value = make_gc()._store_value(obs, rounds[0])
        assert value is not None
        return value

    unbid = worth({})
    led = worth({2: "A", 3: "B"})
    assert 0 < led < unbid, "zone-mates a rival leads will have an owner: fewer customers for us"
    agent, w = make_gc(), one_zone_batch(900, 300)
    rounds = tuple(round_for(w, sid, round_id=sid) for sid in (1, 2, 3))
    obs = auction_observation(w, "C", rules=RULES, open_rounds=rounds)
    chance, _ = agent._owner_chances(obs)
    mine: set[int] = set()
    added = agent._expected(obs, mine | {1}, chance) - agent._expected(obs, mine, chance)
    from spicebot.rules.formulas import max_contract_duration
    from spicebot.strategy.forecast import peak_profit_per_customer

    cost = obs.wholesale_mean * agent._overhead(obs, max_contract_duration(500, P.max_contract_duration_fraction))
    per_tick = peak_profit_per_customer(obs.params, obs.wholesale_mean, cost)
    assert abs(unbid - added * per_tick * 500) < 1e-6, "roomy shelf: nothing lost to the shelf cap"
    alone = worth({}, open_ids=(1,))
    assert alone != unbid, "one round at a time keeps the sequential model"
