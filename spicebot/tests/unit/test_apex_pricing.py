"""apex_predator, module ``pricing`` (src/spicebot/strategy/apex/pricing.py, docs/apex/pricing.md):
what a rating point is worth comes from a plan of the rest of the game. Off, every decision is the
one of ``enhanced_v3``; on, the same search over the same prices with other values, and
``enhanced_v3`` again whenever the plan cannot be made."""

from __future__ import annotations

import math
import random
from typing import Any

import pytest

from conftest import make_settings
from spicebot.core.model import AuctionRules, SetPrice
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import apply, observe
from spicebot.strategy.apex.pricing import PricingKnowledge, PricingMixin, _Model, _Seller
from spicebot.strategy.apex_predator import ApexPredatorAgent
from spicebot.strategy.forecast import zone_pools
from spicebot.strategy.registry import make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy
PLAN = {"pricing_plan": True}
#: The plan with the supply plan left to it whatever the cash (the tests of the decision itself).
RICH = {"pricing_plan": True, "pricing_cash_guard": False}


#: The switches of the other modules: off in these tests, so that "pricing off" is ``enhanced_v3`` (their
#: defaults may be on on the integrated branch, e.g. supply changes the contract offers).
OTHERS_OFF = {key: False for key, value in STRATEGY["apex_predator"].items()
              if isinstance(value, bool) and key.startswith(("supply_", "auction_", "parallel_"))}


def apex(**changes: Any) -> ApexPredatorAgent:
    """``apex_predator`` with only the module ``pricing`` (as ``"modules": ["pricing"]`` in a spec)."""
    table = {**STRATEGY, "name": "apex_predator", "apex_predator": {**STRATEGY["apex_predator"], **OTHERS_OFF, **changes}}
    agent = make_agent_from(table)
    assert isinstance(agent, ApexPredatorAgent)
    return agent


def v3() -> Any:
    return make_agent_from({**STRATEGY, "name": "enhanced_v3"})


def world(ticks: int = 120, ratings: tuple[float, ...] = (3.0, 3.0, 3.0, 3.0)) -> World:
    """Team A holds store 1 (one zone, against B) and store 4 (two zones, against B and C)."""
    owners = ("A", "B", "C", "A")
    return World(
        P,
        playing_ticks=ticks,
        zones=[Zone(1, "North", 400, (1, 2)), Zone(2, "South", 300, (2, 3, 4)), Zone(3, "East", 250, (3, 4))],
        stores=[
            Store(i + 1, f"S{i + 1}", cap, owner, rating)
            for i, (cap, owner, rating) in enumerate(zip((300, 350, 250, 300), owners, ratings, strict=True))
        ],
        suppliers=[Supplier(1, "cheap", 18, 300), Supplier(2, "mid", 20, 600), Supplier(3, "dear", 24, 900)],
        balances={"A": 100_000, "B": 100_000, "C": 100_000},
    )


def play(w: World, agents: dict[str, Any], n: int) -> list[list[Any]]:
    """Run ``n`` ticks; returns what team A decided on every tick."""
    decided: list[list[Any]] = []
    for _ in range(n):
        if w.finished:
            break
        for team, agent in agents.items():
            actions = list(agent.actions(observe(w, team, auction=RULES)))
            if team == "A":
                decided.append(actions)
            assert not apply(w, team, actions)
        w.step()
    return decided


def test_the_plan_is_off_as_shipped_only_if_it_did_not_earn_its_place() -> None:
    cfg = apex().cfg
    assert isinstance(cfg.pricing_plan, bool) and cfg.pricing_plan_steps >= 1 and 0 <= cfg.pricing_max_discount <= 1


def test_with_the_plan_and_the_defence_off_every_decision_is_the_one_of_enhanced_v3() -> None:
    ours = play(world(), {"A": apex(pricing_plan=False, pricing_defend=False), "B": v3(), "C": v3()}, 80)
    theirs = play(world(), {"A": v3(), "B": v3(), "C": v3()}, 80)
    assert ours == theirs and any(isinstance(a, SetPrice) for tick in ours for a in tick)


