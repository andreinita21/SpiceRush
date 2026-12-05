"""The adaptive strategy: each addition on crafted situations, and legality on random ones."""

from __future__ import annotations

import dataclasses
import random
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import make_settings
from sim_harness import auction_observation, round_for
from spicebot.cli import _parse_variant
from spicebot.core.model import (
    AuctionRules,
    CancelContract,
    ContractInfo,
    Observation,
    SetPrice,
    SubmitContract,
)
from spicebot.rules.engine import ACTIVE, CANCELLED, QUEUED, Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import SharedView, apply, mask_membership, observe
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.forecast import total_willing, zone_pools
from spicebot.strategy.registry import make_agent, make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy
#: Every addition switched off: the agent must then be the baseline.
OFF: dict[str, Any] = {
    "roll_contracts": False,
    "cash_aware_duration": False,
    "rating_weight": 0.0,
    "parallel_select": False,
    "learn_demand": False,
    "first_store_cover": 1.0,
    "max_reserve_share": 1.0,
    "estimate_unseen_stores": False,
    "quality_relax_share": 0.0,
    "quality_loss_decay": 1.0,
    "quality_slack_full": 1.0,
    "snipe_markup": 0.0,
    "value_bid_share": 0.0,
    "rating_within_stock": False,
    "first_store_protection": False,
    "parallel_safety_bids": False,
    "margin_aware_duration": False,
    "cap_at_rival_cash": False,
}


def adaptive(**changes: Any) -> AdaptiveAgent:
    """The shipped configuration with ``changes`` applied (pass ``**OFF`` first to isolate one switch)."""
    table = {**STRATEGY, "adaptive": {**STRATEGY["adaptive"], **changes}}
    return AdaptiveAgent(AdaptiveConfig.from_strategy(table))


def only(**switched_on: Any) -> AdaptiveAgent:
    return adaptive(**{**OFF, **switched_on})


def world(
    ticks: int = 60,
    balance: int = 100_000,
    owners: tuple[str | None, ...] = ("A", "B", None, "A"),
    params: GameParams = P,
) -> World:
    return World(
        params,
        playing_ticks=ticks,
        zones=[Zone(1, "North", 400, (1, 2)), Zone(2, "South", 300, (2, 3)), Zone(3, "East", 200, (4,))],
        stores=[
            Store(i + 1, f"S{i + 1}", cap, owner, params.initial_rating)
            for i, (cap, owner) in enumerate(zip((300, 350, 250, 200), owners, strict=True))
        ],
        suppliers=[Supplier(1, "cheap", 18, 150), Supplier(2, "mid", 20, 400), Supplier(3, "dear", 24, 900)],
        balances={"A": balance, "B": balance, "C": balance},
    )


def play(w: World, agents: dict[str, Any], n: int, *, beliefs: GameParams | None = None) -> int:
    """Run ``n`` ticks; returns how many actions the rules rejected."""
    rejected = 0
    for _ in range(n):
        if w.finished:
            break
        for team, agent in agents.items():
            obs = observe(w, team, auction=RULES, beliefs=beliefs)
            rejected += len(apply(w, team, agent.actions(obs)))
        w.step()
    return rejected


def contract(
    cid: int, store: int, qty: int, *, start: int | None, end: int, price: int = 20, duration: int = 6
) -> ContractInfo:
    return ContractInfo(
        cid, 2, store, qty, price, duration, start, end, ACTIVE if start is not None else QUEUED
    )


def at(obs: Observation, tick: int, contracts: tuple[ContractInfo, ...], **changes: Any) -> Observation:
    return dataclasses.replace(obs, tick=tick, contracts=contracts, **changes)


# ---------------------------------------------------------------- the yardstick


def test_with_every_addition_switched_off_it_plays_exactly_like_the_baseline() -> None:
    base_cfg = BaselineConfig.from_strategy(STRATEGY)
    plain, twin = world(owners=("A", "B", "C", "A")), world(owners=("A", "B", "C", "A"))
    assert play(plain, {t: BaselineAgent(base_cfg) for t in "ABC"}, 60) == 0
    assert play(twin, {t: only() for t in "ABC"}, 60) == 0
    assert {t: plain.score(t) for t in "ABC"} == {t: twin.score(t) for t in "ABC"}
    assert [s.rating for s in plain.stores.values()] == [s.rating for s in twin.stores.values()]


def test_adaptive_table_is_laid_over_the_baseline_table() -> None:
    table = {**STRATEGY, "name": "adaptive", "adaptive": {**STRATEGY["adaptive"], "min_quality": 0.25}}
    agent = make_agent_from(table)
    assert isinstance(agent, AdaptiveAgent) and agent.name == "adaptive"
    assert agent.cfg.min_quality == 0.25, "a baseline key repeated in [strategy.adaptive] wins"
    assert "must_win_share" not in STRATEGY["adaptive"], (
        "this check needs a key the adaptive table leaves alone"
    )
    assert agent.cfg.must_win_share == STRATEGY["baseline"]["must_win_share"], "the rest is inherited"
    # The two bid ceilings are repeated in [strategy.adaptive] since E34; the baseline keeps its own.
    assert agent.cfg.share_first == STRATEGY["adaptive"]["share_first"] != STRATEGY["baseline"]["share_first"]
    assert agent.cfg.share_next == STRATEGY["adaptive"]["share_next"] != STRATEGY["baseline"]["share_next"]


def test_benchmark_variants_can_switch_strategy_and_change_its_keys() -> None:
    name, table = _parse_variant("fast:name=adaptive,rating_weight=0.9,roll_contracts=false", STRATEGY)
    assert name == "fast" and table["name"] == "adaptive"
    assert table["adaptive"]["rating_weight"] == 0.9 and table["adaptive"]["roll_contracts"] is False
    assert table["baseline"] == STRATEGY["baseline"]
    _, same = _parse_variant("picky:min_quality=0.8", STRATEGY)
    assert same["name"] == STRATEGY["name"] and same[STRATEGY["name"]]["min_quality"] == 0.8


# ---------------------------------------------------------------- contract rolling


def test_rolled_contracts_cost_less_per_delivery_only_when_the_refund_allows_it() -> None:
    obs = observe(world(), "A", auction=RULES)
    rolling, plain = only(roll_contracts=True), only()
    assert plain._overhead(obs, 5) == pytest.approx(5 / 4)
    assert rolling._overhead(obs, 5) == pytest.approx((5 - 1.6) / 3)  # paid 5, refunded 2 x 80%, 3 deliveries
    assert rolling._overhead(obs, 2) == pytest.approx(2.0), "too short to roll"
    assert rolling._rolls(obs, 6) and not rolling._rolls(obs, 2) and not rolling._rolls(obs, None)
    harsh = dataclasses.replace(obs, params=dataclasses.replace(P, contract_cancel_penalty_percent=60))
    assert not rolling._rolls(harsh, 6), "a 60% penalty leaves less than the next delivery costs"
    assert not plain._rolls(obs, 6)


