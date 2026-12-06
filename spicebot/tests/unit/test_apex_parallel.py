"""`apex_predator`, module ``parallel`` (src/spicebot/strategy/apex/parallel.py): the auction with
several rounds open together. The mathematics and the measurements are in docs/apex/parallel.md.

What is checked here: the lot schedule is the server's, the module is silent wherever it has no
business (its switch off, one round at a time, no published map), a second auction starts from
nothing, one sealed bid per lot and nothing before the final call, what a closed round teaches,
and that a bid is weighed against the lots still to come.
"""

from __future__ import annotations

import dataclasses
import itertools
import random
from typing import Any

from arena.fastsim import expand_roster, play_one

from conftest import make_settings
from sim_harness import auction_observation, round_for
from spicebot.core.model import AuctionRules, Observation, RoundInfo
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction, zone_batches
from spicebot.sim.mapgen import MapSpec, generate_map
from spicebot.strategy.apex.auction import AuctionMixin
from spicebot.strategy.apex.parallel import ParallelMixin, Sale, _curve, _lots, _read, _Seen
from spicebot.strategy.apex.pricing import PricingMixin
from spicebot.strategy.apex.supply import SupplyMixin
from spicebot.strategy.apex_predator import ApexPredatorAgent, ApexPredatorConfig
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent
from spicebot.strategy.registry import make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 2, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy
TEAMS = ("Me", "B", "C", "D", "E", "F")


class WithoutParallel(AuctionMixin, PricingMixin, SupplyMixin, EnhancedV3Agent):
    """`apex_predator` without this module: what it must be equal to wherever the module is silent."""


def apex(**settings: Any) -> ApexPredatorAgent:
    agent = make_agent_from({**STRATEGY, "name": "apex_predator", "apex_predator": {
        **STRATEGY["apex_predator"], **settings}})
    assert isinstance(agent, ApexPredatorAgent)
    return agent


def without_parallel() -> WithoutParallel:
    return WithoutParallel(ApexPredatorConfig.from_strategy(STRATEGY))


def city(members: dict[int, tuple[int, ...]], populations: dict[int, int] | None = None,
         owners: dict[int, str] | None = None, balances: dict[str, int] | None = None) -> World:
    """A map given as zone -> stores (a store named under two zones serves both)."""
    owners = owners or {}
    stores = sorted({sid for ids in members.values() for sid in ids})
    return World(
        P,
        playing_ticks=500,
        zones=[Zone(z, f"Z{z}", (populations or {}).get(z, 400), ids) for z, ids in members.items()],
        stores=[Store(sid, f"S{sid}", 1000, owners.get(sid), P.initial_rating) for sid in stores],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances=balances or dict.fromkeys(TEAMS, 100_000),
    )


def town(seed: int) -> World:
    """A map of the organizers' generator for six teams."""
    game_map = generate_map(MapSpec.from_organizers(len(TEAMS)), random.Random(seed))
    zones, stores, suppliers = game_map.fresh(P.initial_rating)
    return World(P, playing_ticks=500, zones=zones, stores=stores, suppliers=suppliers,
                 balances=dict.fromkeys(TEAMS, 100_000))


class Rival:
    """Bids a fixed share of its cash at the final call on the store with the most people around
    it, and nothing else: enough of a market for the module to learn from."""

    name = "rival"

    def __init__(self, share: float) -> None:
        self.share = share

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if not final or len(obs.my_store_ids) >= 2:
            return None

        def people(r: RoundInfo) -> int:
            return sum(obs.zones[z].population for z in obs.stores[r.store_id].zone_ids or ())

        best = max(obs.open_rounds, key=lambda r: (people(r), -r.round_id))
        amount = int(self.share * obs.balance)
        return amount if best.round_id == rnd.round_id and amount > rnd.high_bid else None

    def actions(self, obs: Observation) -> list[Any]:
        return []


class Recorder:
    """Passes every question to the agent and keeps (stores open, store, final call, answer)."""

    def __init__(self, agent: Any) -> None:
        self.agent = agent
        self.name = agent.name
        self.asked: list[tuple[tuple[int, ...], int | None, bool, int | None]] = []

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        amount = self.agent.auction_bid(obs, rnd, final=final)
        open_now = tuple(sorted(r.store_id for r in obs.open_rounds if r.store_id is not None))
        self.asked.append((open_now, rnd.store_id, final, amount))
        return amount

    def actions(self, obs: Observation) -> list[Any]:
        return []


