"""`4:44_comeback`, first named `enhanced_v4` (src/spicebot/strategy/enhanced_v4.py): `gemini-carbon` with a cash-poor start that
grows faster, a first store that is at risk only when rivals can outbid all our cash, and bids
shaded to what the auction has shown (docs/EXPERIMENTS.md, E47)."""

from __future__ import annotations

from dataclasses import replace

from conftest import make_settings
from sim_harness import auction_observation, round_for
from spicebot.api.contract import PHASE_PLAYING
from spicebot.core.model import AuctionRules, Observation, SubmitContract
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import observe
from spicebot.strategy.enhanced_v4 import ALIAS, NAME, EnhancedV4Agent
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.gemini_carbon import GeminiCarbonAgent
from spicebot.strategy.registry import STRATEGIES, make_agent, make_agent_from

P = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
STRATEGY = make_settings(profile="simulation").strategy
OFF = {  # every setting of 4:44_comeback back to gemini-carbon's own
    "growth_start": False,
    "cash_risk": False,
    "shade_to_market": False,
    "evidence_premium": 0,
    "evidence_tightens": False,
    "parallel_seed_share": 0.025,
    "rating_weight": 0.5,
    "max_cash_share": 0.7,
}


def make_v4(**overrides: object) -> EnhancedV4Agent:
    table = {**STRATEGY, "name": NAME, NAME: {**STRATEGY[NAME], **overrides}}
    agent = make_agent_from(table)
    assert isinstance(agent, EnhancedV4Agent)
    return agent


def carbon(**overrides: object) -> GeminiCarbonAgent:
    table = {**STRATEGY, "name": "gemini-carbon", "gemini-carbon": {**STRATEGY["gemini-carbon"], **overrides}}
    agent = make_agent_from(table)
    assert type(agent) is GeminiCarbonAgent
    return agent


def lone_stores(populations: dict[int, int], teams: int = 3, owners: dict[int, str] | None = None) -> World:
    """Every store alone in its own zone; teams T0, T1, ..."""
    owners = owners or {}
    return World(
        P,
        playing_ticks=500,
        zones=[Zone(i, f"Z{i}", pop, (i,)) for i, pop in populations.items()],
        stores=[Store(i, f"S{i}", 1000, owners.get(i), P.initial_rating) for i in populations],
        suppliers=[Supplier(1, "only", 20, 50_000)],
        balances={f"T{i}": 100_000 for i in range(teams)},
    )


def two_store_shop(balance: int) -> Observation:
    """Tick 0 of a game in which we own a large and a small store and have ``balance`` credits."""
    w = World(
        P,
        playing_ticks=500,
        zones=[Zone(1, "Big", 600, (1,)), Zone(2, "Small", 300, (2,)), Zone(3, "Theirs", 500, (3,))],
        stores=[
            Store(1, "Big", 2000, "T0", 3.0),
            Store(2, "Small", 2000, "T0", 3.0),
            Store(3, "Rival", 2000, "T1", 3.0),
        ],
        suppliers=[Supplier(1, "Cheap", 18, 5_000), Supplier(2, "Dear", 21, 5_000)],
        balances={"T0": balance, "T1": 50_000},
    )
    return observe(w, "T0", auction=RULES, phase=PHASE_PLAYING)


# --------------------------------------------------------------------------- the strategy itself


def test_it_is_the_strategy_in_use_and_its_switches_are_on() -> None:
    assert (NAME, ALIAS) == ("4:44_comeback", "enhanced_v4")
    assert {NAME, ALIAS} <= set(STRATEGIES) and STRATEGY["name"] == NAME
    assert type(make_agent_from(STRATEGY)) is EnhancedV4Agent and make_agent_from(STRATEGY).name == NAME
    cfg = make_v4().cfg
    assert cfg.growth_start and cfg.cash_risk and cfg.shade_to_market
    assert (cfg.evidence_premium, cfg.risk_margin_rounds) == (2, 3)
    assert carbon().cfg.evidence_premium == 0, "the premium on evidence is enhanced_v4's, not gemini-carbon's"
    # No early seed bids in zone-parallel batches (E47); gemini-carbon keeps its own.
    assert cfg.parallel_seed_share == 0.0 and carbon().cfg.parallel_seed_share == 0.025
    # What the replay of the real games favoured (E48); the strategies underneath keep theirs.
    assert (cfg.evidence_tightens, cfg.rating_weight, cfg.max_cash_share) == (True, 0.65, 0.9)
    assert (carbon().cfg.rating_weight, carbon().cfg.max_cash_share) == (0.5, 0.7)