def test_rolling_stops_before_the_contract_budget_of_the_game_runs_out() -> None:
    obs = observe(world(), "A", auction=RULES)
    agent = only(roll_contracts=True, contract_budget=100, roll_budget_share=0.6)
    assert agent._rolls(obs, 6)
    agent._contracts_signed = 59
    assert agent._rolls(obs, 6)
    agent._contracts_signed = 60
    assert not agent._rolls(obs, 6), "the remaining 40 contracts are for plain supply"
    # Counted from the contracts the strategy really asks for, and forgotten with a new game.
    fresh = only(roll_contracts=True)
    w = world(ticks=30)
    play(w, {"A": fresh}, 30)
    assert fresh._contracts_signed == sum(1 for c in w.contracts.values() if c.team == "A") > 10
    fresh.actions(observe(world(), "A", auction=RULES))
    assert 0 < fresh._contracts_signed < 10, "tick 0 of a new game"


def test_replacement_is_ordered_two_ticks_before_the_end() -> None:
    obs = observe(world(), "A", auction=RULES)
    ending_soon = contract(1, 1, 120, start=5, end=12)
    for agent, counted in ((only(roll_contracts=True), 0), (only(), 120)):
        assert agent._pipeline(at(obs, 10, (ending_soon,)), [ending_soon]) == counted
    later = contract(2, 1, 120, start=5, end=13)
    assert only(roll_contracts=True)._pipeline(at(obs, 10, (later,)), [later]) == 120


def test_old_contract_is_ended_only_once_its_replacement_delivers() -> None:
    obs = observe(world(), "A", auction=RULES)
    agent = only(roll_contracts=True)
    old = contract(1, 1, 150, start=5, end=11)
    waiting = at(obs, 10, (old, contract(2, 1, 150, start=None, end=16)))
    assert agent._retire(waiting, set()) == [], "the replacement is still queued: keep selling"
    delivering = at(obs, 10, (old, contract(2, 1, 150, start=10, end=16)))
    assert agent._retire(delivering, set()) == [1]
    assert agent._retire(delivering, {1}) == [], "already being cancelled for another reason"
    assert only()._retire(delivering, set()) == []
    # With the exact game length known, the contract that covers the last tick is left alone.
    last = at(obs, 59, (contract(1, 1, 150, start=54, end=60), contract(2, 1, 150, start=59, end=65)))
    assert agent._retire(last, set()) == []


def test_rolling_ends_contracts_one_tick_early_and_earns_more() -> None:
    def game(agent: AdaptiveAgent) -> tuple[World, list[tuple[int, int]]]:
        w = world(ticks=50)
        ended_early: list[tuple[int, int]] = []
        while not w.finished:
            before = {c.id for c in w.contracts.values() if c.team == "A" and c.status == ACTIVE}
            assert apply(w, "A", agent.actions(observe(w, "A", auction=RULES))) == []
            for c in w.contracts.values():
                if c.id in before and c.status == CANCELLED:
                    ended_early.append((c.end_tick - w.tick, c.duration))
            w.step()
        return w, ended_early

    rolled, early = game(only(roll_contracts=True))
    plain, never = game(only())
    assert never == []
    one_tick_early = sum(gap == 1 for gap, _ in early)
    assert one_tick_early >= 10 and one_tick_early >= 0.9 * len(early), "rolled one tick before the end"
    assert rolled.score("A") > plain.score("A") * 1.05
    assert rolled.revenue["A"] >= plain.revenue["A"] * 0.98, "no sale was traded for a refund"


# ---------------------------------------------------------------- contract length


def test_short_of_cash_it_signs_shorter_contracts_for_the_full_quantity() -> None:
    obs = observe(world(), "A", auction=RULES)
    careful, plain = only(cash_aware_duration=True), only()
    assert plain._duration(obs, 300, 20_000) == 6
    assert careful._duration(obs, 300, 20_000) == 3  # 20,000 // (300 units x 19 credits) = 3 ticks
    assert careful._duration(obs, 300, 100_000) == 6, "enough cash: the longest contract is cheapest"
    assert careful._duration(obs, 300, 500) == careful.cfg.min_duration, "never below the minimum"
    poor_plain, poor_careful = world(balance=12_000), world(balance=12_000)
    play(poor_plain, {"A": only()}, 6)
    play(poor_careful, {"A": only(cash_aware_duration=True)}, 6)
    assert poor_careful.revenue["A"] > poor_plain.revenue["A"]


# ---------------------------------------------------------------- learning demand


@pytest.mark.parametrize(("per_customer", "k"), [(1.5, 1.84), (0.9, 2.4), (2.2, 4.0)])
def test_wrong_beliefs_about_demand_are_replaced_by_what_sales_show(per_customer: float, k: float) -> None:
    truth = dataclasses.replace(P, demand_per_customer=per_customer, demand_elasticity_k=k)
    w = world(ticks=40, params=truth)
    agent = only(learn_demand=True)
    assert play(w, {"A": agent}, 40, beliefs=P) == 0
    assert agent._demand is not None and agent._demand.identified
    learned_per_customer, reservation = agent._demand.estimate()
    assert reservation / w.wholesale_mean == pytest.approx(k, rel=0.05)
    assert learned_per_customer == pytest.approx(per_customer, rel=0.05)
    # Nearly as good as a bot that was told the true parameters from the start.
    informed = world(ticks=40, params=truth)
    play(informed, {"A": only()}, 40)
    assert w.score("A") - 100_000 > 0.9 * (informed.score("A") - 100_000) > 0


def test_without_learning_a_lower_reservation_price_means_no_sales_at_all() -> None:
    """The failure this addition removes (docs/EXPERIMENTS.md, E12)."""
    truth = dataclasses.replace(P, demand_elasticity_k=1.84)
    w = world(ticks=40, params=truth)
    play(w, {"A": only()}, 40, beliefs=P)
    assert w.revenue["A"] == 0 and w.score("A") < 100_000


def test_first_prices_are_cautious_and_differ_between_stores() -> None:
    w = world(ticks=40)
    agent = only(learn_demand=True)
    first: dict[int, int] = {}
    for _ in range(6):
        actions = list(agent.actions(observe(w, "A", auction=RULES, beliefs=P)))
        for a in actions:
            if isinstance(a, SetPrice) and a.price < 100 and a.store_id not in first:
                first[a.store_id] = a.price
        apply(w, "A", actions)
        w.step()
    believed_best = only()._price_plan(observe(world(), "A", auction=RULES), 4, [300], None, 24.0)
    assert believed_best is not None
    assert len(first) == 2
    # One store sells even if customers accept far less than believed; the other tests the belief.
    assert min(first.values()) < believed_best[0] <= max(first.values())


def test_learning_costs_little_when_the_beliefs_were_right() -> None:
    learner, trusting = world(ticks=50), world(ticks=50)
    play(learner, {"A": only(learn_demand=True)}, 50)
    play(trusting, {"A": only()}, 50)
    assert learner.score("A") > 100_000 + 0.97 * (trusting.score("A") - 100_000)