def auction(world: World, me: Any, strategy: str = ZONE_PARALLEL, *, seed: int = 1,
            membership_known: bool = True) -> Recorder:
    recorder = Recorder(me)
    agents: dict[str, Any] = {"Me": recorder}
    agents.update({team: Rival(0.2 + 0.1 * i) for i, team in enumerate(TEAMS[1:])})
    run_auction(world, agents, RULES, random.Random(seed), strategy=strategy, reveal_game_length=False,
                membership_known=membership_known)
    return recorder


# ---------------------------------------------------------------------------- the schedule


def test_the_lots_are_the_servers_each_store_with_its_lowest_zone_and_no_lot_of_one_store() -> None:
    # Store 3 serves zones 1 and 2 and opens with zone 1; zone 4 has one store, which joins the lot before it.
    world = city({1: (1, 2, 3), 2: (3, 4, 5), 3: (6, 7), 4: (8,)})
    assert _lots(auction_observation(world, "Me", rules=RULES)) == [(1, 2, 3), (4, 5), (6, 7, 8)]
    # A lot of one store in the middle joins the next one (zone 2 is left with store 3 alone).
    world = city({1: (1, 2), 2: (2, 3), 3: (4, 5), 4: (6, 7)})
    assert _lots(auction_observation(world, "Me", rules=RULES)) == [(1, 2), (4, 5, 3), (6, 7)]
    # Zone ids decide the order, not the order in which the map lists them.
    world = city({7: (1, 2), 3: (3, 4)})
    assert _lots(auction_observation(world, "Me", rules=RULES)) == [(3, 4), (1, 2)]


def test_the_lots_agree_with_the_simulated_server_on_generated_maps() -> None:
    for seed in range(8):
        world = town(seed)
        mine = _lots(auction_observation(world, "Me", rules=RULES))
        theirs = zone_batches(world, list(world.stores))
        assert [sorted(lot) for lot in mine] == [sorted(lot) for lot in theirs], seed


# ---------------------------------------------------------------------------- where it is silent


def test_with_its_switch_off_every_answer_is_the_one_of_the_strategy_without_it() -> None:
    for seed in (1, 2):
        off = auction(town(seed), apex(parallel_plan=False), seed=seed)
        plain = auction(town(seed), without_parallel(), seed=seed)
        assert off.asked == plain.asked, seed
        assert any(amount is not None for *_, amount in off.asked), "the comparison saw bids"


def auction_switches(on: bool) -> dict[str, bool]:
    """Every on/off switch of the module ``auction`` (one round at a time), all set to ``on``."""
    return {key: on for key, value in STRATEGY["apex_predator"].items()
            if key.startswith("auction_") and isinstance(value, bool)}


def test_with_the_auction_module_on_too_rounds_open_together_are_bid_as_with_this_module_alone() -> None:
    # AuctionMixin comes first in the class order and overrides _choose_bid too: it must hand every
    # question of a zone-parallel auction to this module untouched, whatever its own switches say.
    for seed in (1, 2, 7, 8):
        both = auction(town(seed), apex(**auction_switches(True)), seed=seed)
        alone = auction(town(seed), apex(**auction_switches(False)), seed=seed)
        assert both.asked == alone.asked, seed
        assert any(amount is not None for *_, amount in both.asked)