def test_the_plan_changes_prices_and_never_errs_in_a_whole_game() -> None:
    agent = apex(**PLAN)
    planned = play(world(), {"A": agent, "B": v3(), "C": v3()}, 119)
    plain = play(world(), {"A": v3(), "B": v3(), "C": v3()}, 119)
    assert agent.pricing_errors == 0
    assert planned != plain, "the plan decides something"


#: Every behaviour of the module on, as measured in docs/apex/pricing.md ("PXT7").
EVERYTHING = {"pricing_plan": True, "pricing_exact_reading": True, "pricing_top_reading": True,
              "pricing_value_weight": 0.7}


@pytest.mark.parametrize("changes", [PLAN, EVERYTHING], ids=["plan", "everything"])
def test_a_second_game_with_the_same_agent_is_played_like_the_first(changes: dict[str, Any]) -> None:
    """The live bot keeps one strategy object for every round of the evening."""
    veteran = apex(**changes)
    play(world(ticks=90), {"A": veteran, "B": v3(), "C": v3()}, 89)
    assert veteran.pricing_knowledge.drift and veteran.pricing_knowledge.path
    again = play(world(), {"A": veteran, "B": v3(), "C": v3()}, 100)
    fresh = play(world(), {"A": apex(**changes), "B": v3(), "C": v3()}, 100)
    assert again == fresh


def test_the_rating_change_is_computed_as_enhanced_v3_computes_it() -> None:
    agent = apex(**PLAN)
    w = world(ratings=(3.4, 2.8, 4.1, 3.0))
    obs = observe(w, "A", auction=RULES)
    rng = random.Random(7)
    for store_id in obs.my_store_ids:
        pools = zone_pools(obs, store_id)
        rivals = agent._rivals(obs, store_id)
        for _ in range(200):
            price, rival_price = rng.randint(15, 60), rng.uniform(20.0, 50.0)
            stock = rng.choice([None, rng.randint(1, 400)])
            side = agent._pricing_field(obs, rivals, rival_price)
            change, averages, willing = agent._pricing_change(obs, price, stock, pools, side)
            assert change == pytest.approx(
                agent._rating_change(obs, price, stock, pools, rivals, rival_price), abs=1e-12
            )
            assert len(averages) == len(pools) and willing >= 0


def model(rating: float, *, steps: int = 25, span: float = 20.0, drift: float = 0.0) -> _Model:
    """One zone of 470 people against three rivals at 33; goods cost 20, nobody pays 62."""
    grid = list(range(22, 42))
    margin = [1.5 * (1 - p / 61.7) * (p - 20.2) for p in grid]
    gain = [0.004 + 0.05 * 0.72 * (33 - p) / 33 for p in grid]  # holds the rating up to 36
    holding = max(i for i, g in enumerate(gain) if g >= 0)
    hold = (margin[holding + 1] - margin[holding]) / (gain[holding] - gain[holding + 1])
    sellers = [_Seller(0, 3.0, drift, 0.0) for _ in range(3)]
    return _Model(grid, margin, gain, [[0.0] * len(grid)], hold, rating, [470], [0.0], sellers, steps, span, 0.5, 5.0)


def solve(agent: ApexPredatorAgent, m: _Model) -> tuple[list[int], float]:
    path = [len(m.grid) - 1] * m.steps
    for _ in range(2 * len(m.grid)):
        path, _, _ = agent._pricing_sweep(m, path, improve=True)
    path, value, _ = agent._pricing_sweep(m, path, improve=False)
    return [m.grid[i] for i in path], value


def profit(m: _Model, prices: list[int]) -> float:
    """What a price path earns in the model: the quantity the plan is meant to maximise."""
    rating, total = m.rating, 0.0
    for price in prices:
        at = m.grid.index(price)
        others = sum(s.rating for s in m.sellers)
        total += m.span * m.margin[at] * m.populations[0] * rating / (rating + others)
        rating = min(m.high, max(m.low, rating + m.span * m.gain[at]))
    return total


def test_the_plan_climbs_with_low_prices_holds_the_top_and_lets_go_before_the_end() -> None:
    m = model(3.0)
    prices, value = solve(apex(**PLAN), m)
    assert prices[0] <= 27, "a long game ahead: buy rating first"
    assert prices[:12] == sorted(prices[:12]), "the price rises as the top nears"
    assert prices.count(36) + prices.count(37) >= 4, "then the dearest price that keeps the rating"
    assert prices[-1] == 41 and value > 0, "nothing to protect on the last ticks"