def test_sales_are_read_against_the_stock_that_really_arrives() -> None:
    """A contract cancelled in the same decision no longer delivers; counting it would overstate
    sales and bend the measured demand curve (found while tracing E12)."""
    obs = at(
        observe(world(), "A", auction=RULES),
        10,
        (contract(1, 1, 60, start=5, end=20), contract(2, 1, 40, start=5, end=20)),
    )
    agent = only(learn_demand=True)
    agent._memo[1] = agent._memo.get(1) or _memo_for(agent, obs, stock=100)
    agent._settle_memos(obs, [CancelContract(2)])
    assert agent._memo[1].stock == 60
    agent._settle_memos(obs, [SetPrice(1, 40)])
    assert agent._memo[1].stock == 60, "nothing cancelled: nothing to correct"


def _memo_for(agent: AdaptiveAgent, obs: Observation, *, stock: int) -> Any:
    pools = zone_pools(obs, 1) or []
    agent._demand = None  # not exploring: the plan is the plain one
    agent._price_plan(obs, 1, pools, stock, 24.0)
    return agent._memo[1]


# ---------------------------------------------------------------- pricing for rating


def test_price_for_rating_only_where_there_is_a_competitor_and_time_left() -> None:
    w = world(ticks=300)
    obs = observe(w, "A", auction=RULES)
    eager, plain = only(rating_weight=1.0), only()
    alone, shared = zone_pools(obs, 4), zone_pools(obs, 1)
    assert alone is not None and shared is not None
    assert eager._price_plan(obs, 4, alone, 200, 21.0) == plain._price_plan(obs, 4, alone, 200, 21.0)
    low, usual = eager._price_plan(obs, 1, shared, 300, 21.0), plain._price_plan(obs, 1, shared, 300, 21.0)
    assert low is not None and usual is not None and low[0] < usual[0], "share is worth a lower price"
    assert low[0] >= 21.0 * (1 + eager.cfg.min_margin), "never below cost plus the minimum margin"
    last_tick = dataclasses.replace(obs, tick=299)
    assert eager._price_plan(last_tick, 1, shared, 300, 21.0) == usual, (
        "no future: no reason to give up profit"
    )
    capped = dataclasses.replace(
        obs, stores={**obs.stores, 1: dataclasses.replace(obs.stores[1], rating=P.max_rating)}
    )
    top = eager._price_plan(capped, 1, zone_pools(capped, 1) or [], 300, 21.0)
    assert top == plain._price_plan(capped, 1, zone_pools(capped, 1) or [], 300, 21.0)


def test_weight_and_horizon_both_move_the_price() -> None:
    def price(weight: float, ticks: int) -> int:
        obs = observe(world(ticks=ticks), "A", auction=RULES)
        plan = only(rating_weight=weight)._price_plan(obs, 1, zone_pools(obs, 1) or [], 300, 21.0)
        assert plan is not None
        return plan[0]

    assert price(1.0, 600) <= price(1.0, 150) <= price(1.0, 30) <= price(0.0, 600)
    assert price(1.0, 600) < price(0.25, 600) <= price(0.0, 600)


def test_a_price_lowered_for_rating_stays_at_or_above_the_one_that_empties_the_shelf() -> None:
    """Found in the held-out evaluation (E24): short of cash, the bot priced near cost for rating,
    sold out every tick, was punished for the customers it turned away and ended with nothing."""
    for ticks in (600, 5000):
        obs = observe(world(ticks=ticks), "A", auction=RULES)
        for store_id in (1, 2):
            pools = zone_pools(obs, store_id) or []

            def willing(price: int, pools: list[int] = pools, obs: Observation = obs) -> int:
                return total_willing(pools, price, obs.params, obs.wholesale_mean)

            clearing = AdaptiveAgent._clearing_price(obs, pools, 80, 1, 200)
            assert willing(clearing) <= 80 < willing(clearing - 1), "the lowest price that does not sell out"
            for stock in (20, 40, 80, 120, 200, 400):
                guarded_agent = only(rating_weight=1.0, rating_within_stock=True)
                plain = BaselineAgent._price_plan(guarded_agent, obs, store_id, pools, stock, 21.0)
                guarded = guarded_agent._price_plan(obs, store_id, pools, stock, 21.0)
                eager = only(rating_weight=1.0)._price_plan(obs, store_id, pools, stock, 21.0)
                assert plain is not None and guarded is not None and eager is not None
                assert eager[0] <= guarded[0] <= plain[0], "the guard only ever raises a discounted price"
                # Never asks for more than the shelf holds, unless the plain profit price already does.
                assert willing(guarded[0]) <= max(stock, willing(plain[0]))


@pytest.mark.parametrize("rival_price", [30, 38, 46])
def test_rivals_price_is_read_from_how_our_rating_moves(rival_price: int) -> None:
    w = world(ticks=200)
    w.stores[2].price, w.stores[2].stock = rival_price, 10**7  # team B sells steadily at one price
    agent = only(rating_weight=0.3)
    play(w, {"A": agent}, 15)
    assert agent._rival_price[1] == pytest.approx(rival_price, abs=2.0)
    assert 4 not in agent._rival_price, "a store without competitors has nothing to read"


def test_contract_length_weighs_what_a_unit_costs_against_how_many_units_cash_can_buy() -> None:
    obs = observe(world(ticks=300), "A", auction=RULES)  # contracts of up to 30 ticks
    by_cash = only(cash_aware_duration=True)
    by_margin = only(cash_aware_duration=True, margin_aware_duration=True)
    # Customers pay up to three times the wholesale price: nothing changes.
    for units, budget in ((100, 100_000), (300, 30_000), (500, 20_000)):
        assert by_margin._duration(obs, units, budget) == by_cash._duration(obs, units, budget)
    # They pay at most 37% above it (E24): a three-tick contract, which delivers twice, costs more
    # per unit than anybody pays, however many units it buys.
    thin = dataclasses.replace(obs, params=dataclasses.replace(P, demand_elasticity_k=1.37))
    reservation = 1.37 * thin.wholesale_mean
    price = min(s.price for s in thin.suppliers.values()) + by_cash.cfg.queue_premium
    short, chosen = by_cash._duration(thin, 300, 20_000), by_margin._duration(thin, 300, 20_000)
    assert short == 3 and price * by_cash._overhead(thin, short) > reservation
    assert chosen is not None and chosen > short and price * by_margin._overhead(thin, chosen) < reservation
    # If nothing pays, the cheapest goods (the longest contract) keep the shelf and the learning going.
    hopeless = dataclasses.replace(obs, params=dataclasses.replace(P, demand_elasticity_k=0.5))
    assert by_margin._duration(hopeless, 300, 20_000) == 30


# ---------------------------------------------------------------- auction


def unsold(**kwargs: Any) -> World:
    return world(owners=(None, None, None, None), **kwargs)