def test_with_the_auction_module_on_too_a_whole_parallel_game_is_the_same() -> None:
    def play(spec: dict[str, Any]) -> list[tuple[Any, ...]]:
        roster = [{"kind": "spicebot", "label": "Focus"},
                  *[{"kind": "opponent", "name": n, "label": n}
                    for n in ("kelly_bidder", "shark", "price_warrior", "supply_baron", "claude_plan", "monopolist")]]
        seats = expand_roster(roster)
        for seat in seats:
            if seat["entry"] == "Focus":
                seat["spec"] = spec
        rec = play_one({"index": 0, "series": 0, "seed": "par-auction", "map_seed": "par-auction", "seats": seats,
                        "params": {"map": "generated", "playingTicks": 60, "auctionStrategy": ZONE_PARALLEL,
                                   "auctionRoundDurationSeconds": 2, "announceLength": False}})
        assert rec["error"] is None, rec["error"]
        return [(r["team"], r["rank"], r["score"], r["stores"], r["paid"], r["sold"], r["rejected"], r["errors"])
                for r in rec["rows"]]

    alone = play({"kind": "spicebot", "strategy": "apex_predator", "modules": ["parallel"]})
    both = play({"kind": "spicebot", "strategy": "apex_predator", "modules": ["parallel", "auction"],
                 "set": auction_switches(True)})
    assert both == alone
    focus = next(row for row in alone if row[0] == "Focus")
    assert focus[3] >= 1 and focus[6] == 0 and focus[7] == 0


def test_one_round_at_a_time_is_left_to_the_strategy_below() -> None:
    on = auction(town(3), apex(), SEQUENTIAL, seed=3)
    plain = auction(town(3), without_parallel(), SEQUENTIAL, seed=3)
    assert on.asked == plain.asked
    assert on.agent.parallel_sales == [], "nothing is learned where the module does not decide"


def test_without_a_published_map_the_strategy_below_decides() -> None:
    on = auction(town(4), apex(), seed=4, membership_known=False)
    plain = auction(town(4), without_parallel(), seed=4, membership_known=False)
    assert on.asked == plain.asked


def test_at_the_cap_or_with_rounds_that_do_not_fit_the_schedule_it_does_not_decide() -> None:
    world = city({1: (1, 2, 3), 2: (4, 5, 6), 3: (7, 8, 9)}, owners={7: "Me", 8: "Me"})
    agent = apex()
    rounds = tuple(round_for(world, sid, round_id=sid) for sid in (1, 2, 3))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds)
    assert agent._par_look(obs, rounds[0]) is None, "two stores owned: no slot left"
    # Rounds of two different lots open together: not the mechanism this module reasons about.
    world = city({1: (1, 2, 3), 2: (4, 5, 6), 3: (7, 8, 9)})
    rounds = (round_for(world, 1, round_id=1), round_for(world, 4, round_id=2))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds)
    assert apex()._par_look(obs, rounds[0]) is None
    # A later lot open while an earlier store was never auctioned: the same.
    rounds = tuple(round_for(world, sid, round_id=sid) for sid in (4, 5, 6))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds, rounds_closed=2, auctioned=(1, 2))
    assert apex()._par_look(obs, rounds[0]) is None


# ---------------------------------------------------------------------------- a new auction


def test_a_second_auction_with_the_same_agent_is_bid_exactly_like_a_first_one() -> None:
    veteran = apex()
    first = auction(town(5), veteran, seed=5)
    assert veteran.parallel_sales, "the first auction taught it something"
    assert any(amount is not None for *_, amount in first.asked)
    again = auction(town(6), veteran, seed=6)
    fresh = auction(town(6), apex(), seed=6)
    assert again.asked == fresh.asked
    assert veteran.parallel_sales == fresh.agent.parallel_sales


def test_a_new_first_lot_is_a_new_auction_even_if_nothing_closed_before() -> None:
    # Maps with stores to spare: with a first store at risk the protections of the strategy below
    # decide and this module builds nothing (with 6 stores for 6 teams it would never look).
    agent = apex()
    members = {z: tuple(range(10 * z + 1, 10 * z + 7)) for z in range(1, 5)}
    world = city(members)
    rounds = tuple(round_for(world, sid, round_id=i) for i, sid in enumerate(members[1], 1))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds)
    assert not agent._first_store_at_risk(obs)
    agent.auction_bid(obs, rounds[0], final=True)
    assert agent._par_lots == [members[z] for z in sorted(members)] and set(agent._par_seen) == set(members[1])
    others = {z: tuple(range(100 * z + 1, 100 * z + 6)) for z in range(1, 6)}
    other = city(others)
    rounds = tuple(round_for(other, sid, round_id=i) for i, sid in enumerate(others[1], 1))
    agent.auction_bid(auction_observation(other, "Me", rules=RULES, open_rounds=rounds), rounds[0], final=False)
    assert agent._par_lots == [others[z] for z in sorted(others)] and set(agent._par_seen) == set(others[1])


