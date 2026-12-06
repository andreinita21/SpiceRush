"""`apex_predator`, the auction one round at a time (src/spicebot/strategy/apex/auction.py):
the price model, the plan (a Bellman recursion), and how the module sits on `enhanced_v3`."""

from __future__ import annotations

import dataclasses
import random
from typing import Any

import pytest

from conftest import make_settings
from sim_harness import DEFAULT_RULES, auction_observation, random_world, round_for
from spicebot.core.model import Observation, RoundInfo, Standing
from spicebot.sim.auction import run_auction
from spicebot.strategy.apex.auction import (
    _LEVELS,
    AuctionMixin,
    RivalModel,
    Sale,
    plan,
    takeover_chances,
    thin,
)
from spicebot.strategy.apex_predator import ApexPredatorAgent
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent
from spicebot.strategy.registry import make_agent_from

STRATEGY = make_settings(profile="simulation").strategy
OFF = {"auction_lookahead": False, "auction_playing_teams": False}
LEVELS = [x * 100_000 for x in _LEVELS]
CURVE = {"span": 0.5, "memory": 12.0, "margin": 0.05, "prior": 1.0, "power": 1.0, "enough": 2.0}


def agent(name: str = "apex_predator", **overrides: Any) -> Any:
    table = {**STRATEGY, "name": name}
    table["apex_predator"] = {**STRATEGY["apex_predator"], "auction_lookahead": True, **overrides}
    return make_agent_from(table)