def test_both_names_select_it_and_the_first_name_carries_settings_from_the_environment() -> None:
    by_alias = make_agent_from({**STRATEGY, "name": ALIAS})
    assert type(by_alias) is EnhancedV4Agent and by_alias.name == NAME
    assert by_alias.cfg == make_v4().cfg
    # SPICEBOT_STRATEGY__ENHANCED_V4__LATE_GUARD=0.5 arrives as a table under the first name
    # (an environment variable's name cannot hold the colon) and is read over the named table.
    for name in (NAME, ALIAS):
        tuned = make_agent_from({**STRATEGY, "name": name, ALIAS: {"late_guard": 0.5}})
        assert isinstance(tuned, EnhancedV4Agent)
        assert tuned.cfg.late_guard == 0.5 and tuned.cfg.snipe_prior == make_v4().cfg.snipe_prior
    live = make_agent(make_settings({"strategy": {"name": NAME}}, profile="simulation"))
    assert isinstance(live, FallbackAgent) and live.name == NAME


def test_only_the_methods_meant_to_change_are_replaced() -> None:
    meant = {"__init__", "actions", "_price_plan", "_duration", "_order", "_pressed", "_first_store_at_risk", "_single_bid"}
    inherited = {name for klass in GeminiCarbonAgent.__mro__ for name in vars(klass)}
    own = {n for n, v in vars(EnhancedV4Agent).items() if callable(v) or isinstance(v, staticmethod)}
    assert own & inherited <= meant, sorted((own & inherited) - meant)


def test_with_its_switches_off_it_plays_like_gemini_carbon() -> None:
    plain, same = carbon(), make_v4(**OFF)
    for balance in (6_000, 200_000):
        shop = two_store_shop(balance)
        assert list(same.actions(shop)) == list(plain.actions(shop))
    w = lone_stores(dict.fromkeys(range(1, 21), 1000))
    obs = auction_observation(w, "T0", rules=RULES)
    rnd = round_for(w, 1, high_bid=2_000, leader="T1")
    assert same.auction_bid(obs, rnd, final=True) == plain.auction_bid(obs, rnd, final=True)


# --------------------------------------------------------------------------- 1. the cash-poor start


def orders(agent: GeminiCarbonAgent, obs: Observation) -> list[SubmitContract]:
    return [a for a in agent.actions(obs) if isinstance(a, SubmitContract)]


def test_a_cash_poor_start_takes_the_length_with_the_best_return_and_supplies_both_stores() -> None:
    shop = two_store_shop(6_000)
    before = orders(make_v4(growth_start=False), shop)
    after = orders(make_v4(), shop)
    # As gemini-carbon: the shortest contract, and all the cash to the first store.
    assert {o.duration for o in before} == {3} and {o.store_id for o in before} == {1}
    # Now: a longer contract for fewer units, in both stores, the larger one getting more.
    assert len({o.duration for o in after}) == 1 and 4 <= after[0].duration <= 8
    units = {sid: sum(o.qty for o in after if o.store_id == sid) for sid in (1, 2)}
    assert units[1] > units[2] > 0
    assert sum(o.qty for o in after) < sum(o.qty for o in before)
    assert sum(o.cost for o in after) <= 6_000


def test_with_cash_for_every_unit_the_contracts_are_the_usual_ones() -> None:
    shop = two_store_shop(400_000)
    assert orders(make_v4(), shop) == orders(make_v4(growth_start=False), shop)