# ---------------------------------------------------------------------------- the sealed bid


class Watched(ApexPredatorAgent):
    """`apex_predator` that notes, for every answer, whether this module took the decision."""

    def __init__(self) -> None:
        super().__init__(ApexPredatorConfig.from_strategy(STRATEGY))
        #: (stores open, final call, answer, decided here, first store at risk) per question.
        self.answers: list[tuple[tuple[int, ...], bool, int | None, bool, bool]] = []
        self.decided = False

    def _par_look(self, obs: Observation, rnd: RoundInfo) -> Any:
        outlook = super()._par_look(obs, rnd)
        self.decided = outlook is not None
        return outlook

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self.decided = False
        at_risk = self._first_store_at_risk(obs)
        amount = super().auction_bid(obs, rnd, final=final)
        open_now = tuple(sorted(r.store_id for r in obs.open_rounds if r.store_id is not None))
        self.answers.append((open_now, final, amount, self.decided, at_risk))
        return amount


def test_it_bids_once_per_lot_at_the_final_call_and_within_its_means() -> None:
    for seed in (7, 8):
        world = town(seed)
        agent = Watched()
        auction(world, agent, seed=seed)
        ours = [(lot, final, amount) for lot, final, amount, decided, _ in agent.answers if decided and amount is not None]
        assert ours, seed
        assert all(final for _, final, _ in ours), "nothing is shown before the final call"
        lots = [lot for lot, *_ in ours]
        assert len(lots) == len(set(lots)), "one bid per lot"
        # Where it did not decide, a first store was at risk (its protections bid early on purpose)
        # or the strategy below took a question this module does not answer.
        assert all(at_risk for _, final, amount, decided, at_risk in agent.answers
                   if not decided and amount is not None and not final), seed
        bids = [amount for _, _, amount, _, _ in agent.answers if amount is not None]
        assert all(RULES.min_bid <= amount <= RULES.starting_balance for amount in bids)
        assert 1 <= len(world.stores_of("Me")) <= RULES.max_stores_per_team
        assert world.balance["Me"] >= 0


def one_lot_open(members: dict[int, tuple[int, ...]], populations: dict[int, int], *, balance: int = 100_000,
                 **settings: Any) -> tuple[ApexPredatorAgent, list[int | None]]:
    """The final call of the first of ``members``' lots for a team that already owns one store
    (bought in an earlier, closed lot): the module decides, no first store is at risk."""
    world = city({0: (91, 92), **members}, {0: 300, **populations}, owners={91: "Me", 92: "B"},
                 balances={**dict.fromkeys(TEAMS, 100_000), "Me": balance})
    agent = apex(**{"parallel_spare_stores": 0.0, **settings})
    rounds = tuple(round_for(world, sid, round_id=i) for i, sid in enumerate(members[min(members)], 1))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds, rounds_closed=2, auctioned=(91, 92),
                              closing_bids=(20_000, 20_000))
    answers = [agent.auction_bid(obs, r, final=True) for r in rounds]
    assert agent._par_outlook is not None, "the module took the decision"
    return agent, answers


EARLY = ({1: (1, 2, 3), 2: tuple(range(11, 17)), 3: tuple(range(21, 27))}, {1: 200, 2: 2000, 3: 2000})


def test_no_bid_of_the_plan_leaves_less_than_the_cash_floor() -> None:
    _, answers = one_lot_open({1: (1, 2, 3)}, {1: 3000}, parallel_capital_worth=0.0, parallel_cash_floor=0.0)
    assert max(a or 0 for a in answers) > 100_000 - 10_000, "without the floor it bids all but the seed money"
    _, answers = one_lot_open({1: (1, 2, 3)}, {1: 3000}, parallel_capital_worth=0.0, parallel_cash_floor=0.1)
    assert 0 < max(a or 0 for a in answers) <= 100_000 - 10_000