def test_with_enough_stores_for_everyone_it_bids_like_the_baseline() -> None:
    w = unsold()
    obs = auction_observation(w, "C", rules=RULES)
    rnd = round_for(w, 1, high_bid=700, leader="B")
    careful, plain = only(first_store_cover=2.0, loss_escalation=0.34), only()
    assert careful._first_store_pressure(obs) == (0.0, 0.0)
    assert careful.auction_bid(obs, rnd, final=True) == plain.auction_bid(obs, rnd, final=True) is not None
    assert careful.auction_bid(obs, rnd, final=False) is None


def test_fewer_stores_than_teams_without_one_and_a_lost_bid_mean_bidding_everything() -> None:
    w = unsold()
    agent = only(first_store_cover=2.0, loss_escalation=0.34)
    # Two rounds left for three teams without a store: somebody will end with none.
    obs = auction_observation(w, "C", rules=RULES, rounds_closed=2, auctioned=(3, 4))
    assert agent._first_store_pressure(obs) == (1.0, 0.0)
    kept = min(agent._reserve(obs, 1), int(agent.cfg.last_resort_reserve_share * obs.balance))
    assert 0 < kept <= 0.1 * obs.balance, "only the cash that sales can grow back from is held back"
    ceiling = obs.balance - kept
    first = agent.auction_bid(obs, round_for(w, 1, high_bid=20_000, leader="B"), final=True)
    assert first == 20_000 + round(ceiling * agent.cfg.raise_fraction), "prepared to pay all, bids just above"
    # That bid lost: store 1 went to B. From now on the bid is the whole ceiling.
    w.stores[1].owner = "B"
    after = auction_observation(w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 3, 4))
    everything = agent.auction_bid(after, round_for(w, 2, high_bid=5, leader="A"), final=True)
    assert everything == ceiling, "after a lost bid: all but the last-resort reserve"
    assert agent._lost_bids == 1 and agent._first_store_pressure(after) == (1.0, 1.0)


def eight_teams(stores: int = 6) -> World:
    """Eight teams and fewer stores than that, every store alone in a zone of a thousand customers
    (large enough for the working-capital reserve to matter)."""
    return World(
        P,
        playing_ticks=60,
        zones=[Zone(i, f"Z{i}", 1000, (i,)) for i in range(1, stores + 1)],
        stores=[Store(i, f"S{i}", 1000, None, P.initial_rating) for i in range(1, stores + 1)],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances=dict.fromkeys("ABCDEFGH", 100_000),
    )


def test_early_in_a_crowded_auction_the_usual_limits_stand() -> None:
    """Six stores for eight teams: two will be left out. But rivals who pay more take a store each
    and are gone, and four rounds are still to come beyond those two teams."""
    w = eight_teams()
    obs = auction_observation(w, "C", rules=RULES, closing_bids=())
    protected, plain = only(first_store_protection=True), only()
    assert protected._left_out(obs) == 2 and not protected._last_rounds(obs)
    assert protected._first_store_pressure(obs) == (0.0, 0.0)
    rnd = round_for(w, 1, high_bid=20_000, leader="B")
    assert protected.auction_bid(obs, rnd, final=True) == plain.auction_bid(obs, rnd, final=True) is not None


def late(agent: AdaptiveAgent, price: int, *, closed: int = 2) -> tuple[World, Observation]:
    """Eight teams, six stores, ``closed`` of them sold to rivals at ``price``. Two teams will be
    left out, so few rounds are still to come beyond them."""
    w = eight_teams()
    for store_id, owner in zip(range(1, closed + 1), "ABDEFG", strict=False):
        w.stores[store_id].owner = owner
    obs = auction_observation(
        w,
        "C",
        rules=RULES,
        rounds_closed=closed,
        auctioned=tuple(range(1, closed + 1)),
        closing_bids=(price,) * closed,
    )
    return w, obs


def test_while_stores_sell_for_what_we_can_pay_patience_lasts_until_the_last_rounds() -> None:
    agent, plain = only(first_store_protection=True), only()
    w, obs = late(agent, 30_000)  # four rounds to come, two teams to be left out, prices we can pay
    assert not agent._last_rounds(obs), "rivals who pay more are served and gone; prices may fall"
    rnd = round_for(w, 3, high_bid=5, leader="A")
    assert agent.auction_bid(obs, rnd, final=True) == plain.auction_bid(obs, rnd, final=True)
    # In the last rounds of the auction the bid follows what stores sell for, with a margin.
    closing = only(first_store_protection=True)
    w2, end = late(closing, 30_000, closed=4)
    assert closing._last_rounds(end) and closing._first_store_pressure(end) == (1.0, 1.0)
    bid = closing.auction_bid(end, round_for(w2, 5, high_bid=5, leader="A"), final=True)
    assert bid == int(closing.cfg.urgent_markup * 30_000), "above the going price, not all we have"
    assert closing.auction_bid(end, round_for(w2, 5, high_bid=5, leader="A"), final=False) is None


def test_when_rivals_pay_more_than_every_reserve_allows_the_reserves_go_and_the_bid_goes_out_early() -> None:
    agent = only(first_store_protection=True)
    w, obs = late(agent, 95_000)  # stores go for 95% of the budget; four are left for six teams
    kept = min(agent._reserve(obs, 1), int(agent.cfg.last_resort_reserve_share * obs.balance))
    seed = int(agent.cfg.bootstrap_reserve_share * obs.balance)
    assert 0 < seed < kept and agent._left_out(obs) == 2
    assert agent._spend_limit(obs) == obs.balance - kept and agent._last_rounds(obs), "no price we can pay"
    # More rounds are left than teams to be left out: all we meant to spend, at the final call. A
    # round may still close below it, once the rivals who pay that much have been served.
    assert agent.auction_bid(obs, round_for(w, 3), final=False) is None
    assert agent.auction_bid(obs, round_for(w, 3), final=True) == obs.balance - kept
    # Two rounds left and two teams to be left out: the reserves go, as the round opens.
    last = only(first_store_protection=True)
    w2, end = late(last, 95_000, closed=4)
    assert last._left_out(end) == 2
    assert last.auction_bid(end, round_for(w2, 5), final=False) == end.balance - seed
    assert last.auction_bid(end, round_for(w2, 5), final=True) == end.balance - seed
    # Even that has been beaten: everything. A store with no cash still beats a round without one.
    all_in = only(first_store_protection=True)
    w3, beaten = late(all_in, 99_000, closed=4)
    assert all_in.auction_bid(beaten, round_for(w3, 5), final=False) == beaten.balance
    held = only(first_store_protection=True, first_store_all_in=False)
    assert held.auction_bid(beaten, round_for(w3, 5), final=False) == beaten.balance - seed
    # With a store in hand none of this applies.
    w2.stores[5].owner = "C"
    owner = auction_observation(
        w2, "C", rules=RULES, rounds_closed=5, auctioned=(1, 2, 3, 4, 5), closing_bids=(95_000,) * 5
    )
    assert last._first_store_pressure(owner) == (0.0, 0.0)


