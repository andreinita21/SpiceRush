"""The store auction on a virtual clock.

What the real auction does (AuctionService, SimulationEngine.auctionTick; docs/GAME_RULES.md
section 4) and how it is represented here:

  * A round lasts ``round_duration_s`` and the server publishes its state once per poll interval.
    The round is therefore cut into *slices* of one poll interval. Within a slice every bot sees
    the state published at the end of the previous slice; bids of the same slice are processed
    in random order (network latency decides who arrives first) against the true state.
  * A bot is asked for a bid when the round opens, whenever the published high bid or leader has
    changed, and once more in the last slice with ``final=True``. Bids placed in the last slice
    are never published before the round closes, which is why a last-moment bid cannot be answered.
    A bot that times its bids against the deadline (as the teams on the practice server do) may
    define ``auction_slice(index, slices)``: it is then told the slice and asked whenever it says so.
  * Every admitted attempt, accepted or not, starts the team's cooldown.
  * Bid validity and the award at closing follow the server: strictly above the high bid, within
    bounds, affordable, under the store cap, leader cannot raise; first price; with several rounds
    open at once (ZONE_PARALLEL) nothing is reserved, rounds close in descending order of their
    high bid and fall back to the next bidder who can still pay and hold a store.

Simplifications, stated so they are not mistaken for server behaviour: a bot's last-slice bid
always arrives in time (no late arrivals), and a bot can be asked at most once per slice.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import Agent, AuctionRules, RoundInfo, SetPrice
from spicebot.rules.engine import World
from spicebot.rules.formulas import GameParams
from spicebot.sim.adapter import apply, mask_membership, observe, shared_view

SEQUENTIAL = "SEQUENTIAL"
ZONE_PARALLEL = "ZONE_PARALLEL"
_VIRTUAL_EPOCH_MS = 1_800_000_000_000


@dataclass(slots=True)
class RoundRecord:
    round_id: int
    store_id: int
    high_bid: int
    leader: str | None
    winner: str | None
    price: int
    bids: int
    outcome: str


@dataclass(slots=True)
class AuctionResult:
    rounds: list[RoundRecord] = field(default_factory=list)
    paid: dict[str, int] = field(default_factory=dict)
    accepted_bids: dict[str, int] = field(default_factory=dict)
    refused_bids: dict[str, int] = field(default_factory=dict)
    agent_errors: dict[str, int] = field(default_factory=dict)

    @property
    def closing_bids(self) -> list[int]:
        return [r.high_bid for r in self.rounds]

    @property
    def closing_prices(self) -> dict[int, int]:
        return {r.store_id: r.high_bid for r in self.rounds}


def zone_batches(world: World, order: Sequence[int]) -> list[list[int]]:
    """Batches for ZONE_PARALLEL (GameService.calculateBatches): each store goes to its lowest-id
    zone; a batch left with a single store is merged into the next one (or the previous)."""
    assigned: set[int] = set()
    batches: list[list[int]] = []
    for zone in sorted(world.zones, key=lambda z: z.id):
        batch = [sid for sid in zone.store_ids if sid in world.stores and sid not in assigned]
        assigned.update(batch)
        if batch:
            batches.append(batch)
    leftover = [sid for sid in order if sid not in assigned]  # stores in no zone
    if leftover:
        batches.append(leftover)
    changed = True
    while changed and len(batches) > 1:
        changed = False
        for i, batch in enumerate(batches):
            if len(batch) == 1:
                target = i + 1 if i + 1 < len(batches) else i - 1
                batches[target].extend(batch)
                del batches[i]
                changed = True
                break
    return batches


def run_auction(
    world: World,
    agents: Mapping[str, Agent],
    rules: AuctionRules,
    rng: random.Random,
    *,
    strategy: str = SEQUENTIAL,
    reveal_game_length: bool = True,
    membership_known: bool = True,
    beliefs: GameParams | None = None,
) -> AuctionResult:
    """Auction every store of ``world`` (which must not have started playing) among ``agents``.

    Mutates ``world``: winners become owners and pay their bid. Agents whose ``auction_bid`` or
    ``actions`` raises are counted in ``agent_errors`` and treated as silent for that call.

    With ``membership_known=False`` bots learn which zones a store serves only when its round
    opens, as on a server whose map carries no geometry. ``beliefs`` are the rule parameters the
    bots are shown while they bid (``None`` = the world's own): a server that does not announce
    its settings leaves a bot with its priors during the auction as during the game.
    """
    result = AuctionResult(
        paid=dict.fromkeys(agents, 0),
        accepted_bids=dict.fromkeys(agents, 0),
        refused_bids=dict.fromkeys(agents, 0),
        agent_errors=dict.fromkeys(agents, 0),
    )
    order = list(world.stores)
    rng.shuffle(order)  # the server iterates a hash set: effectively a random order
    batches = zone_batches(world, order) if strategy == ZONE_PARALLEL else [[sid] for sid in order]
    slices = max(1, round(rules.round_duration_s * 1000 / rules.poll_interval_ms))
    cooldown = max(1, math.ceil(rules.bid_cooldown_ms / rules.poll_interval_ms))
    zone_names = {sid: tuple(z.name for z in world.zones if sid in z.store_ids) for sid in world.stores}
    teams = list(agents)
    auctioned: set[int] = set()
    opened: set[int] = set()  # stores whose round has opened
    clock = 0  # slices since the auction began; cooldowns carry over between rounds
    ready_at = dict.fromkeys(agents, 0)
    next_round_id = 1

    def owned(team: str) -> int:
        return sum(1 for s in world.stores.values() if s.owner == team)

    for batch in batches:
        ends_at = _VIRTUAL_EPOCH_MS + (clock + slices) * rules.poll_interval_ms
        round_ids = {sid: next_round_id + i for i, sid in enumerate(batch)}
        next_round_id += len(batch)
        high = dict.fromkeys(batch, 0)
        leader: dict[int, str | None] = dict.fromkeys(batch)
        bids: dict[int, list[tuple[int, int, str]]] = {sid: [] for sid in batch}  # (amount, sequence, team)
        visible = {sid: (0, None) for sid in batch}
        seen: dict[tuple[str, int], tuple[int, str | None]] = {}
        sequence = 0
        opened.update(batch)
        view = shared_view(world) if membership_known else mask_membership(shared_view(world), opened)
        closing = result.closing_bids
        closing_prices = result.closing_prices

        for s in range(slices):
            final = s == slices - 1
            open_rounds = tuple(
                RoundInfo(
                    round_ids[sid],
                    world.stores[sid].name,
                    sid,
                    world.stores[sid].capacity,
                    zone_names[sid],
                    visible[sid][0],
                    visible[sid][1],
                    ends_at,
                )
                for sid in batch
            )
            attempts: list[tuple[str, int, int]] = []
            rng.shuffle(teams)
            for team in teams:
                if ready_at[team] > clock + s:
                    continue  # still cooling down: the server would answer 429
                # A real bot has a clock (every round publishes when it ends). An agent that defines
                # ``auction_slice(index, slices)`` is told which slice this is and may ask to be
                # consulted now although nothing changed: a bid timed against the deadline.
                clock_hook = getattr(agents[team], "auction_slice", None)
                awake = False
                if clock_hook is not None:
                    try:
                        awake = bool(clock_hook(s, slices))
                    except Exception:
                        result.agent_errors[team] += 1
                rounds = list(open_rounds)
                if len(rounds) > 1:
                    rng.shuffle(rounds)
                obs = None
                for rnd in rounds:
                    sid = rnd.store_id
                    assert sid is not None
                    state = visible[sid]
                    if not (final or s == 0 or awake or seen.get((team, sid)) != state):
                        continue
                    seen[(team, sid)] = state
                    if obs is None:
                        obs = observe(
                            world,
                            team,
                            auction=rules,
                            phase=PHASE_AUCTION,
                            open_rounds=open_rounds,
                            rounds_closed=len(auctioned),
                            auctioned_store_ids=auctioned,
                            closing_bids=closing,
                            closing_prices=closing_prices,
                            reveal_game_length=reveal_game_length,
                            shared=view,
                            beliefs=beliefs,
                        )
                    try:
                        amount = agents[team].auction_bid(obs, rnd, final=final)
                    except Exception:
                        result.agent_errors[team] += 1
                        amount = None
                    if amount is not None:
                        attempts.append((team, sid, amount))
                        break  # one attempt per cooldown window
            for team, sid, amount in attempts:
                ready_at[team] = clock + s + cooldown
                valid = (
                    isinstance(amount, int)
                    and not isinstance(amount, bool)
                    and rules.min_bid <= amount <= rules.max_bid
                    and owned(team) < rules.max_stores_per_team
                    and amount > high[sid]
                    and leader[sid] != team
                    and world.balance[team] >= amount
                )
                if valid:
                    high[sid], leader[sid] = amount, team
                    sequence += 1
                    bids[sid].append((amount, sequence, team))
                    result.accepted_bids[team] += 1
                else:
                    result.refused_bids[team] += 1
            visible = {sid: (high[sid], leader[sid]) for sid in batch}
        clock += slices

        # Closing: descending high bid, earliest leading bid first on ties; fall back within a round.
        tops = {sid: max(bids[sid], key=lambda b: (b[0], -b[1]), default=None) for sid in batch}

        def close_key(sid: int, tops: dict[int, tuple[int, int, str] | None] = tops) -> tuple[int, int]:
            top = tops[sid]
            return (-top[0], top[1]) if top else (0, 1 << 60)

        for sid in sorted(batch, key=close_key):
            winner, price, skipped = None, 0, False
            for amount, _, team in sorted(bids[sid], key=lambda b: (-b[0], b[1])):
                if owned(team) < rules.max_stores_per_team and world.balance[team] >= amount:
                    winner, price = team, amount
                    break
                skipped = True
            if winner is not None:
                world.balance[winner] -= price
                world.stores[sid].owner = winner
                result.paid[winner] += price
            outcome = (
                "NO_BIDS"
                if not bids[sid]
                else "NO_WINNER"
                if winner is None
                else "FALLBACK"
                if skipped
                else "HIGH_BIDDER"
            )
            result.rounds.append(
                RoundRecord(
                    round_ids[sid], sid, high[sid], leader[sid], winner, price, len(bids[sid]), outcome
                )
            )
            auctioned.add(sid)

        # Between rounds bots may act; during the auction only price changes are legal.
        view = shared_view(world) if membership_known else mask_membership(shared_view(world), opened)
        for team in agents:
            obs = observe(
                world,
                team,
                auction=rules,
                phase=PHASE_AUCTION,
                rounds_closed=len(auctioned),
                auctioned_store_ids=auctioned,
                closing_bids=result.closing_bids,
                closing_prices=result.closing_prices,
                reveal_game_length=reveal_game_length,
                shared=view,
                beliefs=beliefs,
            )
            try:
                actions = [a for a in agents[team].actions(obs) if isinstance(a, SetPrice)]
            except Exception:
                result.agent_errors[team] += 1
                continue
            apply(world, team, actions)
    return result