def test_the_plan_is_close_to_the_best_path_of_its_own_model() -> None:
    """Coordinate ascent on the same model finds 688,375 (docs/apex/pricing.md); a path replaced
    wholesale every sweep instead of one price at a time oscillates and ends 7% lower."""
    m = model(3.0)
    prices, _ = solve(apex(**PLAN), m)
    best = [23, 25, 26, 27, 28, 29, 30, 30, 31, 32, 33, 35, 36, 37, 37, 36, 37, 37, 37, 38, 38, 39, 40, 40, 41]
    assert profit(m, best) == pytest.approx(688_375, abs=1)
    assert profit(m, prices) > 0.98 * profit(m, best)
    assert profit(m, [41] * m.steps) < 0.75 * profit(m, best), "the one-tick best price loses a quarter"


def test_a_point_is_worth_less_in_a_short_game_and_little_once_the_top_is_safe() -> None:
    agent = apex(**PLAN)
    _, long_game = solve(agent, model(3.0))
    _, short_game = solve(agent, model(3.0, steps=5, span=4.0))
    assert long_game > 5 * short_game > 0
    safe = model(4.99)
    safe.gain = [g + 0.01 for g in safe.gain]  # rivals so dear that even 41 gains rating
    safe.hold = 0.0
    prices, at_top = solve(agent, safe)
    assert set(prices) == {41} and at_top < long_game / 5


def test_what_rivals_lose_counts_only_as_far_as_the_setting_says() -> None:
    def zone_value(weight: float) -> float:
        m = model(3.0)
        m.sellers = [_Seller(0, 3.0, 0.004, 1.0) for _ in range(3)]
        m.shift = [[0.05 * 0.28 * (p - 33) / 33 for p in m.grid]]  # a lower price of ours costs them rating
        agent = apex(**PLAN, pricing_rival_weight=weight)
        path = [len(m.grid) - 1] * m.steps
        _, _, values = agent._pricing_sweep(m, path, improve=False)
        return values[0]

    assert zone_value(0.0) == 0.0
    assert zone_value(1.0) < 0.0 and zone_value(0.5) == pytest.approx(zone_value(1.0) / 2)


def sums(points: list[tuple[int, int]]) -> list[float]:
    """The record ``_learn_rival_prices`` keeps of (our price, the price rivals seemed to charge)."""
    return [
        float(len(points)),
        float(sum(x for x, _ in points)),
        float(sum(y for _, y in points)),
        float(sum(x * x for x, _ in points)),
        float(sum(x * y for x, y in points)),
    ]


def decision(agent: ApexPredatorAgent, w: World, store_id: int = 1) -> tuple[int, int, float]:
    obs = observe(w, "A", auction=RULES)
    pools = zone_pools(obs, store_id)
    assert pools is not None
    unit_cost = agent._unit_cost(obs, [])
    plan = agent._price_plan(obs, store_id, pools, None, unit_cost)
    assert plan is not None
    return plan


def test_no_price_is_below_cost_plus_margin_or_too_far_below_the_rivals() -> None:
    agent = apex(**RICH, pricing_max_discount=0.2)
    w = world(ticks=500)
    obs = observe(w, "A", auction=RULES)
    unit_cost = agent._unit_cost(obs, [])
    assert agent._pricing_floor(unit_cost, 40.0) == 32
    assert agent._pricing_floor(unit_cost, 10.0) == math.ceil(unit_cost * (1 + agent.cfg.min_margin))
    agent._rival_price[1] = 40.0
    price, units, _ = decision(agent, w)
    assert price >= 32 and units > 0


def test_a_field_that_follows_our_price_is_left_to_enhanced_v3() -> None:
    agent, plain = apex(**RICH), apex(pricing_plan=False)
    w = world(ticks=500)
    for a in (agent, plain):
        a._rival_price[1] = 36.0
    assert decision(agent, w) != decision(plain, w), "the plan decides otherwise when rivals keep their price"
    # Our price went from 26 to 38 and theirs from 32 to 44: a slope of one.
    agent.pricing_knowledge.response[1] = sums([(26, 32), (28, 34), (30, 36), (32, 38), (34, 40), (36, 42), (38, 44)])
    assert agent._pricing_response(1) > agent.cfg.pricing_follow_limit
    agent._pricing_views.clear()
    assert decision(agent, w) == decision(plain, w)