def test_at_the_very_end_the_bid_carries_a_margin_and_on_the_last_round_the_reserves_go() -> None:
    w = unsold()  # four stores, three teams
    # Two rounds left (stores 3 and 4 found no buyer): a margin above what the last store sold for.
    cheap = auction_observation(
        w, "C", rules=RULES, rounds_closed=2, auctioned=(3, 4), closing_bids=(0, 20_000)
    )
    calm = only(first_store_protection=True)
    assert calm._last_rounds(cheap) and not only()._last_rounds(cheap)
    bid = calm.auction_bid(cheap, round_for(w, 1, high_bid=500, leader="B"), final=True)
    assert bid == int(calm.cfg.urgent_markup * 20_000)
    # One round left for two teams, and the last store went for 95% of the budget.
    w.stores[1].owner = "B"
    dear = auction_observation(
        w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 3, 4), closing_bids=(0, 0, 95_000)
    )
    agent = only(first_store_protection=True)
    seed = int(agent.cfg.bootstrap_reserve_share * dear.balance)
    assert agent._left_out(dear) == 1
    assert agent.auction_bid(dear, round_for(w, 2), final=False) == dear.balance - seed


def test_with_rounds_open_together_and_no_store_yet_a_second_round_gets_a_small_bid_as_a_safety_net() -> None:
    w = unsold()
    one_each = dataclasses.replace(RULES, max_stores_per_team=1)
    east, north = round_for(w, 4, round_id=1), round_for(w, 1, round_id=2)
    # The last two stores of the auction, both open now: whoever loses here ends without a store.
    obs = auction_observation(
        w, "C", rules=one_each, rounds_closed=2, auctioned=(2, 3), open_rounds=(east, north)
    )
    careful, single = only(parallel_select=True, parallel_safety_bids=True), only(parallel_select=True)
    assert careful._first_store_at_risk(obs)
    early = {r.store_id: careful.auction_bid(obs, r, final=False) for r in (east, north)}
    assert early[4] is not None and early[1] is None, "the second choice, early; the best keeps the last word"
    decisive = careful.auction_bid(obs, north, final=True)
    assert decisive is not None and early[4] < decisive / 10, "small: it is there to catch an unwanted store"
    assert all(single.auction_bid(obs, r, final=False) is None for r in (east, north)), "one slot, one bid"
    # Leading the safety round is not owning a store: the decisive bid still goes to the best one.
    leading = (round_for(w, 4, round_id=1, high_bid=early[4], leader="C"), north)
    held = auction_observation(w, "C", rules=one_each, rounds_closed=2, auctioned=(2, 3), open_rounds=leading)
    assert careful.auction_bid(held, north, final=True) is not None
    assert single.auction_bid(held, north, final=True) is None


def test_the_price_to_win_follows_recent_sales_more_closely_as_the_rounds_run_out() -> None:
    agent = only(first_store_protection=True)
    w = small_economy(stores=12)
    sales = (10_000, 20_000, 30_000, 40_000, 50_000)

    def price(rounds_left: int) -> int:
        closed = 12 - rounds_left
        obs = auction_observation(
            w,
            "C",
            rules=RULES,
            rounds_closed=closed,
            auctioned=tuple(range(1, closed + 1)),
            closing_bids=sales,
        )
        return agent._price_to_win(obs)

    assert price(1) == 50_000, "the last chance: the highest price seen"
    assert price(12) < price(3) < price(1), "many chances left: a middling price is enough"
    assert [price(n) for n in range(1, 8)] == sorted((price(n) for n in range(1, 8)), reverse=True)
    quiet = auction_observation(
        w, "C", rules=RULES, rounds_closed=3, auctioned=(1, 2, 3), closing_bids=(0, 0, 0)
    )
    assert agent._price_to_win(quiet) == 0, "rounds that closed without a bid say nothing"


def test_no_bid_goes_above_what_the_richest_rival_with_room_for_a_store_can_pay() -> None:
    """Found in E25: the last team without a store paid 88% of its budget for the last store,
    while no rival had half of that left."""
    w = unsold()  # three teams, four stores, two each
    w.stores[3].owner, w.stores[4].owner = "A", "B"
    w.balance["A"], w.balance["B"] = 30_000, 12_000  # what they have left after paying
    obs = auction_observation(
        w, "C", rules=RULES, rounds_closed=2, auctioned=(3, 4), closing_bids=(70_000, 88_000)
    )
    capped = only(first_store_protection=True, cap_at_rival_cash=True)
    free = only(first_store_protection=True)
    rnd = round_for(w, 1, high_bid=500, leader="B")
    assert capped._rivals_can_pay(obs) == 30_000 and free._rivals_can_pay(obs) is None
    dear = free.auction_bid(obs, rnd, final=True)
    assert dear is not None and dear > 80_000, "what stores sold for while rivals still had money"
    assert capped.auction_bid(obs, rnd, final=True) == 30_001, "nobody can answer that"
    # A rival with no room for another store cannot bid at all.
    one_each = dataclasses.replace(RULES, max_stores_per_team=1)
    alone = auction_observation(
        w, "C", rules=one_each, rounds_closed=2, auctioned=(3, 4), closing_bids=(88_000,)
    )
    assert capped._rivals_can_pay(alone) == 0
    assert capped.auction_bid(alone, round_for(w, 1), final=True) == one_each.min_bid


def test_standings_that_are_partial_stale_or_without_our_cash_never_lower_a_bid() -> None:
    w = unsold()
    w.stores[3].owner, w.balance["A"] = "A", 30_000
    obs = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(3,))
    agent = only(cap_at_rival_cash=True)
    assert agent._rivals_can_pay(obs) == 100_000  # B still has everything
    without_us = dataclasses.replace(obs, standings=tuple(s for s in obs.standings if s.team != "C"))
    partial = dataclasses.replace(obs, standings=obs.standings[:1])
    stale = dataclasses.replace(obs, balance=obs.balance - 5_000)  # the list shows cash we no longer have
    empty = dataclasses.replace(obs, standings=())
    zeros = dataclasses.replace(
        obs, standings=tuple(dataclasses.replace(s, balance=0) for s in obs.standings)
    )
    for unreliable in (without_us, partial, stale, empty, zeros):
        assert agent._rivals_can_pay(unreliable) is None
        assert agent._within_rival_cash(unreliable, 40_000) == 40_000


def test_lost_bids_only_count_when_stores_are_short_and_a_won_bid_never_counts() -> None:
    w = unsold()
    agent = only(first_store_cover=2.0, loss_escalation=0.5)
    obs = auction_observation(w, "C", rules=RULES)  # 4 stores, 3 teams without one: cover 1.33
    assert agent.auction_bid(obs, round_for(w, 1), final=True) is not None
    w.stores[1].owner = "B"
    lost = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(1,))
    ceiling, push = agent._first_store_pressure(lost)  # 3 stores for 2 teams: cover 1.5, half short
    agent._count_lost_bids(lost)
    assert agent._lost_bids == 1 and (ceiling, push) == (0.0, 0.0)
    assert agent._first_store_pressure(lost) == pytest.approx((0.25, 0.25))  # shortage 0.5 x one loss 0.5

    winner = only(first_store_cover=2.0, loss_escalation=0.5)
    w2 = unsold()
    assert winner.auction_bid(auction_observation(w2, "C", rules=RULES), round_for(w2, 1), final=True)
    w2.stores[1].owner = "C"
    won = auction_observation(w2, "C", rules=RULES, rounds_closed=1, auctioned=(1,))
    winner._count_lost_bids(won)
    assert winner._lost_bids == 0 and winner._first_store_pressure(won) == (0.0, 0.0)