def test_the_return_on_cash_prefers_five_ticks_to_three_when_goods_are_scarce() -> None:
    agent = make_v4()
    obs = two_store_shop(6_000)
    # 3 ticks for 100 units a tick against 5 ticks for 60: the fewer units sell dearer (45 against 39).
    short = agent._return_on_cash(obs, 3, 19, 39.0)
    long = agent._return_on_cash(obs, 5, 19, 45.0)
    assert 0 < short < long
    assert agent._return_on_cash(obs, 5, 19, 10.0) < 0, "a unit that sells below what it cost returns nothing"


# --------------------------------------------------------------------------- 2. the first store at risk


def first_round(teams: int, stores: int = 40, **changes: object) -> Observation:
    w = lone_stores(dict.fromkeys(range(1, stores + 1), 500), teams=teams)
    obs = auction_observation(w, "T0", rules=RULES, open_rounds=(round_for(w, 1),))
    return replace(obs, **changes) if changes else obs


def test_teams_that_sit_in_the_lobby_do_not_put_the_first_store_at_risk() -> None:
    obs = first_round(20, team_count=27)  # 20 teams in the standings, 27 counted in the lobby
    assert carbon()._first_store_at_risk(obs), "52 free slots for 39 stores still to come"
    # 19 rivals with our cash and 7 unlisted teams could take 26 of the 39 rounds still to come.
    assert make_v4()._outbidders(obs) == 26
    assert not make_v4()._first_store_at_risk(obs)


def test_the_first_store_is_at_risk_when_rivals_with_our_cash_leave_fewer_than_three_rounds_to_spare() -> None:
    w = lone_stores(dict.fromkeys(range(1, 41), 500), teams=20)

    def after(unsold: int) -> Observation:  # that many rounds closed without a buyer: every rival keeps all its cash
        closed = tuple(range(2, 2 + unsold))
        return auction_observation(w, "T0", rules=RULES, rounds_closed=unsold, auctioned=closed, open_rounds=(round_for(w, 1),))

    agent = make_v4()
    assert agent._outbidders(after(17)) == 19
    assert not agent._first_store_at_risk(after(17)), "22 rounds to come, 19 rivals who can outbid us: 3 to spare"
    assert agent._first_store_at_risk(after(18)), "21 rounds to come: 2 to spare"
    assert carbon()._first_store_at_risk(after(2)), "the adaptive rule: 38 free slots for 37 stores to come"
    assert not agent._first_store_at_risk(after(2))


def test_rivals_that_have_spent_their_cash_or_filled_their_slots_do_not_count() -> None:
    w = lone_stores(dict.fromkeys(range(1, 41), 500), teams=20, owners={2: "T1", 3: "T1", 4: "T2"})
    w.balance["T1"], w.balance["T2"] = 100_000, 60_000  # T1 has no slot left, T2 less cash than we have
    obs = auction_observation(w, "T0", rules=RULES, rounds_closed=3, auctioned=(2, 3, 4), open_rounds=(round_for(w, 1),))
    assert make_v4()._outbidders(obs) == 17


def test_with_rounds_open_together_the_adaptive_rule_decides() -> None:
    w = lone_stores(dict.fromkeys(range(1, 41), 500), teams=20)
    batch = auction_observation(w, "T0", rules=RULES, open_rounds=(round_for(w, 1), round_for(w, 2, round_id=2)))
    batch = replace(batch, team_count=27)
    assert carbon()._first_store_at_risk(batch) and make_v4()._first_store_at_risk(batch)


def test_without_standings_the_adaptive_rule_decides() -> None:
    obs = first_round(20, team_count=27, standings=())
    assert make_v4()._outbidders(obs) is None
    assert make_v4()._first_store_at_risk(obs) == carbon()._first_store_at_risk(obs)


# --------------------------------------------------------------------------- 3. the bid the auction asks for


