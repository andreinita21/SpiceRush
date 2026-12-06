"""`apex_predator`, module ``supply`` (src/spicebot/strategy/apex/supply.py): where a premium is
paid, how a contract at a full supplier is renewed, how long a queued contract waits, the requests
left standing in a full supplier's queue and the contract length when capital is short.

The whole-game checks (every switch off = `enhanced_v3`, no rejected action) are in
``test_apex_predator.py``; here each behaviour is checked on observations built for it.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from conftest import make_settings
from sim_harness import play, random_world
from spicebot.api.contract import PHASE_PLAYING
from spicebot.core.model import (
    AuctionRules,
    CancelContract,
    ContractInfo,
    Observation,
    SubmitContract,
    SupplierInfo,
)
from spicebot.sim.adapter import observe
from spicebot.strategy.apex import supply
from spicebot.strategy.apex.supply import SupplyMixin
from spicebot.strategy.apex_predator import ApexPredatorAgent
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.registry import make_agent_from

STRATEGY = make_settings(profile="simulation").strategy
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
SWITCHES = supply._SWITCHES
OFF = dict.fromkeys(SWITCHES, False)


def apex(**keys: Any) -> ApexPredatorAgent:
    table = {**STRATEGY, "name": "apex_predator", "apex_predator": {**STRATEGY["apex_predator"], **keys}}
    agent = make_agent_from(table)
    assert isinstance(agent, ApexPredatorAgent)
    return agent


def only(*switches: str, **keys: Any) -> ApexPredatorAgent:
    return apex(**{**OFF, **dict.fromkeys(switches, True), **keys})


def playing_obs(seed: int = 3, *, balance: int = 100_000) -> Observation:
    world = random_world(seed, teams=3, ticks=300, balance=balance)
    me = next(t for t in world.balance if any(s.owner == t for s in world.stores.values()))
    return observe(world, me, auction=RULES, phase=PHASE_PLAYING)


def with_suppliers(obs: Observation, **used: int) -> Observation:
    """``obs`` with the capacity in use at the suppliers named ``s<id>`` set (``-1`` = full)."""
    suppliers = dict(obs.suppliers)
    for name, units in used.items():
        sup = suppliers[int(name[1:])]
        suppliers[sup.id] = dataclasses.replace(sup, used=sup.capacity if units < 0 else units)
    return dataclasses.replace(obs, suppliers=suppliers)


def ladder(obs: Observation) -> list[SupplierInfo]:
    return sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))


def contract(
    obs: Observation, cid: int, sup: SupplierInfo, *, signed: int, duration: int = 20, qty: int = 20,
    price: int | None = None, start: int | None = -1, store: int | None = None,
) -> ContractInfo:
    """A contract of ours signed at ``signed``; ``start`` -1 = activated on time, None = still queued."""
    began = signed + 1 if start == -1 else start
    return ContractInfo(cid, sup.id, store if store is not None else obs.my_store_ids[0], qty,
                        sup.price if price is None else price, duration, began, signed + duration,
                        "ACTIVE" if began is not None else "QUEUED")


def orders(actions: Any) -> list[SubmitContract]:
    return [a for a in actions if isinstance(a, SubmitContract)]


def cancels(actions: Any) -> set[int]:
    return {a.contract_id for a in actions if isinstance(a, CancelContract)}


# --------------------------------------------------------------------------- the module as a whole


def test_the_switches_are_the_on_off_keys_of_the_module_and_all_are_on_by_default() -> None:
    keys = STRATEGY["apex_predator"]
    assert set(SWITCHES) | set(supply._VARIANTS) == {
        k for k, v in keys.items() if k.startswith("supply_") and isinstance(v, bool)}
    assert all(keys[k] is True for k in SWITCHES)
    assert all(keys[k] is False for k in supply._VARIANTS)  # not measured yet


def test_with_its_switches_off_every_decision_is_the_one_of_enhanced_v3() -> None:
    v3 = make_agent_from({**STRATEGY, "name": "enhanced_v3"})
    off = apex(**OFF)
    obs = playing_obs()
    full = with_suppliers(obs, **{f"s{ladder(obs)[0].id}": -1})
    for tick, o in ((0, obs), (1, full), (2, full)):
        o = dataclasses.replace(o, tick=tick)
        assert list(off.actions(o)) == list(v3.actions(o))


def test_a_failure_inside_the_module_leaves_the_decision_to_the_base(monkeypatch: Any) -> None:
    agent = apex()
    v3 = make_agent_from({**STRATEGY, "name": "enhanced_v3"})
    obs = playing_obs()

    def broken(self: Any, obs: Observation) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(SupplyMixin, "_supply_observe", broken)
    assert list(agent.actions(obs)) == list(v3.actions(obs))
    assert agent._supply_errors == 1 and agent._supply_bypass is False


def test_a_second_game_with_the_same_object_is_played_like_the_first_game_of_a_new_one() -> None:
    """The live bot builds its strategy once and plays every round with it."""

    class Recorder:
        def __init__(self, agent: Any) -> None:
            self.agent, self.log = agent, []

        def actions(self, obs: Observation) -> Any:
            out = list(self.agent.actions(obs))
            self.log.append((obs.tick, out))
            return out

    def game(agent: Any, seed: int) -> list[Any]:
        world = random_world(seed, teams=3, ticks=45, balance=40_000)
        me, *others = list(world.balance)
        rec = Recorder(agent)
        rivals = {t: BaselineAgent(BaselineConfig.from_strategy(STRATEGY)) for t in others}
        result = play(world, {me: rec, **rivals}, seed=seed, rules=RULES, reveal_game_length=False)
        assert result.rejected_total == 0
        return rec.log

    kept = apex()
    first = game(kept, 5)
    assert any(orders(a) for _, a in first), "the first game signs contracts"
    assert kept._supply_known.premium, "and learns about the suppliers"
    second = game(kept, 6)
    assert second == game(apex(), 6)
    assert kept._supply_errors == 0


# --------------------------------------------------------------------------- the premium


def test_a_premium_is_offered_only_where_the_market_cannot_do_without_the_supplier() -> None:
    obs = playing_obs()
    agent = only("supply_learned_premium")
    v3 = make_agent_from({**STRATEGY, "name": "enhanced_v3"})
    by_id = obs.suppliers
    mine = orders(agent.actions(obs))
    theirs = orders(v3.actions(obs))
    assert mine and theirs
    market = agent._market_demand(obs) * agent.cfg.supply_prior_factor
    through = 0
    needed = set()
    for sup in ladder(obs):
        through += sup.capacity
        if through <= market:
            needed.add(sup.id)
    for o in mine:
        expected = agent.cfg.supply_premium_start if o.supplier_id in needed else 0
        assert o.price - by_id[o.supplier_id].price <= expected
    # enhanced_v3 pays its premium at every supplier its contention rule covers, needed or not.
    assert sum(o.price - by_id[o.supplier_id].price for o in theirs) >= sum(
        o.price - by_id[o.supplier_id].price for o in mine)


def test_a_lost_queue_raises_the_premium_there_and_room_to_spare_brings_it_down() -> None:
    agent = only("supply_learned_premium")
    obs = playing_obs()
    cheap, other = ladder(obs)[:2]
    agent.actions(obs)
    start = agent._supply_known.premium[cheap.id]
    lost = contract(obs, 9_001, cheap, signed=10, start=None)
    # One tick after signing it may only look queued (the live view can be a tick behind).
    agent.actions(dataclasses.replace(obs, tick=11, contracts=(lost,)))
    assert agent._supply_known.premium[cheap.id] == start
    agent.actions(dataclasses.replace(obs, tick=12, contracts=(lost,)))
    assert agent._supply_known.premium[cheap.id] == start + agent.cfg.supply_premium_step
    assert agent._supply_known.premium[other.id] == agent._supply_known.premium.get(other.id, 0)
    assert agent._supply_known.lost == {cheap.id: 1}
    # It is counted once, however long the contract stays queued.
    agent.actions(dataclasses.replace(obs, tick=13, contracts=(lost,)))
    assert agent._supply_known.premium[cheap.id] == start + agent.cfg.supply_premium_step
    # Never above the cap.
    for i in range(10):
        again = contract(obs, 9_100 + i, cheap, signed=20 + i, start=None)
        agent.actions(dataclasses.replace(obs, tick=22 + i, contracts=(again,)))
    assert agent._supply_known.premium[cheap.id] == agent.cfg.supply_premium_max
    # Orders that activate with room for the same order left behind them bring it down, one by one.
    level = agent._supply_known.premium[cheap.id]
    for i in range(agent.cfg.supply_premium_patience):
        won = contract(obs, 9_200 + i, cheap, signed=40 + i)
        agent.actions(dataclasses.replace(obs, tick=42 + i, contracts=(won,)))
    assert agent._supply_known.premium[cheap.id] == level - 1


def test_an_offer_stays_under_the_list_price_of_the_next_supplier_with_room() -> None:
    agent = only("supply_learned_premium")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    dearer = min(s.price for s in obs.suppliers.values() if s.price > cheap.price)
    agent._supply_known.premium[cheap.id] = agent.cfg.supply_premium_max + dearer  # absurdly high
    offer = agent._supply_offer(obs, cheap, 5, {}, renewal=False, duration=20)
    assert offer == max(cheap.price, dearer - agent.cfg.supply_value_margin)
    # Nothing dearer has room: the premium alone decides.
    full = with_suppliers(obs, **{f"s{s.id}": -1 for s in obs.suppliers.values() if s.id != cheap.id})
    agent._supply_known.premium[cheap.id] = 2
    assert agent._supply_offer(full, cheap, 5, {}, renewal=False, duration=20) == cheap.price + 2
    # No premium, no cap to apply.
    agent._supply_known.premium[cheap.id] = 0
    assert agent._supply_offer(obs, cheap, 5, {}, renewal=False, duration=20) == cheap.price


# --------------------------------------------------------------------------- renewing in place


def renewal_case(agent: ApexPredatorAgent) -> tuple[Observation, ContractInfo, SupplierInfo]:
    """A contract of ours one tick before its end at the cheapest supplier, which is full."""
    obs = dataclasses.replace(playing_obs(), tick=30)
    cheap = ladder(obs)[0]
    obs = with_suppliers(obs, **{f"s{cheap.id}": -1})
    ending = contract(obs, 7_001, cheap, signed=11, duration=20, qty=30)
    store = obs.my_store_ids[0]
    own = dict(obs.own)
    own[store] = dataclasses.replace(own[store], stock=10, price=40)
    return dataclasses.replace(obs, contracts=(ending,), own=own), ending, cheap


def test_a_contract_at_a_full_supplier_is_renewed_there_in_one_decision() -> None:
    agent = only("supply_swap_roll")
    obs, ending, cheap = renewal_case(agent)
    assert ending.end_tick - obs.tick == 1
    # Two ticks before its end nothing is ordered for it elsewhere: it stays in the pipeline.
    before = dataclasses.replace(obs, tick=obs.tick - 1)
    assert agent._retiring(before, ending, 2) is False
    actions = list(agent.actions(obs))
    assert ending.id in cancels(actions)
    successor = [o for o in orders(actions) if o.supplier_id == cheap.id and o.store_id == ending.store_id]
    assert successor and successor[0].qty <= ending.qty
    assert successor[0].duration >= agent.cfg.supply_swap_min_duration
    assert actions.index(CancelContract(ending.id)) < actions.index(successor[0])
    # The base would have ordered the successor where there is room two ticks early instead.
    v3 = only()
    assert v3._retiring(before, ending, 2) is True


def test_a_supplier_with_room_keeps_the_base_roll() -> None:
    agent = only("supply_swap_roll")
    obs, ending, cheap = renewal_case(agent)
    roomy = with_suppliers(obs, **{f"s{cheap.id}": 0})
    before = dataclasses.replace(roomy, tick=roomy.tick - 1)
    assert agent._retiring(before, ending, 2) is True


def test_a_request_of_ours_already_in_that_queue_takes_the_slot_first() -> None:
    agent = only("supply_swap_roll")
    obs, ending, cheap = renewal_case(agent)
    waiting = contract(obs, 7_002, cheap, signed=obs.tick - 1, qty=12, start=None)
    agent.actions(dataclasses.replace(obs, contracts=(ending, waiting)))
    swap = next(s for s in agent._supply_swaps if s.contract.id == ending.id)
    assert swap.units == ending.qty - waiting.qty and agent._supply_fed == {waiting.id}
    # One that does not fit in the slot, or offers less than the successor, does not get it.
    for other in (dataclasses.replace(waiting, qty=ending.qty + 1),
                  dataclasses.replace(waiting, price=swap.offer - 1)):
        agent = only("supply_swap_roll")
        agent.actions(dataclasses.replace(obs, contracts=(ending, other)))
        swap = next(s for s in agent._supply_swaps if s.contract.id == ending.id)
        assert swap.units == ending.qty and agent._supply_fed == set()


# --------------------------------------------------------------------------- waiting in the queue


def test_a_queued_contract_waits_longer_than_the_base_lets_it() -> None:
    obs = playing_obs()
    cheap = ladder(obs)[0]
    queued = contract(obs, 8_001, cheap, signed=10, duration=30, start=None)
    patient, base = only("supply_queue_wait"), only()
    patience = base.cfg.queue_patience_ticks
    waits = patient.cfg.supply_wait_ticks
    gone_patient = gone_base = None
    for tick in range(11, 11 + waits + patience + 3):
        o = dataclasses.replace(obs, tick=tick, contracts=(queued,))
        if gone_base is None and queued.id in cancels(base.actions(o)):
            gone_base = tick
        if gone_patient is None and queued.id in cancels(patient.actions(o)):
            gone_patient = tick
    assert gone_base == 11 + patience
    assert gone_patient == 10 + waits + patience


def test_waiting_stops_when_it_would_lock_too_much_cash_or_the_contract_is_about_to_end() -> None:
    obs = playing_obs()
    cheap = ladder(obs)[0]
    agent = only("supply_queue_wait")
    big = contract(obs, 8_002, cheap, signed=10, duration=30, qty=10_000, start=None)
    agent.actions(dataclasses.replace(obs, tick=11, contracts=(big,)))
    assert big.id not in agent._supply_waiting
    short = contract(obs, 8_003, cheap, signed=10, duration=agent.cfg.supply_wait_min_left, start=None)
    agent.actions(dataclasses.replace(obs, tick=11, contracts=(short,)))
    assert short.id not in agent._supply_waiting


def test_a_contract_that_activated_late_is_always_ended_a_tick_before_its_end() -> None:
    """The ticks it waited come back only if it is cancelled, and they are worth more than one delivery."""
    obs = dataclasses.replace(playing_obs(), tick=29)
    dear = ladder(obs)[-1]
    store = obs.my_store_ids[0]
    own = dict(obs.own)
    own[store] = dataclasses.replace(own[store], stock=0, price=40)  # nothing on the shelf to cover it
    late = contract(obs, 8_004, dear, signed=10, duration=20, qty=40, start=15)
    on_time = contract(obs, 8_005, dear, signed=10, duration=20, qty=40)
    for c, expected in ((late, True), (on_time, False)):
        o = dataclasses.replace(obs, contracts=(c,), own=own)
        assert (c.id in only("supply_queue_wait")._retire(o, set())) is expected
        assert c.id not in only()._retire(o, set())


# --------------------------------------------------------------------------- standing in line


def standing_case() -> tuple[ApexPredatorAgent, Observation]:
    """Every supplier cheaper than the first one that costs ``supply_standing_gain`` more is full."""
    agent = only("supply_learned_premium", "supply_standing_orders")
    obs = dataclasses.replace(playing_obs(), tick=40)
    cheap, *rest = ladder(obs)
    dear = next(s for s in rest if s.price >= cheap.price + agent.cfg.supply_standing_gain)
    obs = with_suppliers(obs, **{f"s{s.id}": -1 for s in obs.suppliers.values() if s.price < dear.price})
    return agent, obs


def test_units_bought_dear_get_a_request_in_the_queue_of_a_full_cheaper_supplier() -> None:
    agent, obs = standing_case()
    placed = orders(agent.actions(obs))
    full = {s.id for s in obs.suppliers.values() if s.free <= 0}
    bought = [o for o in placed if o.supplier_id not in full]
    requests = [o for o in placed if o.supplier_id in full]
    assert bought and requests
    assert len({o.store_id for o in requests}) == len(requests), "one request per store and decision"
    for request in requests:
        mine = [o for o in bought if o.store_id == request.store_id]
        gain = agent.cfg.supply_standing_gain
        assert all(o.duration <= agent.cfg.supply_dear_duration for o in mine if o.price >= request.price + gain)
        assert request.duration <= agent.cfg.supply_standing_duration
        total = sum(o.qty for o in mine)
        assert agent.cfg.min_order_qty <= request.qty <= max(agent.cfg.min_order_qty,
                                                             int(total * agent.cfg.supply_standing_piece))
        assert obs.suppliers[request.supplier_id].price == min(obs.suppliers[i].price for i in full)
    # Without the switch nothing is ever ordered where there is no room.
    plain = only("supply_learned_premium")
    assert all(o.supplier_id not in full for o in orders(plain.actions(obs)))


def test_a_standing_request_is_not_supply_until_it_has_capacity_and_is_not_a_lost_queue() -> None:
    agent, obs = standing_case()
    request = next(o for o in orders(agent.actions(obs)) if obs.suppliers[o.supplier_id].free <= 0)
    queued = ContractInfo(6_001, request.supplier_id, request.store_id, request.qty, request.price,
                          request.duration, None, obs.tick + request.duration, "QUEUED")
    for tick in (obs.tick + 1, obs.tick + 2, obs.tick + 3 + agent.cfg.queue_patience_ticks):
        o = dataclasses.replace(obs, tick=tick, contracts=(queued,))
        actions = agent.actions(o)
        assert queued.id not in cancels(actions), "it waits past the base's patience"
        assert agent._pipeline(o, [queued]) == 0
    assert agent._supply_known.lost == {}
    assert agent._supply_standing == {queued.id: request.supplier_id}
    # Once it has capacity it is a contract like any other.
    active = dataclasses.replace(queued, start_tick=obs.tick + 5, status="ACTIVE")
    o = dataclasses.replace(obs, tick=obs.tick + 6, contracts=(active,))
    agent.actions(o)
    assert agent._supply_standing == {} and agent._supply_known.stood == {request.supplier_id: 1}
    assert agent._pipeline(o, [active]) == active.qty


def test_a_supplier_where_requests_were_given_up_gets_no_more_of_them() -> None:
    agent, obs = standing_case()
    full = [s for s in obs.suppliers.values() if s.free <= 0]
    for s in full:
        agent._supply_known.stood_in_vain[s.id] = agent.cfg.supply_standing_failures
    assert agent._supply_stand_at(obs, {}, 20) is None
    agent._supply_known.stood[full[0].id] = 1
    stand = agent._supply_stand_at(obs, {}, 20)
    assert stand is not None and stand[0].id == full[0].id


# --------------------------------------------------------------------------- how long


def test_capital_tied_per_unit_of_flow_counts_every_prepaid_tick() -> None:
    agent = apex()
    obs = playing_obs()
    assert agent.cfg.roll_contracts and agent.cfg.min_roll_duration == 3
    # Rolled, D = 5: 5 + 5 before the first delivery, then 4, 3, 2; three deliveries per cycle.
    assert agent._supply_tied(obs, 5) == (5 + 5 + 4 + 3 + 2) / 3
    assert agent._supply_tied(obs, 3) == (3 + 3 + 2) / 1
    plain = apex(roll_contracts=False)
    # Left to run out, D = 3: 3 + 3, then 2, 1; two deliveries per cycle.
    assert plain._supply_tied(obs, 3) == (3 + 3 + 2 + 1) / 2


def test_short_of_capital_the_length_grows_with_the_capital_and_never_is_the_shortest() -> None:
    agent = only("supply_growth_duration")
    base = only()
    lengths = []
    for balance in (4_000, 10_000, 25_000, 60_000, 150_000, 5_000_000):
        obs = playing_obs(balance=balance)
        budget = int(balance * agent.cfg.max_cash_share)
        units = 150
        length = agent._duration(obs, units, budget)
        lengths.append(length)
        assert length is not None and agent.cfg.min_duration <= length <= obs.max_contract_duration
        if balance >= 5_000_000:
            assert length == base._duration(obs, units, budget) == obs.max_contract_duration
    assert lengths == sorted(lengths) and lengths[0] > agent.cfg.min_duration
    assert lengths[0] < lengths[-1]
    # The base, short of cash, buys as many units as it can for the shortest length.
    poor = playing_obs(balance=4_000)
    assert base._duration(poor, 150, 2_800) == base.cfg.min_duration


def test_without_what_it_needs_the_length_is_the_base_one() -> None:
    agent = only("supply_growth_duration")
    base = only()
    obs = playing_obs(balance=10_000)
    unknown = dataclasses.replace(
        obs, stores={i: dataclasses.replace(s, zone_ids=None) for i, s in obs.stores.items()})
    assert agent._duration(unknown, 150, 7_000) == base._duration(unknown, 150, 7_000)
    assert agent._supply_growth_length(unknown, 150, 7_000) is None


# --------------------------------------------------------------------------- the redesign from the real queues


def test_a_queue_book_counts_a_miss_at_every_lower_offer_and_a_win_at_every_higher_one() -> None:
    book = supply.QueueBook.empty(4)
    book.record(1, False, spare=False, memory=1.0)
    assert book.missed == [1, 1, 0, 0] and book.served == [0, 0, 0, 0]
    book.record(2, True, spare=False, memory=1.0)
    assert book.served == [0, 0, 1, 1]
    book.record(3, True, spare=True, memory=0.5)  # room left behind it: list price would have done
    assert book.served == [1, 1, 1.5, 1.5] and book.missed == [0.5, 0.5, 0, 0]
    book.record(9, False, spare=False, memory=1.0)  # beyond the cap: counted at the cap
    assert book.missed == [1.5, 1.5, 1, 1]


def test_the_offer_by_expected_saving_pays_only_what_the_queue_has_asked_for() -> None:
    agent = only("supply_learned_premium", "supply_saving_offer", "supply_tier_prior")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    # Not a supplier the market needs, nothing learned: list price.
    agent._supply_contested = frozenset()
    assert agent._supply_offer(obs, cheap, 5, {}, renewal=False, duration=20) == cheap.price
    # A contested one whose queue rejects list price every time and serves +1: +1.
    agent._supply_contested = frozenset({cheap.id})
    book = agent._supply_known.book[cheap.id] = supply.QueueBook.empty(agent.cfg.supply_premium_max + 1)
    for _ in range(12):
        book.record(0, False, spare=False, memory=1.0)
        book.record(1, True, spare=False, memory=1.0)
    dearer = min(s.price for s in obs.suppliers.values() if s.price > cheap.price)
    if dearer - agent.cfg.supply_value_margin > cheap.price:
        assert agent._supply_offer(obs, cheap, 5, {}, renewal=False, duration=8) == cheap.price + 1
    # A queue that serves list price as well: back to list price.
    for _ in range(40):
        book.record(0, True, spare=True, memory=agent.cfg.supply_memory)
    assert agent._supply_offer(obs, cheap, 5, {}, renewal=False, duration=8) == cheap.price
    # Never at or above the list price of the next supplier with room, however much list price misses.
    for _ in range(40):
        book.record(agent.cfg.supply_premium_max, False, spare=False, memory=1.0)
    offer = agent._supply_best_offer(obs, cheap, 5, 20, {}, renewal=False)
    assert offer is None or offer <= max(cheap.price, dearer - agent.cfg.supply_value_margin)


def test_no_order_where_no_offer_is_expected_to_save_anything() -> None:
    agent = only("supply_learned_premium", "supply_saving_offer")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    agent._supply_contested = frozenset({cheap.id})
    book = agent._supply_known.book[cheap.id] = supply.QueueBook.empty(agent.cfg.supply_premium_max + 1)
    for _ in range(50):
        book.record(agent.cfg.supply_premium_max, False, spare=False, memory=1.0)  # every offer misses
    for d in range(agent.cfg.supply_premium_max + 1):  # and nobody behind a miss is ever served
        agent._supply_known.waited_steps[(cheap.id, d)] = 500.0
    assert agent._supply_hazard(cheap.id, 0) < 0.01
    assert agent._supply_best_offer(obs, cheap, 5, 30, {}, renewal=False) is None


def test_a_request_that_missed_its_step_waits_by_the_learned_hazard() -> None:
    agent = only("supply_queue_wait", "supply_hazard_wait")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    long_one = contract(obs, 8_101, cheap, signed=10, duration=40, start=None)
    short_one = contract(obs, 8_102, cheap, signed=10, duration=6, start=None)
    o = dataclasses.replace(obs, tick=12, contracts=(long_one, short_one))
    # With the prior hazard a long request is worth its place in line, one about to end is not.
    assert agent._supply_worth_waiting(o, long_one) is True
    assert agent._supply_worth_waiting(dataclasses.replace(o, tick=14), short_one) is False
    # Where nobody behind a miss gets served, even the long one gives up.
    agent._supply_known.waited_steps[(cheap.id, 0)] = 400.0
    assert agent._supply_worth_waiting(o, long_one) is False


def test_waited_steps_and_late_service_are_learned_per_supplier() -> None:
    agent = only("supply_learned_premium", "supply_queue_wait", "supply_hazard_wait")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    queued = contract(obs, 8_201, cheap, signed=10, duration=30, start=None)
    for tick in (11, 12, 13):
        agent.actions(dataclasses.replace(obs, tick=tick, contracts=(queued,)))
    served = dataclasses.replace(queued, start_tick=14, status="ACTIVE")
    agent.actions(dataclasses.replace(obs, tick=14, contracts=(served,)))
    known = agent._supply_known
    assert known.waited_served[(cheap.id, 0)] == 1.0 and known.waited_steps[(cheap.id, 0)] == 14 - 10 - 1
    # Learned for its own offer only: a request at +1 there still starts from the prior.
    assert agent._supply_hazard(cheap.id, 1) == agent.cfg.supply_prior_hazard
    assert known.book[cheap.id].missed[0] > 0


def test_a_price_tier_is_contested_as_a_whole() -> None:
    agent = only("supply_learned_premium", "supply_tier_prior")
    obs = playing_obs()
    market = agent._market_demand(obs)
    agent._supply_set_priors(obs, market)
    by_price: dict[int, set[bool]] = {}
    for sup in obs.suppliers.values():
        by_price.setdefault(sup.price, set()).add(sup.id in agent._supply_contested)
    assert all(len(flags) == 1 for flags in by_price.values())


def test_an_order_at_a_contested_supplier_is_split_into_pieces_that_fit() -> None:
    agent = only("supply_learned_premium", "supply_split_orders")
    obs = playing_obs()
    cheap = ladder(obs)[0]
    agent._supply_contested = frozenset({cheap.id})
    piece = agent.cfg.supply_piece_units
    pieces = agent._supply_pieces(obs, cheap, 5 * piece + 3)
    assert sum(pieces) == 5 * piece + 3 and len(pieces) == min(agent.cfg.supply_max_pieces, 5)
    assert max(pieces) - min(pieces) <= 1
    assert agent._supply_pieces(obs, cheap, 2 * piece - 1) == [2 * piece - 1]  # too small to split
    agent._supply_contested = frozenset()
    assert agent._supply_pieces(obs, cheap, 5 * piece) == [5 * piece]  # nobody fights over it
    agent._supply_contested = frozenset({cheap.id})
    agent._contracts_signed = agent.cfg.contract_budget  # the game's allowance is nearly spent
    assert agent._supply_pieces(obs, cheap, 5 * piece) == [5 * piece]


def test_short_of_cash_every_store_gets_its_share_of_the_budget() -> None:
    agent = only("supply_fair_split")
    base = only()
    obs = playing_obs(balance=4_000)
    mine, theirs = orders(agent.actions(obs)), orders(base.actions(obs))
    assert mine and theirs
    round_ = agent._supply_round
    assert round_ is not None and round_[0] == obs.tick
    budget = round_[2]
    assert sum(o.cost for o in mine) <= budget  # it only shares out what the round has
    # Every store the base supplies is supplied, and none is left out that the base would supply.
    assert {o.store_id for o in theirs} <= {o.store_id for o in mine}
    # With plenty of cash nothing is held back: the same orders as the base.
    rich = playing_obs(balance=10_000_000)
    assert orders(only("supply_fair_split").actions(rich)) == orders(only().actions(rich))


def test_the_allowance_is_the_store_share_of_a_budget_that_binds() -> None:
    agent = only("supply_fair_split")
    obs = playing_obs()
    cheapest = min(s.price for s in obs.suppliers.values())
    agent._supply_round = (obs.tick, 100, 50 * cheapest * 10)  # half of what 100 units for 10 ticks cost
    assert agent._supply_store_allowance(obs, 25, 10, 10**9, 0) == 25 * 50 * cheapest * 10 // 100
    assert agent._supply_store_allowance(obs, 25, 10, 10**9, 1_000) == 25 * 50 * cheapest * 10 // 100 - 1_000
    assert agent._supply_store_allowance(obs, 25, 10, 7, 0) == 7  # never more than is left
    agent._supply_round = (obs.tick, 100, 100 * cheapest * 10)  # enough for everything
    assert agent._supply_store_allowance(obs, 25, 10, 10**9, 0) == 10**9


def test_the_ported_v4_length_rule_is_never_the_shortest_when_cash_allows_more() -> None:
    agent = only("supply_growth_duration", supply_growth_irr=True)
    obs = playing_obs(balance=6_000)
    budget = int(obs.balance * agent.cfg.max_cash_share)
    length = agent._duration(obs, 300, budget)
    assert length is not None and agent.cfg.min_duration <= length <= (obs.max_contract_duration or 50)
    rich = playing_obs(balance=10_000_000)
    assert agent._duration(rich, 300, int(rich.balance * agent.cfg.max_cash_share)) == only()._duration(
        rich, 300, int(rich.balance * agent.cfg.max_cash_share))