def test_with_several_rounds_open_the_decisive_bid_goes_to_the_best_store() -> None:
    w = unsold()
    east, north = round_for(w, 4, round_id=1), round_for(w, 1, round_id=2)
    # Store 2, the only neighbour of store 1 in North, was offered earlier and nobody took it.
    obs = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(2,), open_rounds=(east, north))
    agent = only(parallel_select=True)
    bids = {r.store_id: agent.auction_bid(obs, r, final=True) for r in (east, north)}
    assert sum(b is not None for b in bids.values()) == 1, "one bid fits before the deadline"
    assert bids[1] is not None, "North's 400 customers, now without a competitor, beat East's 200"
    # Earlier in the round the second choice gets a bid, so both stores can be won.
    early = {r.store_id: agent.auction_bid(obs, r, final=False) for r in (east, north)}
    assert early[4] is not None and early[1] is None


def test_a_neighbour_with_a_visible_bidder_counts_as_a_competitor() -> None:
    w = unsold()
    agent = only(parallel_select=True)
    one_each = dataclasses.replace(RULES, max_stores_per_team=1)  # two rivals cannot take all three others
    quiet = (round_for(w, 1, round_id=1), round_for(w, 2, round_id=2))
    contested = (round_for(w, 1, round_id=1), round_for(w, 2, round_id=2, high_bid=900, leader="B"))
    calm = agent._appeal(auction_observation(w, "C", rules=one_each, open_rounds=quiet), ("North",), 1)
    tense = agent._appeal(auction_observation(w, "C", rules=one_each, open_rounds=contested), ("North",), 1)
    assert tense == pytest.approx(200.0) and calm == pytest.approx(400 / (1 + 2 / 3))