def test_on_a_map_without_stores_to_spare_it_stands_aside() -> None:
    # 18 stores for 6 teams of 2: 1.5 stores per slot. The same map with 9 teams has 1.0: every store
    # is sold, the first store is the protections' and the module would choose only the second.
    members = {z: tuple(range(10 * z + 1, 10 * z + 7)) for z in range(1, 4)}
    for teams, decides in ((TEAMS, True), ((*TEAMS, "G", "H", "I"), False)):
        world = city(members, balances=dict.fromkeys(teams, 100_000))
        agent = apex()
        rounds = tuple(round_for(world, sid, round_id=i) for i, sid in enumerate(members[1], 1))
        obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds)
        assert agent._par_spare(obs, RULES) is decides, teams
        if not decides:
            assert agent._par_look(obs, rounds[0]) is None
            plain = without_parallel()
            assert [agent.auction_bid(obs, r, final=True) for r in rounds] == [
                plain.auction_bid(obs, r, final=True) for r in rounds]


def test_a_store_is_weighed_against_the_lots_still_to_come() -> None:
    # The same lot of three plain stores, once before two lots of far better ones and once as the last lot.
    answers = [one_lot_open(*EARLY)[1], one_lot_open({1: (1, 2, 3)}, {1: 200})[1]]
    waiting, closing = (max((a for a in row if a is not None), default=0) for row in answers)
    assert closing > 0, "the last lot is bid on: nothing better is coming"
    assert waiting < closing, "with better lots ahead the plain store is worth less of the cash"
    assert all(sum(a is not None for a in row) <= 1 for row in answers)


def test_without_a_store_on_the_last_lot_the_protections_bid_not_the_plan() -> None:
    # The last lot, no store yet, rivals hold most of the map: a first store is at risk, so the
    # adaptive protections decide (this module stands aside), and they bid rather than keep the cash.
    world = city({1: (1, 2), 2: (3, 4, 5)}, owners={1: "B", 2: "C"})
    agent = apex()
    rounds = tuple(round_for(world, sid, round_id=sid) for sid in (3, 4, 5))
    obs = auction_observation(world, "Me", rules=RULES, open_rounds=rounds, rounds_closed=2, auctioned=(1, 2),
                              closing_bids=(30_000, 30_000))
    answers = [agent.auction_bid(obs, r, final=True) for r in rounds]
    assert agent._par_outlook is None
    assert sum(a is not None for a in answers) == 1


def test_cash_short_of_working_capital_is_worth_more_only_when_asked() -> None:
    plain, short = apex(parallel_capital_worth=0.0), apex(parallel_capital_worth=4.0)
    need = 30_000.0
    assert plain._par_cash_worth(12_345.0, need) == 12_345.0 * plain.cfg.parallel_cash_value
    assert short._par_cash_worth(0.0, need) == 0.0
    slope = short._par_cash_worth(1.0, need) - short._par_cash_worth(0.0, need)
    assert abs(slope - (short.cfg.parallel_cash_value + 4.0)) < 1e-3, "the first credits are worth the most"
    assert short._par_cash_worth(2 * need, need) - short._par_cash_worth(need, need) == need, "face value once covered"
    # The bid of a team with little cash is lower when cash short of working capital counts more.
    _, usual = one_lot_open(*EARLY, balance=40_000, parallel_capital_worth=0.0, parallel_cash_floor=0.0)
    _, careful = one_lot_open(*EARLY, balance=40_000, parallel_capital_worth=10.0, parallel_cash_floor=0.0)
    assert max(a or 0 for a in careful) < max(a or 0 for a in usual)


# ---------------------------------------------------------------------------- what rivals have shown