def test_the_response_is_the_prior_until_our_own_price_has_moved() -> None:
    agent = apex(**PLAN, pricing_field_response=0.3)
    assert agent._pricing_response(1) == 0.3
    agent.pricing_knowledge.response[1] = sums([(30, 36)] * 5)
    assert agent._pricing_response(1) == pytest.approx(0.3)
    agent.pricing_knowledge.response[1] = sums([(30, 36)] * 5 + [(20 + i, 36) for i in range(20)])
    assert agent._pricing_response(1) < 0.05, "rivals that kept their price while ours moved"


def test_while_cash_cannot_pay_long_contracts_the_supply_plan_is_the_one_of_enhanced_v3() -> None:
    guarded, plain = apex(**PLAN), apex(pricing_plan=False)
    poor, rich = world(ticks=500), world(ticks=500)
    rich.balance["A"] = 10_000_000
    for a in (guarded, plain):
        a._rival_price[1] = 36.0
    assert guarded.cfg.pricing_cash_guard
    assert decision(guarded, poor) == decision(plain, poor)
    for a in (guarded, plain):
        a._pricing_views.clear()
    assert decision(guarded, rich) != decision(plain, rich)


def test_an_error_in_the_plan_falls_back_to_enhanced_v3(monkeypatch: pytest.MonkeyPatch) -> None:
    agent, plain = apex(**RICH), apex(pricing_plan=False)
    w = world(ticks=500)
    for a in (agent, plain):
        a._rival_price[1] = 36.0

    def broken(*args: Any, **kwargs: Any) -> None:
        raise ZeroDivisionError

    monkeypatch.setattr(agent, "_pricing_model", broken)
    assert decision(agent, w) == decision(plain, w)
    assert agent.pricing_errors > 0


def test_what_a_later_stage_could_carry_between_rounds_is_kept_apart() -> None:
    agent = apex(**PLAN)
    assert isinstance(agent.pricing_knowledge, PricingKnowledge)
    play(world(ticks=60), {"A": agent, "B": v3(), "C": v3()}, 40)
    know = agent.pricing_knowledge
    assert know.last_tick == 39 and set(know.drift) >= {1, 2, 3, 4} and know.path and know.response


# ---------------------------------------------------------------------- the exact reading


def test_the_reading_takes_the_rising_branch_and_knows_when_there_is_nothing_to_solve() -> None:
    # A term that rises to a peak at 40 and falls again: a positive reading has two solutions.
    def hump(price: float) -> float:
        return price * (80.0 - price) / 1600.0
    solved = PricingMixin._pricing_solve(hump, hump(25.0), 80)
    assert solved == pytest.approx(25.0, abs=80 / 96 / 2**8 + 1e-9), "the solution under the peak, not 55"
    assert PricingMixin._pricing_solve(hump, 2.0, 80) == pytest.approx(40.0, abs=1.0), "above the peak: the peak"
    assert PricingMixin._pricing_solve(hump, -1.0, 80) == 1.0, "below anything: the lowest price"
    assert PricingMixin._pricing_solve(lambda price: 0.0, 0.0, 80) is None, "no rival sells at any price"


def test_the_exact_reading_finds_the_one_rival_of_a_one_zone_store() -> None:
    """Store 1 of team A has one rival in its zone (store 2): the solved price is store 2's price."""
    agent = apex(pricing_exact_reading=True)
    w = world()
    agents = {"A": agent, "B": v3(), "C": v3()}
    checked = 0
    charged: int | None = None
    for _ in range(80):
        before = agent._rival_price.get(1)
        for team, bot in agents.items():
            assert not apply(w, team, list(bot.actions(observe(w, team, auction=RULES))))
            if team == "A":
                after = agent._rival_price.get(1)
                if charged is not None and after is not None and after != before and before is not None:
                    # A new reading moves the belief to memory x old + (1 - memory) x solved.
                    keep = agent.cfg.pricing_reading_memory
                    solved = (after - keep * before) / (1.0 - keep)
                    # Store 2 also serves zone 2: its units in zone 1 are modelled, not seen.
                    assert solved == pytest.approx(charged, abs=0.5)
                    checked += 1
        charged = w.stores[2].price  # what store 2 charges in the step that the next reading covers
        w.step()
    assert checked >= 10