def test_rounds_won_by_rivals_in_the_last_moments_set_the_price_to_beat() -> None:
    agent = only(snipe_markup=1.2, snipe_memory=2, snipe_quality_band=0.15)
    w = World(  # enough stores still to come that no bid is a last-chance bid
        P,
        playing_ticks=60,
        zones=[Zone(1, "North", 4000, tuple(range(1, 13)))],
        stores=[Store(i, f"S{i}", 300, None, 3.0) for i in range(1, 13)],
        suppliers=[Supplier(1, "mid", 20, 9000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )

    def after(closed: dict[int, int], owners: dict[int, str]) -> Observation:
        for sid, owner in owners.items():
            w.stores[sid].owner = owner
        obs = auction_observation(w, "C", rules=RULES, rounds_closed=len(closed), auctioned=tuple(closed))
        return dataclasses.replace(obs, closing_prices=closed, closing_bids=tuple(closed.values()))

    first = agent.auction_bid(after({}, {}), round_for(w, 1), final=True)
    assert first is not None and first < 1_000, "nothing seen yet: a small step over the visible bid"
    # Store 1 was visible at 0 and closed at 5,000 for somebody else: a last-moment win.
    second = agent.auction_bid(
        after({1: 5_000}, {1: "B"}), round_for(w, 2, high_bid=700, leader="B"), final=True
    )
    assert [price for _, price in agent._sniped] == [5_000]
    assert second == 6_000, "aim 20% above what such a win cost"
    # Store 2 closed at the 700 that everybody could see: not a last-moment win, nothing learned.
    third = agent.auction_bid(after({1: 5_000, 2: 700}, {2: "B"}), round_for(w, 3), final=True)
    assert [price for _, price in agent._sniped] == [5_000] and third == 6_000
    # We win store 3 with our own last-moment bid: that is not a rival's price.
    agent.auction_bid(after({1: 5_000, 2: 700, 3: 6_000}, {3: "C"}), round_for(w, 4), final=True)
    assert [price for _, price in agent._sniped] == [5_000]
    # What a much better or much worse store went for says little about this one.
    agent._sniped = [(0.2, 40_000)]
    assert (
        agent._sealed_target(after({1: 5_000, 2: 700, 3: 6_000}, {}), round_for(w, 5, high_bid=40), 10) == 50
    )
    assert only()._sealed_target(after({}, {}), round_for(w, 4, high_bid=40), 10) == 50, "switched off"
    # A new auction starts from nothing.
    for store in w.stores.values():
        store.owner = None
    agent.auction_bid(after({}, {}), round_for(w, 1), final=True)
    assert agent._sniped == [] and agent._lost_bids == 0


def test_the_quality_threshold_falls_as_the_rounds_run_out() -> None:
    w = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "North", 4000, tuple(range(1, 21)))],
        stores=[Store(i, f"S{i}", 300, None, 3.0) for i in range(1, 21)],
        suppliers=[Supplier(1, "mid", 20, 9000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )
    picky, relaxed = only(min_quality=0.8), only(min_quality=0.8, quality_relax_share=0.25)

    def threshold(agent: AdaptiveAgent, closed: int, owned: int = 1) -> float:
        obs = auction_observation(w, "C", rules=RULES, rounds_closed=closed, open_rounds=(round_for(w, 20),))
        return agent._min_quality(obs, owned)

    assert threshold(picky, 0) == threshold(picky, 19) == 0.8, "switched off: never relaxed"
    assert threshold(relaxed, 0) == 0.8, "19 rounds still to come: as picky as configured"
    # The window is a quarter of 20 stores = 5 rounds; inside it the threshold falls in step.
    assert threshold(relaxed, 14) == pytest.approx(0.8)  # 5 to come after this one
    assert threshold(relaxed, 16) == pytest.approx(0.8 * 3 / 5)
    assert threshold(relaxed, 19) == 0.0, "the last round: any store beats an empty slot"
    # With two slots still empty one more round is spoken for.
    assert threshold(relaxed, 16, owned=0) == pytest.approx(0.8 * 2 / 5)
    # Stores still to come against slots still wanted: 19 rounds for 2 rivals x 2 slots + our 1.
    by_supply = only(min_quality=0.8, quality_slack_full=1.5)
    assert threshold(by_supply, 0) == 0.8, "19 stores for 5 slots: plenty to wait for"
    assert threshold(by_supply, 13) == pytest.approx(0.8 * (6 / 5 - 1) / 0.5)  # 6 stores for 5 slots
    assert threshold(by_supply, 14) == 0.0, "5 stores for 5 slots: a skipped store is somebody else's"
    # Losing decisive bids means others want the same stores: less picky from then on.
    contested = only(min_quality=0.8, quality_loss_decay=0.5)
    assert threshold(contested, 0) == 0.8
    contested._lost_bids = 2
    assert threshold(contested, 0) == pytest.approx(0.2)


def test_wide_price_ranges_are_searched_coarse_to_fine_without_missing_the_optimum() -> None:
    from spicebot.strategy.adaptive import _coarse_to_fine

    calls: list[int] = []

    def bowl(x: int) -> float:
        calls.append(x)
        return (x - 3_217) ** 2

    assert _coarse_to_fine(range(1, 5_001), bowl) == 3_217
    assert len(calls) < 300, "a few hundred evaluations instead of five thousand"
    calls.clear()
    assert _coarse_to_fine(range(20, 70), bowl) == 69 and len(calls) == 50, "small ranges: every candidate"
    # Where goods are dear the rating-aware price is still at least as good as the plain one.
    dear = World(
        P,
        playing_ticks=300,
        zones=[Zone(1, "North", 4000, (1, 2))],
        stores=[Store(1, "S1", 9000, "A", 3.0), Store(2, "S2", 9000, "B", 3.0)],
        suppliers=[Supplier(1, "dear", 400, 90_000)],
        balances={"A": 10**7, "B": 10**7, "C": 10**7},
    )
    obs = observe(dear, "A", auction=RULES)
    pools = zone_pools(obs, 1) or []
    eager, plain = only(rating_weight=1.0), only()
    low, usual = eager._price_plan(obs, 1, pools, None, 480.0), plain._price_plan(obs, 1, pools, None, 480.0)
    assert low is not None and usual is not None and 480 * 1.05 <= low[0] < usual[0]


# ---------------------------------------------------------------- map without geometry


def blind(obs: Observation, seen: tuple[int, ...]) -> Observation:
    """The observation a server without map geometry allows: only ``seen`` stores are placed."""
    view = mask_membership(SharedView(obs.stores, obs.zones, obs.suppliers, obs.standings), seen)
    return dataclasses.replace(obs, stores=view.stores, zones=view.zones)


def test_neighbours_that_have_not_come_up_yet_are_expected_not_forgotten() -> None:
    w = unsold()
    full = auction_observation(w, "C", rules=RULES, open_rounds=(round_for(w, 1),))
    obs = blind(full, seen=(1,))
    careful, naive = only(estimate_unseen_stores=True, unseen_store_threshold=0.5), only()
    # One store placed (in North), three still unknown, 4 stores over 3 zones = 1.33 per zone.
    unseen = careful._unseen_neighbours(obs)
    north, south, east = (
        next(z.id for z in obs.zones.values() if z.name == n) for n in ("North", "South", "East")
    )
    assert sum(unseen.values()) == pytest.approx(3.0), "every unplaced store is expected somewhere"
    assert unseen[north] == pytest.approx(1 / 3) and unseen[south] == unseen[east] == pytest.approx(4 / 3)
    assert naive._appeal(obs, ("North",), 1) == pytest.approx(400.0), "looks alone in its zone"
    assert careful._appeal(obs, ("North",), 1) == pytest.approx(400 / (1 + 1 / 3))
    assert naive._unseen_neighbours(obs) == {} and careful._unseen_neighbours(full) == {}


def test_a_store_is_also_compared_with_stores_that_may_still_come_up() -> None:
    w = unsold()
    east_round = round_for(w, 4)
    obs = blind(auction_observation(w, "C", rules=RULES, open_rounds=(east_round,)), seen=(4,))
    careful, naive = only(estimate_unseen_stores=True, unseen_store_threshold=0.5), only()
    assert naive._quality(obs, east_round) == 1.0, "nothing known to compare it with"
    # East has 200 people; North (400) is still expected to get stores: this one is not the best.
    assert careful._quality(obs, east_round) < 0.75
    north_round = round_for(w, 1)
    obs = blind(auction_observation(w, "C", rules=RULES, open_rounds=(north_round,)), seen=(1,))
    assert careful._quality(obs, north_round) == 1.0


# ---------------------------------------------------------------- always legal


@given(st.integers(0, 10_000), st.integers(8, 70), st.integers(2_000, 200_000))
@settings(max_examples=25, deadline=None)
def test_adaptive_only_takes_legal_affordable_actions_even_with_wrong_beliefs(
    seed: int, ticks: int, balance: int
) -> None:
    rng = random.Random(seed)
    n_zones, n_stores = rng.randint(1, 4), rng.randint(2, 8)
    teams = [f"T{i}" for i in range(rng.randint(1, 4))]
    truth = dataclasses.replace(
        P,
        demand_per_customer=P.demand_per_customer * rng.uniform(0.5, 1.6),
        demand_elasticity_k=P.demand_elasticity_k * rng.uniform(0.55, 1.5),
        contract_cancel_penalty_percent=rng.choice((5, 20, 45, 80)),
    )
    stores = [
        Store(i + 1, f"S{i + 1}", rng.randint(20, 500), rng.choice([*teams, None]), 3.0)
        for i in range(n_stores)
    ]
    zones = [
        Zone(
            z + 1,
            f"Z{z + 1}",
            rng.randint(10, 900),
            tuple(sorted(rng.sample(range(1, n_stores + 1), rng.randint(1, n_stores)))),
        )
        for z in range(n_zones)
    ]
    suppliers = [
        Supplier(i + 1, f"U{i + 1}", rng.randint(5, 60), rng.randint(5, 800))
        for i in range(rng.randint(1, 5))
    ]
    w = World(
        truth,
        playing_ticks=ticks,
        zones=zones,
        stores=stores,
        suppliers=suppliers,
        balances=dict.fromkeys(teams, balance),
    )
    agents = {t: adaptive() for t in teams}
    while not w.finished:
        for team, agent in agents.items():
            obs = observe(w, team, auction=RULES, beliefs=P, reveal_game_length=bool(seed % 2))
            actions = list(agent.actions(obs))
            assert sum(a.cost for a in actions if isinstance(a, SubmitContract)) <= obs.balance
            live = {c.id for c in obs.contracts}
            assert all(a.contract_id in live for a in actions if isinstance(a, CancelContract))
            assert apply(w, team, actions) == []
        w.step()


def small_economy(stores: int = 7, price: int = 2) -> World:
    """Three teams, every store alone in a zone of 100 customers, one supplier. At a price of 2 a
    store earns a fraction of the budget over a whole game."""
    return World(
        P,
        playing_ticks=60,
        zones=[Zone(i, f"Z{i}", 100, (i,)) for i in range(1, stores + 1)],
        stores=[Store(i, f"S{i}", 100, None, P.initial_rating) for i in range(1, stores + 1)],
        suppliers=[Supplier(1, "only", price, 5000)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )


def test_a_store_is_valued_at_what_it_is_expected_to_earn_over_the_game() -> None:
    w = small_economy()
    obs = dataclasses.replace(auction_observation(w, "C", rules=RULES), playing_ticks=None)
    agent = only(value_bid_share=0.5)
    ticks = agent.cfg.assumed_ticks  # the length is not known during the auction
    longest = int(ticks * P.max_contract_duration_fraction)
    cost = 2 * longest / (longest - 1)  # the supplier's price over the ticks that deliver
    reservation = P.demand_elasticity_k * 2
    per_customer_tick = P.demand_per_customer * (reservation - cost) ** 2 / (4 * reservation)
    value = agent._store_value(obs, round_for(w, 1))
    assert value == pytest.approx(100 * per_customer_tick * ticks)
    assert agent._worth(obs, round_for(w, 1)) == int(0.5 * value)
    assert only()._worth(obs, round_for(w, 1)) is None, "switched off: no limit"
    known = dataclasses.replace(obs, playing_ticks=600)
    assert agent._store_value(known, round_for(w, 1)) > 4 * value, "a longer game, a more valuable store"


def test_no_bid_goes_above_what_the_store_is_worth_when_stores_are_plentiful() -> None:
    w = small_economy()
    obs = auction_observation(w, "C", rules=RULES)
    capped, by_cash = only(value_bid_share=0.5), only()
    worth = capped._worth(obs, round_for(w, 1))
    assert worth is not None and 1_000 < worth < 20_000, "far below a third of our cash"
    cheap = round_for(w, 1, high_bid=700, leader="B")
    bid = capped.auction_bid(obs, cheap, final=True)
    assert bid is not None and 700 < bid <= worth
    dear = round_for(w, 1, high_bid=worth, leader="B")
    assert capped.auction_bid(obs, dear, final=True) is None, "the visible bid is already all it is worth"
    assert by_cash.auction_bid(obs, dear, final=True) is not None, "bidding by cash alone goes on"


def test_the_value_ceiling_never_stands_between_us_and_a_first_store_when_stores_are_short() -> None:
    w = small_economy(stores=3)  # three stores, six slots: somebody ends without one
    obs = auction_observation(w, "C", rules=RULES)
    capped, by_cash = only(value_bid_share=0.5), only()
    worth = capped._worth(obs, round_for(w, 1))
    assert worth is not None
    dear = round_for(w, 1, high_bid=2 * worth, leader="B")
    bid = capped.auction_bid(obs, dear, final=True)
    assert bid is not None and bid == by_cash.auction_bid(obs, dear, final=True), "a DNQ costs more"
    w.stores[2].owner = "C"  # with a store in hand, the next one is bought only at a sensible price
    second = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(2,))
    assert capped.auction_bid(second, dear, final=True) is None
    assert by_cash.auction_bid(second, dear, final=True) is not None


def test_where_stores_earn_many_times_the_budget_the_value_ceiling_changes_nothing() -> None:
    w = small_economy(price=20)  # the documented price level
    obs = dataclasses.replace(auction_observation(w, "C", rules=RULES), playing_ticks=None)
    capped, by_cash = only(value_bid_share=0.5), only()
    worth = capped._worth(obs, round_for(w, 1))
    assert worth is not None and worth > obs.balance / 2, "more than any share of cash we would bid"
    for high in (0, 700, 20_000, 60_000):
        rnd = round_for(w, 1, high_bid=high, leader="B" if high else None)
        assert capped.auction_bid(obs, rnd, final=True) == by_cash.auction_bid(obs, rnd, final=True)


def test_dear_goods_do_not_leave_the_bot_unable_to_bid() -> None:
    """Found in a randomized game (E13): the working-capital reserve exceeded the whole budget,
    every bid was below the visible price and the bot ended without a store."""
    w = World(
        P,
        playing_ticks=60,
        zones=[Zone(1, "North", 4000, (1, 2)), Zone(2, "South", 3000, (3,))],
        stores=[Store(i, f"S{i}", 3000, None, 3.0) for i in (1, 2, 3)],
        suppliers=[Supplier(1, "dear", 400, 9000)],
        balances={"A": 70_000, "B": 70_000, "C": 70_000},
    )
    obs = auction_observation(w, "C", rules=RULES)
    careful = only(max_reserve_share=0.3, first_store_cover=2.0, loss_escalation=0.34)
    baseline = BaselineAgent(BaselineConfig.from_strategy(STRATEGY))
    assert baseline._reserve(obs, 1) > obs.balance, "the baseline reserve alone is more than all our cash"
    assert careful._reserve(obs, 1) == int(0.3 * obs.balance)
    assert careful.auction_bid(obs, round_for(w, 3, high_bid=4_000, leader="B"), final=True) is not None
    # And when stores run short the reserve is given up altogether.
    short = auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(1,))
    w.stores[1].owner = "B"
    assert (
        careful._first_store_pressure(
            auction_observation(w, "C", rules=RULES, rounds_closed=1, auctioned=(1,))
        )[0]
        == 0.0
    )
    w.stores[2].owner = "B"
    last = auction_observation(w, "C", rules=RULES, rounds_closed=2, auctioned=(1, 2))
    assert careful._first_store_pressure(last) == (1.0, 0.0), "one store left for two teams without one"
    assert careful.auction_bid(last, round_for(w, 3, high_bid=60_000, leader="A"), final=True) == 61_260
    assert short.balance == 70_000