def test_a_closed_round_teaches_what_rivals_bid_unless_our_own_bid_hid_it() -> None:
    world = city({1: (1, 2, 3, 4), 2: (5, 6, 7)}, owners={2: "B", 3: "Me", 4: "Me"})
    agent = apex()
    # Store 1: nobody bid. Store 2: a rival's 300 in view was topped at 900. Store 3: our sealed 500
    # was the highest. Store 4: our early 400 stood.
    agent._par_seen = {
        1: _Seen(0, 0.5, 1000.0),
        2: _Seen(0, 0.6, 1000.0, visible=300),
        3: _Seen(0, 0.7, 1000.0, sealed=500),
        4: _Seen(0, 0.8, 1000.0, visible=400, ours=True),
    }
    obs = auction_observation(world, "Me", rules=RULES, rounds_closed=4, auctioned=(1, 2, 3, 4))
    obs = dataclasses.replace(obs, closing_prices={1: 0, 2: 900, 3: 500, 4: 400})
    agent._par_learn(obs)
    assert agent.parallel_sales == [
        Sale(0, 0.5, 0.0, False, 0.0),
        Sale(0, 0.6, 0.3, False, 0.9),
        Sale(0, 0.8, 0.4, True, 0.0),
    ]
    unbid, topped, stood = agent.parallel_sales
    assert unbid.rival == 0.0 and topped.rival == 0.9
    assert stood.rival is None, "our own bid in view kept rivals from showing theirs"
    assert agent._par_seen == {}


def test_the_curve_of_rival_prices_is_a_chance_that_rises_with_the_bid() -> None:
    pairs = [(0.0, 2.0), (0.5, 1.0), (1.0, 1.0)]  # half the rounds unbid, the others at 0.5 and 1.0 units
    exact = _curve(pairs, 0.0)
    assert exact[0] == 0.5, "entry 0: nobody bids at all"
    assert all(a <= b for a, b in itertools.pairwise(exact)) and exact[-1] == 1.0
    assert _read(exact, 400, 1000.0) == 0.5 and _read(exact, 750, 1000.0) == 0.75 and _read(exact, 1500, 1000.0) == 1.0
    spread = _curve(pairs, 0.2)
    assert spread[0] == 0.5 and spread[-1] == 1.0
    assert 0.5 < _read(spread, 450, 1000.0) < 0.75, "a price paid stands for prices around it"
    assert _read(spread, 300, 1000.0) == 0.5 and _read(spread, 1250, 1000.0) == 1.0
    assert _read(exact, 10, 0.0) == 1.0, "rivals without cash cannot bid"
    assert _curve([], 0.2) == [0.0] * len(exact)


def test_before_anything_has_closed_a_better_placed_store_is_expected_to_draw_more_bids() -> None:
    agent = apex()
    plain, prize = agent._par_curve(0.2, None), agent._par_curve(0.9, None)
    assert plain[0] > prize[0], "a plain store is more often left alone"
    # Once rounds have closed they count for more than the assumption.
    agent.parallel_sales = [Sale(0, 0.9, 0.0, False, 0.0)] * 30
    assert agent._par_curve(0.9, None)[0] > 0.8
    # A store nobody bids on at the final call is compared only with stores that were in that state.
    agent.parallel_sales = [Sale(0, 0.9, 0.5, False, 0.7)] * 30
    assert agent._par_curve(0.9, False)[0] == prize[0]
    assert agent._par_curve(0.9, True, 0.5)[0] < 0.1, "bids in view were topped every time"


def test_customers_are_counted_over_which_neighbours_find_an_owner() -> None:
    world = city({1: (1, 2, 3)}, {1: 600}, owners={2: "B"})
    agent = apex()
    obs = auction_observation(world, "Me", rules=RULES)
    shared = agent.cfg.contested_worth
    assert agent._par_customers(obs, {1}, {}) == 600 / 2 * shared
    assert agent._par_customers(obs, {1}, {3: 1.0}) == 600 / 3 * shared
    half = agent._par_customers(obs, {1}, {3: 0.5})
    assert abs(half - 0.5 * (600 / 2 + 600 / 3) * shared) < 1e-9
    alone = city({1: (1, 2)}, {1: 600})
    obs = auction_observation(alone, "Me", rules=RULES)
    assert agent._par_customers(obs, {1}, {}) == 600.0, "a zone to ourselves counts in full"
    assert agent._par_customers(obs, {1}, {2: 0.5}) == 0.5 * 600 + 0.5 * 300 * shared


def test_everything_the_module_adds_to_the_agent_carries_its_name() -> None:
    added = {name for name in vars(ParallelMixin) if not name.startswith("__")}
    assert added - {"_choose_bid", "cfg"} == {name for name in added if name.startswith("_par_")}
    agent = apex()
    state = set(vars(agent)) - set(vars(without_parallel()))
    assert all(name.startswith(("_par_", "parallel_")) for name in state), sorted(state)