class _Scripted:
    """``enhanced_v3`` whose shelf prices follow ``schedule`` (from tick -> price)."""

    def __init__(self, schedule: dict[int, int]) -> None:
        self.inner, self.schedule = v3(), sorted(schedule.items())

    def actions(self, obs: Any) -> list[Any]:
        out = list(self.inner.actions(obs))
        price = next((p for t, p in reversed(self.schedule) if obs.tick >= t), None)
        if price is not None:
            out = [SetPrice(a.store_id, price) if isinstance(a, SetPrice) else a for a in out]
        return out


def test_at_the_top_the_belief_follows_a_zone_that_moves_up_and_never_far_above_it() -> None:
    """At the top rating the change is cut off. Store 1 (one zone, one rival that always has stock:
    a rival short of stock reads dearer than it is) climbs to the top against a rival at 30, so that the dearest price holding the top is what binds; from tick 100
    the rival charges 34. Without the top reading the belief stays at 30 for ever; with it the
    belief creeps up a step a tick while the rating holds, follows the zone up, and never runs more
    than a few steps above what the rival charges."""
    finals = {}
    for top in (False, True):
        agent = apex(pricing_plan=True, pricing_exact_reading=True, pricing_top_reading=top)
        step = agent.cfg.pricing_top_step
        w = world(ticks=500, ratings=(4.9, 3.0, 3.0, 4.9))
        agents = {"A": agent, "B": _Scripted({1: 30, 100: 34}), "C": v3()}
        charged: int | None = None
        for _ in range(180):
            for team, bot in agents.items():
                assert not apply(w, team, list(bot.actions(observe(w, team, auction=RULES))))
                belief = agent._rival_price.get(1)
                if team == "A" and charged is not None and belief is not None:
                    assert belief <= charged + 4 * step + 0.5, (belief, charged)
            charged = w.stores[2].price
            w.stores[2].stock = w.stores[2].capacity  # the rival serves every customer it has
            w.step()
        assert agent.pricing_errors == 0
        finals[top] = (agent._rival_price[1], w.stores[1].price)
    (off, price_off), (on, price_on) = finals[False], finals[True]
    assert off < 31 and on > 33 and price_on > price_off, finals


# ---------------------------------------------------------------------- the defence of a bleeding rating


def test_the_defence_raises_the_value_of_a_point_only_while_the_rating_bleeds() -> None:
    agent = apex(pricing_defend=True, pricing_defend_weight=1.0)
    obs = observe(world(), "A", auction=RULES)
    reward = (1.0 - P.fulfillment_target) * P.fulfillment_reward_scale  # 0.004 a tick
    full = 1.0 / agent.cfg.rating_weight
    for drift, factor in ((None, 1.0), (0.003, 1.0), (0.0, 1.0), (-reward / 2, (1.0 + full) / 2),
                          (-reward, full), (-0.04, full)):
        agent.pricing_knowledge.drift.clear()
        if drift is not None:
            agent.pricing_knowledge.drift[1] = drift
        assert agent._pricing_defence(obs, 1) == pytest.approx(factor), drift


def test_the_defence_switched_on_plays_whole_games_without_error_and_changes_a_bleeding_store() -> None:
    """Store 1 starts at the top against a rival at 30 that always has goods: enhanced_v3 lets its
    rating bleed (it prices near the profit price); the defence values the point more there."""
    decided = {}
    for on in (False, True):
        agent = apex(pricing_defend=on)
        w = world(ticks=300, ratings=(4.5, 3.0, 3.0, 4.5))
        agents = {"A": agent, "B": _Scripted({1: 30}), "C": v3()}
        prices = []
        for _ in range(150):
            for team, bot in agents.items():
                assert not apply(w, team, list(bot.actions(observe(w, team, auction=RULES))))
            prices.append(w.stores[1].price)
            w.stores[2].stock = w.stores[2].capacity
            w.step()
        assert agent.pricing_errors == 0
        decided[on] = (prices, w.stores[1].rating)
    assert decided[True][0] != decided[False][0]
    assert decided[True][1] >= decided[False][1], "valuing the point more never loses more rating"