# ---------------------------------------------------------------- fallback


class Broken:
    name = "broken"

    def __init__(self) -> None:
        self.fail = True

    def auction_bid(self, obs: Observation, rnd: Any, *, final: bool) -> int | None:
        if self.fail:
            raise ZeroDivisionError("bug in the new strategy")
        return 7

    def actions(self, obs: Observation) -> list[Any]:
        if self.fail:
            raise KeyError("bug in the new strategy")
        return [SetPrice(1, 33)]


def test_a_failing_strategy_is_answered_by_the_baseline_and_gets_the_next_call_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken = Broken()
    baseline = BaselineAgent(BaselineConfig.from_strategy(STRATEGY))
    agent = FallbackAgent(broken, baseline)
    w = world()
    obs = observe(w, "A", auction=RULES)
    with caplog.at_level("ERROR", logger="spicebot.strategy"):
        rescued = list(agent.actions(obs))
    assert rescued == list(BaselineAgent(BaselineConfig.from_strategy(STRATEGY)).actions(obs)) != []
    assert agent.failures == 1 and "strategy_failed_using_fallback" in caplog.text
    auction = auction_observation(unsold(), "C", rules=RULES)
    rnd = round_for(unsold(), 1, high_bid=10, leader="B")
    assert agent.auction_bid(auction, rnd, final=True) == baseline.auction_bid(auction, rnd, final=True)
    assert agent.failures == 2
    broken.fail = False
    assert agent.actions(obs) == [SetPrice(1, 33)] and agent.auction_bid(auction, rnd, final=True) == 7
    assert agent.failures == 2 and agent.name == "broken"


def test_live_play_wraps_the_adaptive_strategy_and_leaves_the_baseline_bare() -> None:
    live = make_agent(make_settings({"strategy": {"name": "adaptive"}}, profile="simulation"))
    assert isinstance(live, FallbackAgent) and isinstance(live.primary, AdaptiveAgent)
    assert type(live.fallback) is BaselineAgent and live.name == "adaptive"
    assert (
        type(make_agent(make_settings({"strategy": {"name": "baseline"}}, profile="simulation")))
        is BaselineAgent
    )