def bid(
    populations: dict[int, int], *, sold_for: int | None = None, high_bid: int = 2_000, **overrides: object
) -> int | None:
    """Our final bid on store 1 with a rival's ``high_bid`` in view, after stores 15-19 closed at ``sold_for``."""
    sold = dict.fromkeys(range(15, 20), "T1") if sold_for is not None else {}
    w = lone_stores(populations, owners=sold)
    w.balance["T1"] = 90_000
    obs = auction_observation(w, "T2", rules=RULES, rounds_closed=len(sold), auctioned=tuple(sold),
                              closing_bids=tuple([sold_for] * len(sold)) if sold_for is not None else ())
    if sold_for is not None:
        obs = replace(obs, closing_prices=dict.fromkeys(sold, sold_for))
    agent = make_v4(tie_spread=0, value_bid_share=0, cap_at_rival_cash=False, **overrides)
    return agent.auction_bid(obs, round_for(w, 1, high_bid=high_bid, leader="T1"), final=True)


EQUAL = dict.fromkeys(range(1, 21), 1000)
CEILING = 48_500  # (100,000 - 3,000) * 0.5 among equals: what enhanced_v2 and gemini-carbon bid


def test_with_plenty_of_equal_stores_to_come_the_bid_is_the_price_to_beat_plus_a_cover() -> None:
    assert bid(EQUAL, shade_to_market=False) == CEILING
    blind = bid(EQUAL)
    assert blind is not None and 2_000 * 1.05 < blind < CEILING
    # Once comparable stores have closed at 10,000 the cover stops at 1.15 times that.
    shown = bid(EQUAL, sold_for=10_000)
    assert shown is not None and 2_000 * 1.05 < shown < blind
    assert bid(EQUAL, sold_for=10_000, snipe_prior=0.0) <= 2_940 + 0.35 * (1.15 * 47_000 - 2_940)
    # No cover at all (and no last-moment bids expected): the price to beat.
    bare = bid(EQUAL, sold_for=10_000, late_guard=0.0, snipe_prior=0.0)
    assert bare is not None and 2_000 * 1.05 <= bare < 3_000
    assert shown > bare


def test_the_cover_grows_as_the_stores_about_as_good_run_out() -> None:
    scarce = dict.fromkeys(range(1, 21), 300) | {1: 1000, 2: 1000, 3: 1000}
    alone = dict.fromkeys(range(1, 21), 300) | {1: 1000}
    plenty, few, none = bid(EQUAL, sold_for=10_000), bid(scarce, sold_for=10_000), bid(alone, sold_for=10_000)
    assert plenty is not None and few is not None and none is not None
    assert plenty < few < none
    assert none <= 0.7 * 97_000, "never above enhanced_v2's ceiling for one of two slots"


def test_a_bid_in_view_above_the_cover_is_answered_up_to_the_ceiling_and_no_further() -> None:
    assert bid(EQUAL, sold_for=10_000, high_bid=30_000) == 31_500  # visible_markup over it
    assert bid(EQUAL, sold_for=10_000, high_bid=47_000) == CEILING
    assert bid(EQUAL, sold_for=10_000, high_bid=CEILING) is None


def test_a_closing_price_counts_before_the_owner_is_known_and_an_owner_without_a_price_does_not() -> None:
    """The live bot reads a closed round's price at once and the store's owner a moment later."""
    w = lone_stores(EQUAL, owners=dict.fromkeys(range(15, 20), "T1"))
    sold = tuple(range(15, 20))
    obs = auction_observation(w, "T2", rules=RULES, rounds_closed=5, auctioned=sold, closing_bids=(10_000,) * 5)
    known = replace(obs, closing_prices=dict.fromkeys(sold, 10_000))
    ownerless = replace(known, stores={sid: replace(s, owner=None) for sid, s in known.stores.items()})
    priceless = replace(obs, closing_prices={})
    agent = make_v4()
    agent._note_closed(known)
    prior = agent._prior_rate(known)
    with_prices = agent._expected_price(known, 1, prior)
    assert with_prices < prior * 1000, "five comparable stores at 10,000 pull the estimate down from 47,000"
    assert agent._expected_price(ownerless, 1, prior) == with_prices
    assert agent._expected_price(priceless, 1, prior) == prior * 1000, "owners without prices say nothing"