class Recorder:
    """Plays an agent and keeps every call and answer."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.name = inner.name
        self.calls: list[tuple[int, int | None, bool, int | None]] = []

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        amount = self.inner.auction_bid(obs, rnd, final=final)
        self.calls.append((obs.rounds_closed, rnd.store_id, final, amount))
        return amount

    def actions(self, obs: Observation) -> Any:
        return self.inner.actions(obs)


def auction(seed: int, focus: Any, *, teams: int = 6, others: str = "enhanced_v3") -> tuple[Recorder, Any, Any]:
    """A sequential auction of a random map: ``focus`` in seat T0 against ``others``."""
    world = random_world(seed, teams=teams, owned=False)
    rec = Recorder(focus)
    agents: dict[str, Any] = {"T0": rec}
    for i in range(1, teams):
        agents[f"T{i}"] = agent(others)
    result = run_auction(world, agents, DEFAULT_RULES, random.Random(seed))
    return rec, result, world


def sale(index: int, value: float, price: int, able: float = 5.0) -> Sale:
    return Sale(index, index + 1, value, price, tuple(able for _ in _LEVELS), "rival")


# --------------------------------------------------------------------------- the switches


@pytest.mark.xfail(reason="WIP (paused): written for an earlier shape of the module", strict=False)
def test_the_shipped_configuration_turns_the_module_on() -> None:
    cfg = agent().cfg
    assert cfg.auction_lookahead and cfg.auction_playing_teams
    assert not cfg.auction_first_store_raise  # a first store at risk stays with the adaptive logic


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_switched_off_it_bids_exactly_like_enhanced_v3(seed: int) -> None:
    off, off_result, _ = auction(seed, agent(**OFF))
    ref, ref_result, _ = auction(seed, agent("enhanced_v3"))
    assert off.calls == ref.calls
    assert [(r.store_id, r.winner, r.price) for r in off_result.rounds] == [
        (r.store_id, r.winner, r.price) for r in ref_result.rounds
    ]


def test_switched_off_it_calls_none_of_its_own_logic(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("the module ran while switched off")

    for name in ("_auction_watch", "_auction_decide", "_auction_teams"):
        monkeypatch.setattr(AuctionMixin, name, boom)
    rec, _, _ = auction(4, agent(**OFF))
    assert rec.calls


# --------------------------------------------------------------------------- a new game, same agent


@pytest.mark.parametrize("others", ["enhanced_v3", "baseline"])
def test_a_second_auction_with_the_same_agent_is_bid_like_a_first_one(others: str) -> None:
    veteran = agent()
    first, _, _ = auction(11, veteran, others=others)
    assert first.calls and veteran.rivals.sales, "the first auction taught it something"
    second, _, _ = auction(12, veteran, others=others)
    fresh, _, _ = auction(12, agent(), others=others)
    assert second.calls == fresh.calls


def test_what_was_learned_lives_in_one_object_that_a_new_auction_replaces() -> None:
    bot = agent()
    auction(11, bot)
    learned = bot.rivals
    assert isinstance(learned, RivalModel) and learned.sales
    assert all(s.price >= 0 and len(s.exposure) == len(_LEVELS) for s in learned.sales)
    auction(12, bot)
    assert bot.rivals is not learned  # reset at the first call of the new auction
    assert learned.sales, "the old model is left intact for whoever kept it"


# --------------------------------------------------------------------------- the price model


def test_a_bid_no_rival_can_pay_is_certain_and_nothing_else_is() -> None:
    model = RivalModel()
    for i, price in enumerate((20_000, 30_000, 40_000)):
        model.record(sale(i, 100.0, price), 100_000, None)
    curve = model.curve(3, 100.0, [5.0] * len(LEVELS), LEVELS, 60_000, 1, **CURVE)
    assert curve[-1] == (60_001, 1.0)
    assert all(chance < 1.0 for _, chance in curve[:-1])
    assert [b for b, _ in curve] == sorted(b for b, _ in curve)
    assert [c for _, c in curve] == sorted(c for _, c in curve), "a higher bid never wins less often"


def test_a_past_price_is_beaten_only_above_its_margin() -> None:
    model = RivalModel()
    for i in range(4):
        model.record(sale(i, 100.0, 40_000), 100_000, None)
    curve = dict(model.curve(4, 100.0, [5.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE))
    assert curve[40_000] < 0.05  # the price level itself: only the ignorance prior says "maybe"
    assert curve[42_001] > 0.7  # one credit over 40 000 x 1.05


def test_prices_scale_with_the_value_of_the_store() -> None:
    model = RivalModel()
    for i in range(4):
        model.record(sale(i, 100.0, 40_000), 100_000, None)
    dearer = dict(model.curve(4, 125.0, [5.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE))
    assert 52_501 in dearer  # 40 000 x 1.25 x 1.05, plus one


@pytest.mark.xfail(reason="WIP (paused): written for an earlier shape of the module", strict=False)
def test_fewer_rivals_able_to_pay_means_a_better_chance() -> None:
    model = RivalModel()
    for i, price in enumerate((20_000, 30_000, 40_000, 50_000)):
        model.record(sale(i, 100.0, price, able=10.0), 100_000, None)
    same = dict(model.curve(4, 100.0, [10.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE))
    fewer = dict(model.curve(4, 100.0, [2.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE))
    ignored = dict(model.curve(4, 100.0, [2.0] * len(LEVELS), LEVELS, 100_000, 1, **{**CURVE, "power": 0.0}))
    assert fewer[31_501] > same[31_501] == ignored[31_501]
    assert fewer[31_501] == pytest.approx(same[31_501] ** 0.2)
    none_left = model.curve(4, 100.0, [0.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE)
    assert all(chance == 1.0 for _, chance in none_left)


def test_a_store_unlike_any_sold_is_judged_by_the_nearest_sales() -> None:
    model = RivalModel()
    for i in range(4):
        model.record(sale(i, 100.0, 10_000), 100_000, None)
    assert model.evidence(4, 300.0, 0.5, 12.0) == 0  # ln 3 is beyond the span
    assert model.weights(4, 300.0, 0.5, 12.0, enough=2.0), "the span widens until there is evidence"
    curve = dict(model.curve(4, 300.0, [5.0] * len(LEVELS), LEVELS, 100_000, 1, **CURVE))
    assert curve[30_000] == 0.0  # nothing says it could go for less than three times those prices
    assert curve[31_501] > 0.5


def test_old_sales_weigh_less() -> None:
    model = RivalModel()
    model.record(sale(0, 100.0, 10_000), 100_000, None)
    (_, fresh), = model.weights(0, 100.0, 0.5, 12.0)
    (_, old), = model.weights(12, 100.0, 0.5, 12.0)
    assert fresh == pytest.approx(1.0) and old == pytest.approx(0.5)


def test_thin_keeps_the_certain_bid_and_spreads_the_rest() -> None:
    curve = [(i * 10, i / 10) for i in range(1, 11)]
    kept = thin(curve, 4)
    assert kept[-1] == (100, 1.0) and len(kept) <= 4
    assert kept == sorted(kept)
    assert thin(curve[:3], 5) == curve[:3]


# --------------------------------------------------------------------------- the plan


def flat(cash: float) -> float:
    return cash


def test_the_plan_of_one_store_is_the_first_price_bid() -> None:
    # Worth 100, the price is under 10 half the time and under 20 always: bid 20 (80 > 0.5 x 90).
    table = plan([(100.0, [(10, 0.5), (20, 1.0)])], 1, 100, [0, 0], 1.0, flat, 0.0, 10)
    assert table[1][10] == pytest.approx(100 + 80)
    assert table[0][10] == 100  # no slot: only the cash
    assert table[1][1] == pytest.approx(10 + 0.5 * 90)  # with 10 in hand only the low bid is possible
    assert table[1][0] == 0


def test_waiting_has_a_value_so_the_first_bid_is_lower() -> None:
    store = (100.0, [(10, 0.5), (20, 1.0)])
    table = plan([store, store], 1, 100, [0, 0], 1.0, flat, 0.0, 10)
    # First try 10 (half the time 90); otherwise the second store is still worth 80.
    assert table[1][10] == pytest.approx(100 + 0.5 * 90 + 0.5 * 80)


def test_two_slots_buy_both_stores_within_the_budget() -> None:
    store = (100.0, [(20, 1.0)])
    table = plan([store, store], 2, 100, [0, 0, 0], 1.0, flat, 0.0, 10)
    assert table[2][10] == pytest.approx(100 + 2 * 80)
    assert table[2][3] == pytest.approx(30 + 80)  # 30 in hand pays for one
    assert table[1][10] == pytest.approx(100 + 80)


def test_cash_to_keep_limits_the_bid() -> None:
    table = plan([(100.0, [(20, 1.0)])], 1, 100, [0, 90], 1.0, flat, 0.0, 10)
    assert table[1][10] == 100  # 20 would leave 80, under the 90 to keep


def test_ending_with_no_store_is_charged_and_makes_a_dear_store_worth_buying() -> None:
    dear = (10.0, [(50, 1.0)])  # worth 10, costs 50
    assert plan([dear], 1, 100, [0, 0], 1.0, flat, 0.0, 10)[1][10] == 100
    table = plan([dear], 1, 100, [0, 0], 1.0, flat, 1_000.0, 10)
    assert table[1][10] == pytest.approx(100 - 50 + 10)


def test_working_capital_makes_the_last_credits_dear() -> None:
    bot = agent()
    obs = start_obs()
    worth = bot._auction_cash_worth(obs, customers=400.0)
    need = bot.cfg.auction_capital_ticks * 400.0 * obs.params.demand_per_customer * obs.wholesale_mean
    assert worth(0) == 0
    assert worth(1_000) - worth(0) == pytest.approx(1_000 * (1 + bot.cfg.auction_capital_worth), rel=0.05)
    assert worth(need + 1_000) - worth(need) == pytest.approx(1_000)
    assert worth(need / 2) - worth(0) > worth(need) - worth(need / 2) > need / 2


def test_impatience_writes_off_part_of_what_waiting_promises() -> None:
    store = (100.0, [(10, 0.5), (20, 1.0)])
    patient = plan([store, store], 1, 100, [0, 0], 1.0, flat, 0.0, 10)[1][10]
    hurried = plan([store, store], 1, 100, [0, 0], 1.0, flat, 0.0, 10, None, 0.5)[1][10]
    assert 100 < hurried < patient


def test_the_protection_takes_over_when_unsold_stores_use_up_the_margin() -> None:
    assert takeover_chances(3, 0, 0.5, 0) == [1.0, 1.0, 1.0]  # already on
    assert takeover_chances(3, 1, 0.5, 0) == [0.5, 0.5, 0.5]  # one unsold store away
    two = takeover_chances(3, 2, 0.5, 0)
    assert two[0] == 0 and two[1] == pytest.approx(0.25) and two[2] > two[1]
    assert takeover_chances(4, 5, 0.1, 2)[-2:] == [1.0, 1.0]  # the last rounds, whatever the margin
    assert takeover_chances(3, 9, 0.0, 0) == [0.0, 0.0, 0.0]


def test_a_plan_that_expects_the_protection_buys_earlier() -> None:
    cheap = (100.0, [(10, 0.5)])
    free = plan([cheap] * 3, 1, 100, [0, 0], 1.0, flat, 0.0, 10)[1][10]
    # The protection pays 60 % of the cash for a store worth 100 at each round with chance 1/2.
    taken = plan([cheap] * 3, 1, 100, [0, 0], 1.0, flat, 0.0, 10, ([0.5] * 3, 0.6, 100.0))[1][10]
    assert taken < free


# --------------------------------------------------------------------------- the agent


def start_obs(seed: int = 5, teams: int = 6) -> Observation:
    world = random_world(seed, teams=teams, owned=False)
    first = sorted(world.stores)[0]
    return auction_observation(world, "T0", open_rounds=(round_for(world, first),))


def test_teams_that_do_not_play_are_not_counted_as_rivals() -> None:
    obs = start_obs()
    assert len(obs.standings) == obs.team_count == 6
    lobby = dataclasses.replace(obs, team_count=9)
    assert AuctionMixin._auction_teams(lobby).team_count == 6
    assert AuctionMixin._auction_teams(obs) is obs
    without_us = dataclasses.replace(lobby, standings=tuple(s for s in obs.standings if s.team != obs.me))
    assert AuctionMixin._auction_teams(without_us) is without_us
    alone = dataclasses.replace(lobby, standings=tuple(s for s in obs.standings if s.team == obs.me))
    assert AuctionMixin._auction_teams(alone) is alone
    # An owner the standings do not list: the list is not the whole field.
    sid = sorted(obs.stores)[0]
    stores = {**obs.stores, sid: dataclasses.replace(obs.stores[sid], owner="Stranger")}
    assert AuctionMixin._auction_teams(dataclasses.replace(lobby, stores=stores)).team_count == 9


@pytest.mark.xfail(reason="WIP (paused): written for an earlier shape of the module", strict=False)
def test_rival_cash_is_the_smaller_of_standings_and_what_purchases_leave() -> None:
    bot = agent()
    obs = start_obs()
    sid, other = sorted(obs.stores)[:2]
    stores = {**obs.stores, sid: dataclasses.replace(obs.stores[sid], owner="T1")}
    late = dataclasses.replace(  # the standings still show T1 with its full cash
        obs, stores=stores, closing_prices={sid: 30_000}, auctioned_store_ids=frozenset({sid}), rounds_closed=1
    )
    rivals = bot._auction_rivals(late)
    assert rivals is not None and rivals["T1"] == 70_000 and rivals["T2"] == 100_000
    full = {**stores, other: dataclasses.replace(obs.stores[other], owner="T1")}
    assert "T1" not in (bot._auction_rivals(dataclasses.replace(late, stores=full)) or {"T1": 0})
    assert bot._auction_rivals(dataclasses.replace(obs, standings=())) is None
    wrong = tuple(Standing(s.team, s.score, s.balance - 1, s.revenue, s.classification) for s in obs.standings)
    assert bot._auction_rivals(dataclasses.replace(obs, standings=wrong)) is None


def test_without_usable_standings_the_decision_is_the_one_of_enhanced_v3() -> None:
    class Blind:
        """Hides the standings from an agent."""

        def __init__(self, inner: Any) -> None:
            self.inner, self.name = inner, inner.name

        def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
            return self.inner.auction_bid(dataclasses.replace(obs, standings=()), rnd, final=final)

        def actions(self, obs: Observation) -> Any:
            return self.inner.actions(obs)

    ours, _, _ = auction(7, Blind(agent()))
    ref, _, _ = auction(7, Blind(agent("enhanced_v3")))
    assert ours.calls == ref.calls


@pytest.mark.xfail(reason="WIP (paused): written for an earlier shape of the module", strict=False)
def test_anything_unexpected_hands_the_decision_back_and_is_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("no")

    monkeypatch.setattr(RivalModel, "curve", broken)
    bot = agent()
    ours, result, _ = auction(8, bot)
    ref, _, _ = auction(8, agent("enhanced_v3"))
    assert result.agent_errors["T0"] == 0
    assert ours.calls == ref.calls
    assert bot.auction_faults > 0


@pytest.mark.parametrize("seed", [21, 22, 23, 24])
def test_a_first_store_at_risk_is_left_to_the_existing_logic(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    bot = agent()
    asked: list[bool] = []
    decide = AuctionMixin._auction_decide

    def watched(self: Any, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> Any:
        asked.append(not obs.my_store_ids and EnhancedV3Agent._first_store_at_risk(self, obs))
        return decide(self, obs, rnd, store_id, free)

    monkeypatch.setattr(AuctionMixin, "_auction_decide", watched)
    # Seven teams, as few stores as the generator makes: the first store is at risk early.
    _, result, world = auction(seed, bot, teams=7)
    assert not any(asked), "the module decided a first store that the protection considers at risk"
    assert any(s.owner == "T0" for s in world.stores.values()), "no store: disqualified"
    assert result.agent_errors["T0"] == 0


def test_with_the_raise_switch_a_first_store_at_risk_is_never_bid_lower(monkeypatch: pytest.MonkeyPatch) -> None:
    checked = 0
    choose = EnhancedV3Agent._choose_bid

    def usual(self: Any, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        amount = choose(self, obs, rnd, final=final)
        self.usual_bid = amount
        return amount

    monkeypatch.setattr(EnhancedV3Agent, "_choose_bid", usual)
    raw = AuctionMixin._choose_bid

    def compared(self: Any, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        nonlocal checked
        amount = raw(self, obs, rnd, final=final)
        if not obs.my_store_ids and self._first_store_at_risk(obs):
            checked += 1
            assert self.usual_bid is None or (amount is not None and amount >= self.usual_bid)
        return amount

    monkeypatch.setattr(AuctionMixin, "_choose_bid", compared)
    for seed in (21, 22, 23):
        _, _, world = auction(seed, agent(auction_first_store_raise=True), teams=7)
        assert any(s.owner == "T0" for s in world.stores.values())
    assert checked


def test_every_team_of_a_field_of_copies_ends_with_a_store() -> None:
    for seed in (31, 32):
        world = random_world(seed, teams=6, owned=False)
        agents = {f"T{i}": agent() for i in range(6)}
        result = run_auction(world, agents, DEFAULT_RULES, random.Random(seed))
        owners = {s.owner for s in world.stores.values() if s.owner}
        assert owners == set(agents)
        assert not any(result.agent_errors.values())
        assert all(a.auction_faults == 0 for a in agents.values())


def test_the_module_is_the_first_mixin_and_keeps_its_state_apart() -> None:
    bot = agent()
    assert isinstance(bot, ApexPredatorAgent) and ApexPredatorAgent.__mro__[1] is AuctionMixin
    assert isinstance(bot.rivals, RivalModel) and bot.auction_faults == 0