def test_the_cover_is_whole_where_comparable_stores_closed_above_the_bid_in_view() -> None:
    """Five equal stores, each seen at its final call with 2,000 in view, then closed."""
    def after(closed_at: int) -> tuple[float, int | None]:
        agent = make_v4(tie_spread=0, value_bid_share=0, cap_at_rival_cash=False)
        w = lone_stores(EQUAL)
        w.balance["T1"] = 90_000
        done: list[int] = []
        for sid in range(15, 20):
            obs = auction_observation(w, "T2", rules=RULES, rounds_closed=len(done), auctioned=tuple(done),
                                      closing_bids=tuple([closed_at] * len(done)))
            obs = replace(obs, closing_prices=dict.fromkeys(done, closed_at))
            agent.auction_bid(obs, round_for(w, sid, high_bid=2_000, leader="T1", round_id=sid), final=True)
            w.stores[sid].owner = "T1"
            done.append(sid)
        obs = auction_observation(w, "T2", rules=RULES, rounds_closed=5, auctioned=tuple(done), closing_bids=(closed_at,) * 5)
        obs = replace(obs, closing_prices=dict.fromkeys(done, closed_at))
        amount = agent.auction_bid(obs, round_for(w, 1, high_bid=2_000, leader="T1"), final=True)
        return agent._late_jumps(obs, 1), amount

    quiet, quiet_bid = after(2_000)      # every round closed at the bid that was in view
    sniped, sniped_bid = after(30_000)   # every round closed far above it
    prior = make_v4().cfg.snipe_prior
    assert quiet < prior < sniped and sniped > 0.85
    assert quiet_bid is not None and sniped_bid is not None
    # Where rounds close at the bid in view, a little over it; where they are sniped, about what
    # the sniped stores cost (the estimate still leans on the prior of 47,000), under the ceiling.
    assert quiet_bid < 10_000 and 30_000 < sniped_bid < CEILING


def test_a_supplier_where_we_lost_the_queue_gets_the_premium_even_with_room_to_spare() -> None:
    """From tick 2 gemini-carbon offers list price to a supplier with twice the room it needs."""
    w = World(
        P,
        playing_ticks=500,
        zones=[Zone(1, "Ours", 600, (1,)), Zone(2, "Theirs", 3000, (2,))],
        stores=[Store(1, "Ours", 2000, "T0", 3.0), Store(2, "Rival", 2000, "T1", 3.0)],
        suppliers=[Supplier(1, "Cheap", 18, 5_000), Supplier(2, "Dear", 22, 5_000)],
        balances={"T0": 200_000, "T1": 200_000},
    )
    while w.tick < 5:
        w.step()
    obs = observe(w, "T0", auction=RULES, phase=PHASE_PLAYING)

    def offer(agent: GeminiCarbonAgent) -> int:
        placed, _ = agent._order(obs, 1, 40, 10, 10**9, {}, {}, 1.0, 10**9)
        return next(o.price for o in placed if isinstance(o, SubmitContract) and o.supplier_id == 1)

    assert offer(make_v4()) == 18, "room to spare and no queue lost: the list price"
    burnt = make_v4()
    burnt._queue_lost[1] = obs.tick - 3
    assert offer(burnt) == 18 + 2, "a queue lost there three ticks ago: the premium on evidence"
    stale = make_v4()
    stale._queue_lost[1] = obs.tick - 51
    assert offer(stale) == 18, "evidence older than evidence_memory no longer counts"
    untouched = make_v4(evidence_tightens=False)
    untouched._queue_lost[1] = obs.tick - 3
    assert offer(untouched) == 18, "switched off: as gemini-carbon"


def test_the_queues_lost_in_one_game_are_forgotten_when_the_next_one_starts() -> None:
    """The live bot keeps one agent for every round of the competition."""
    agent = make_v4()
    late = replace(two_store_shop(50_000), tick=480)
    agent.actions(late)
    agent._queue_lost[1] = 470
    assert agent._pressed(late, 1) and agent._premium(late, 1) == 2
    fresh = two_store_shop(50_000)  # tick 0 of the next game, same agent
    assert not agent._pressed(fresh, 1), "a tick before the loss is not evidence"
    agent.actions(fresh)
    assert agent._queue_lost == {} and agent._premium(fresh, 1) == agent.cfg.queue_premium
