# Vision: what the monopolist and shark bots do, and what to bring into SpiceBot

Status: **proposal, nothing implemented**. The SpiceBot strategy and `config/defaults.toml` are unchanged on this branch.
Branch `spicebot-vision` starts from `arena`, which adds the arena (`spicebot/arena/`) and the
`monopolist` bot (`src/spicebot/sim/opponents/challengers.py`). Measured on 5 December 2026.

## TL;DR

- In long games, `monopolist` beats SpiceBot. The reason is the auction, not the shop: it pays 2–3× more
  for its stores (≈40–50% of the budget against ≈15–25%) and gets better ones. Those are stores in zones
  with few or no rivals, so it starts with more customers (489 against 383 in a typical 300-tick field)
  and keeps them for the whole game.
- SpiceBot runs its stores at least as well: about the same price (42.0 against 43.3), more units sold per
  customer, and the least waste of any bot. It just buys two average stores in crowded zones.
- The monopolist **bot** should not be entered as it is. It collapses when several teams play the same
  way, it has a small DNQ rate, and it has none of SpiceBot's safety logic. Its **idea** is worth taking:
  value a store by the exclusivity it gives, and pay more when the game is long.
- `shark` (section 7) is dangerous **to SpiceBot**, not strong in general. Its early jump bid takes the
  best store before SpiceBot's final-call bid, which is capped at 35% of cash, can answer. Remove shark
  from a field and SpiceBot's percentile rises from 0.43 to 0.64 at 300 ticks. As a strategy of its own,
  shark is fragile: last-placed-level in 20-team fields and in fields with other aggressive bidders. Of its
  three ideas, only one is worth taking: a big first-store budget, which switch B already covers. Putting
  most of the money into one store, and bidding early with a big jump, add nothing or do harm.
- The proposal below adds three switches to the adaptive strategy, **all off by default**:
  - A: monopolist's exclusivity bonus;
  - B: cash shares that grow with game length, which also covers shark's big first-store budget;
  - C: a guard against bidding wars, the weakness both bots share.

  Each one is tested on its own first, in the simulator, then on the real server through the arena.

## 1. What the monopolist does

Source: `src/spicebot/sim/opponents/challengers.py`, the `_Challenger` base class and `class Monopolist`.

### Auction

1. **Customers a store can expect.** For every zone the store serves: the zone's population divided by
   1 + the expected number of rivals in that zone. A store already owned by someone counts as 1 rival.
   A store still to be auctioned counts as the chance that it finds an owner, which is
   `(open slots of all teams) / (stores still to come)`. This is the same idea as SpiceBot's `_appeal`.
2. **What the store is worth over the game:**
   `value = customers × peak profit per customer per tick × game length × monopoly multiplier`.
   The profit uses the believed demand curve and the supplier price, including the extra cost of rolling
   contracts. The game length is `playingTicks` if it is known, otherwise 120. The value is capped by
   shelf capacity.
3. **The monopoly multiplier,** the heart of the bot (`Monopolist._value_multiplier`). It looks at each
   zone the store serves, skips zones where a rival already owns a store, and takes the best case:

   | Situation in the zone | Multiplier |
   |---|---|
   | We own the other stores and none are left to auction (this store **completes** a monopoly) | **2.5** |
   | No rival there and no store left to auction (nobody can join any more) | **2.0** |
   | A two-store zone with no rival yet (one more store and it is ours) | **1.6** |
   | Anything else | 1.0 |

4. **Bid ceiling:** `min(cash share × spendable cash, 0.45 × value)`.
   - The cash share is **0.50** for the first store and **0.45** for the second; 15% of cash is held back.
   - With no store, and 3 rounds or fewer left (or fewer rounds than storeless rivals + 1), it bids up to
     85% of its cash. That is its only DNQ protection.
5. **Which stores it skips:** stores below 70% of the best value still to come, unless stores are short.
6. **Timing:** it bids only at the final call, when rivals can't answer. It aims 10% above the median of
   the last 5 closing prices, capped at its ceiling.

### Operations

These are shared by all six challengers:
- prices set from the believed demand curve, never below cost + 8%;
- in a monopoly zone the price is **never undercut** (`price_factor = 1.0`);
- contracts sized to the free shelf room;
- contracts rolled two ticks before they end and cancelled one tick before;
- 1 credit over list price at contested suppliers.

None of this is better than what SpiceBot does. The difference is the auction.

## 2. The evidence

All numbers come from the arena's simulator, which is SpiceBot's own engine, validated against the server
(E2). The setup is the Default map (24 stores, 8 zones), the documented parameters and a budget of
100,000. The "focus" seat is played in turn by SpiceBot, SpiceBot with bigger shares, or monopolist,
against **the same rivals on the same seeds**. Each cell has 36 games, played as series of 3 games on the
same map. Win = the share of games finished first. Pctile = 1 − (rank − 1)/(teams − 1), so 1.00 means
first and 0 means last.

| Field | Ticks | SpiceBot (today) | SpiceBot 80/50 | monopolist |
|---|---|---|---|---|
| 8 evaluation bots | 50 | 42% · 0.81 | 17% · 0.62 | **61% · 0.93** |
| 8 evaluation bots | 150 | 0% · 0.29 | 14% · 0.51 | **56% · 0.79** |
| 8 evaluation bots | 300 | 3% · 0.26 | 11% · 0.46 | **25% · 0.65** |
| 20 teams | 50 | 6% · 0.80 | 19% · 0.86 | **42% · 0.89** |
| 20 teams | 150 | 3% · 0.56 | 0% · 0.73 | **56% · 0.89** |
| 20 teams | 300 | 0% · 0.46 | 8% · 0.73 | **22% · 0.82** |
| 5 challengers (claude, gemini, shark, price_warrior, supply_baron) | 50 | 14% · 0.68 | **58% · 0.88** | 28% · 0.70 |
| 5 challengers | 150 | 6% · 0.44 | **36% · 0.78** | 36% · 0.76 |
| 5 challengers | 300 | 8% · 0.43 | **39% · 0.74** | 28% · 0.67 |
| 3 other monopolists in the field | 50 | 25% · 0.73 | **58% · 0.85** | 8% · 0.43 |
| 3 other monopolists in the field | 150 | 6% · 0.41 | **31% · 0.72** | 28% · 0.58 |
| 3 other monopolists in the field | 300 | 8% · 0.48 | **17% · 0.75** | 19% · 0.50 |

"SpiceBot 80/50" is SpiceBot with only `share_first = 0.8` and `share_next = 0.5`. It is not a proposal.
It just shows how much of the gap comes from cash shares alone.

DNQ: SpiceBot had 0 in every cell. Monopolist had 3% in one cell (150 ticks, 3 other monopolists).

### Where the money goes

300 ticks, all six challengers plus SpiceBot, 48 games:

| Bot | Share of budget paid for stores | Customers at the start of play | Average price | Units sold per customer per tick | Units wasted | Win rate |
|---|---|---|---|---|---|---|
| monopolist | 39% | **489** | 43.3 | 0.485 | 549 | 38% |
| shark | 41% | 435 | 43.3 | 0.481 | 644 | 12% |
| SpiceBot | **17%** | 383 | 42.0 | **0.538** | **150** | 4% |

On the real server (today's arena matches, 300 ticks), the best store SpiceBot bought was on average
**the 9th best** on the map, ranked by population per store slot. Monopolist and shark almost always
had one of the top 3.

### Cash shares alone

40 matched games per cell; win rate and average rank:

| Field | Ticks | 35% / 25% (today) | 60% / 40% | 80% / 50% |
|---|---|---|---|---|
| All 6 challengers | 50 | 40% · 1.95 | 53% · 1.73 | **68% · 1.43** |
| All 6 challengers | 150 | 5% · 3.52 | 7% · 2.92 | **30% · 2.05** |
| All 6 challengers | 300 | 5% · 4.10 | 25% · 2.88 | **35% · 2.45** |
| 8 evaluation bots | 50 | **30% · 2.98** | 25% · 3.50 | 20% · 3.45 |
| 8 evaluation bots | 300 | 3% · 7.20 | 7% · 5.62 | **15% · 4.97** |
| 4 monopolists + 2 kelly | 50 | **75% · 1.57** | 70% · 1.80 | 60% · 1.98 |
| 4 monopolists + 2 kelly | 300 | 25% · 3.25 | 28% · 3.25 | **33% · 2.85** |

`value_bid_share` (0.25 → 0.5) changed nothing at 300 ticks, because there the cash share is the cap that
binds.

### What this says

1. **Exclusivity is the lever.** Customers at the start of play decide a long game, and the cheapest
   way to get them is a zone nobody else can enter.
2. **Paying more only helps in long games.** In 50-tick games against the evaluation bots, the cautious
   35% / 25% is still the best of the three share levels.
3. **The idea falls apart when everyone plays it.** Monopolists bid each other up for the same zones,
   and the extra money buys nothing. Among hackathon teams who read the same manual, "pay for good stores"
   is an obvious strategy, so a guard against bidding wars is needed.

## 3. How SpiceBot bids today

| Step | Where | What it does |
|---|---|---|
| Customers a store can expect | `strategy/baseline.py` `_appeal`, `strategy/adaptive.py` `_appeal` (547) | Zone population over 1 + expected rivals. The adaptive version also counts zone-mates not yet announced and visible bids in parallel rounds. |
| Quality | `baseline.py` `_quality`, `adaptive.py` `_quality` (573) | This store's appeal relative to the best still obtainable, **capped at 1.0** |
| Usual ceiling | `baseline.py` `auction_bid` (79–124) | `spendable × share × quality`, where share = `share_first` (0.35) or `share_next` (0.25), and spendable = cash − working-capital reserve (at most 30% of cash, `max_reserve_share`) |
| Value cap | `adaptive.py` `_worth` / `_store_value` (469–491) | At most `value_bid_share` (0.25) × the store's expected profit over the game |
| First store under threat | `adaptive.py` `_first_store_pressure`, `_first_store_bid` (310–393) | Raises the ceiling toward all cash when a DNQ becomes possible (E13, E25) |
| Rival cash cap | `adaptive.py` `_within_rival_cash` | Never more than the richest rival with a free slot could answer |
| Timing | `baseline.py` `_sealed_target`, `adaptive.py` `_sealed_target` (451) | Final call: one step over the visible bid, or 1.2 × what recently won in the last moment |

## 4. Gap analysis

| Element | SpiceBot | monopolist | Keep or take |
|---|---|---|---|
| Expected customers with expected rivals | yes, more refined (unannounced zone-mates, parallel rounds) | yes, simpler | **keep SpiceBot's** |
| Exclusivity bonus | none: a store that closes a zone counts the same as one in a crowded zone, once the rivals are counted | ×1.6 / ×2.0 / ×2.5 | **take** (switch A) |
| Cash share | 0.35 / 0.25 × quality | 0.50 / 0.45 | **take, scaled by game length** (switch B) |
| Value cap | 0.25 × value | 0.45 × value × multiplier | multiply SpiceBot's value by the same bonus (switch A) |
| Guard against bidding wars | none | none (this is where it fails) | **new** (switch C) |
| DNQ protection | thorough (E13, E25, `first_store_protection`) | crude (85% of cash in the last 3 rounds) | **keep SpiceBot's** |
| Operations | rolling, rating-aware prices, waste trimming | simpler | **keep SpiceBot's**; check monopoly pricing (D) |

## 5. Integration design

All new settings go in `[strategy.adaptive]` in `config/defaults.toml`, with neutral defaults, so the
current behaviour is unchanged until a value is set. The frozen `baseline` stays untouched; every change
lives in `strategy/adaptive.py`, as for the earlier additions.

### Switch A: exclusivity bonus

New settings, where 1.0 means off:

```toml
monopoly_bonus_complete = 1.0   # store completes a zone we would then own alone (monopolist: 2.5)
monopoly_bonus_closed   = 1.0   # no rival in the zone and nothing left to auction there (monopolist: 2.0)
monopoly_bonus_pair     = 1.0   # two-store zone with no rival yet (monopolist: 1.6)
monopoly_share_cap      = 0.6   # the bonus never lifts the usual cash share above this
```

A new method in `AdaptiveAgent`:

```python
def _monopoly_bonus(self, obs: Observation, rnd: RoundInfo) -> float:
    """How much more this store is worth because of the exclusivity it gives (1.0 = none)."""
    if max(self.cfg.monopoly_bonus_complete, self.cfg.monopoly_bonus_closed, self.cfg.monopoly_bonus_pair) <= 1.0:
        return 1.0
    unseen = self._unseen_neighbours(obs)        # a zone may still get stores we have not seen
    by_name = {z.name: z for z in obs.zones.values()}
    best = 1.0
    for name in rnd.zone_names:
        zone = by_name.get(name)
        if zone is None or unseen.get(zone.id, 0.0) >= self.cfg.unseen_store_threshold:
            continue
        others = [s for s in zone.store_ids if s != rnd.store_id and s in obs.stores]
        if any(obs.stores[s].owner not in (None, obs.me) for s in others):
            continue                              # a rival is already there
        mine = any(obs.stores[s].owner == obs.me for s in others)
        open_left = [s for s in others if obs.stores[s].owner is None and s not in obs.auctioned_store_ids]
        if not open_left:
            best = max(best, self.cfg.monopoly_bonus_complete if mine else self.cfg.monopoly_bonus_closed)
        elif len(others) <= 1:
            best = max(best, self.cfg.monopoly_bonus_pair)
    return best
```

Where it applies:

1. **Value cap:** `_store_value` returns `appeal × profit × ticks × _monopoly_bonus(...)`. A store that
   gives a monopoly may then cost more than 25% of its plain value.
2. **Cash ceiling:** the baseline computes `share *= quality`, and quality is capped at 1. The cleanest way
   that doesn't touch the baseline is to override `_quality` in the adaptive strategy to return
   `quality × bonus`. The same number then also:
   - ranks stores in `parallel_select`, so the decisive bid goes to the monopoly store;
   - clears `_min_quality` more easily.

   Both are wanted. To bound it, clamp `share × quality` at `monopoly_share_cap`.
3. **Not in the first-store-under-threat path:** there the shortage sets the ceiling, not the store.
   `_first_store_bid` already multiplies by `quality + (1 − quality) × need`. Check that a quality above 1
   does no harm there, and clamp it to 1 inside that path if it does.

What has to be true for this to work:
- `obs.stores[...].owner`, `obs.zones[...].store_ids` and `obs.auctioned_store_ids` are all known during
  the auction. The server publishes `zones[].storeIds` since 4 December (E28).
- Without that information, `_unseen_neighbours` says a zone may still get stores, and the bonus stays
  at 1. That is safe.

### Switch B: cash shares that grow with game length

```toml
share_first_long = 0.0      # 0 = off; share_first when the game is long_game_ticks or longer (try 0.6–0.8)
share_next_long  = 0.0      # 0 = off; same for share_next (try 0.4–0.5)
short_game_ticks = 50       # at or below this length: share_first / share_next as today
long_game_ticks  = 150      # at or above: the _long values; linear in between
```

`AdaptiveConfig` already has `share_first` and `share_next`, inherited from `BaselineConfig`. Pick the
effective value per game in `AdaptiveAgent`, before the baseline's `auction_bid` reads it: an `_shares(obs)`
helper, used through a thin override of `auction_bid` or by passing the value through `self.cfg`
replaced per call with `dataclasses.replace`.

**Decision needed: what if the length isn't announced?** Today the length is assumed to be
`assumed_ticks = 150` until it's known, which would mean "fully aggressive". Options:
- Use `short_game_ticks` when the length isn't known: cautious, today's behaviour.
- Use `assumed_ticks`: aggressive.
- Learn it from the organizers before the event (see the open questions).

### Switch C: guard against bidding wars

The monopolist fails when several teams fight for the same zones. Signals already in `Observation`:
- `obs.closing_bids`: what the last rounds sold for;
- `obs.standings`: every team's cash;
- `self._sniped`: rounds lost in the last moment.

Rule: if the median of the last `war_memory` closing bids is above `war_share` × the median cash of the
rivals still with a free slot, bids for second stores and bonus-driven bids fall back to the plain ceiling.

```toml
war_share  = 0.0   # 0 = off; try 0.4 (others are paying 40%+ of their cash per store)
war_memory = 5
```

This is the piece the simulator results ask for. Without it, "SpiceBot + monopoly" risks reproducing the
monopolist's 0.43 percentile in crowded fields.

### Item D: pricing in a zone we hold alone

The monopolist never undercuts in a zone it holds alone. In SpiceBot, `_price_term` (adaptive.py:801)
compares our price with a sales-weighted zone average. With no rivals, check whether that term is
neutral, or whether it still pulls the price down for rating. This only needs a check (a small unit test
with a one-team zone), not a new switch, unless it turns out to be wrong.

## 6. Validation plan

Same discipline as `docs/EXPERIMENTS.md` and `docs/BENCHMARKS.md`. Each switch is first tested **on its own**
(like B2), then together.

1. **Unit tests** for `_monopoly_bonus`, each situation in the table plus unannounced zone-mates, and for
   the share interpolation.
2. **Simulator, development fields:** `spicebot benchmark --family organizers` (21 teams, 50–600 ticks)
   and the B1/B2 families. Acceptance criteria:
   - no worse at 50 ticks;
   - better at 150+ ticks;
   - **DNQ stays at 0**.
3. **Simulator, arena fields:** the four fields in section 2, at 50 / 150 / 300 ticks, through the arena
   (*Turneu rapid*) or a script like the one below.
   - **Caveat:** `monopolist`, `shark` and the other challengers were written after looking at
     SpiceBot's weaknesses. Tuning against them is development, not evaluation.
   - Do **not** tune on the `holdout` group (B3 / B5). Run it once at the end.
4. **Real server:** an arena campaign (`arena/start_arena.cmd`, tab *Campanie paralelă*) with SpiceBot
   and SpiceBot plus the new switches in the same roster, at least 3 repeats, 300 ticks. This covers the
   real auction timing (final-call bids, polling), which the simulator simplifies.
5. **Write it up** as the next E-number in `docs/EXPERIMENTS.md`, and update `docs/STRATEGY.md` /
   `docs/FINANCIAL_STRATEGY.md` if a switch is turned on.

Script used for section 2. Run from `spicebot/`; `arena.fastsim` is on the `arena` branch.

```python
import statistics as st, collections
from concurrent.futures import ProcessPoolExecutor
import arena.fastsim as fs

o = lambda n, c=1: {"kind": "opponent", "name": n, "label": n, "count": c}
field = [o(n) for n in ("kelly_bidder", "minimax_regret", "pid_controller", "bandit_pricer",
                        "zone_diversifier", "supply_ladder", "tit_for_tat", "scoreboard_gambler")]
focus = {
    "today": {"kind": "spicebot", "label": "FOCUS", "set": {}},
    "monopoly": {"kind": "spicebot", "label": "FOCUS", "set": {
        "monopoly_bonus_complete": 2.5, "monopoly_bonus_closed": 2.0, "monopoly_bonus_pair": 1.6}},
}
if __name__ == "__main__":
    for ticks in (50, 150, 300):
        for name, spec in focus.items():
            jobs = fs.plan_jobs([spec, *field], {"playingTicks": ticks}, 36, 3, f"vision-{ticks}")  # same seeds
            with ProcessPoolExecutor() as ex:
                res = [r for r in ex.map(fs.play_one, jobs) if not r["error"]]
            me = [next(x for x in r["rows"] if x["entry"] == "FOCUS") for r in res]
            print(ticks, name, "win", st.fmean(x["rank"] == 1 for x in me), "rank", st.fmean(x["rank"] for x in me),
                  "dnq", st.fmean(x["dnq"] for x in me))
```

The `monopoly` entry only works once switch A exists. Today `validate_spec` rejects unknown settings.


## 7. Shark: what it does, and is it worth integrating?

Source: `class Shark` in `src/spicebot/sim/opponents/challengers.py`.

### What it does

| Element | shark | SpiceBot today | monopolist |
|---|---|---|---|
| Ceiling for a first store | **80%** of spendable cash (5% reserve) | 35% × quality, after a working-capital reserve | 50%, capped at 0.45 × value × bonus |
| Ceiling for a second store | 30% | 25% × quality | 45% |
| Value cap | none (`value_share = 10`) | 0.25 × expected profit | 0.45 × value × bonus |
| Timing | **early jump bid**: as soon as a good store opens, at least half its ceiling, to signal "taken" | final call only (rivals can't answer) | final call, 10% over recent closing prices |
| Which stores | at least 80% of the best value still to come | at least 85% (adaptive `min_quality`) | at least 70% |
| Operations | shared challenger operations (rolling, exact prices) | SpiceBot's | the same as shark |

Its three ideas are: (1) a very big first-store budget, (2) put the money into one top store, and (3) a
jump bid that scares rivals off early.

### Shark in SpiceBot's seat

Same method as section 2: same fields, same seeds, 36 games per cell, values shown as **percentile**
(1 = first). The challengers field here is claude, gemini, **monopolist**, price_warrior and
supply_baron (no shark), so that shark can sit in the focus seat. "80/30" and "80/0.1" are SpiceBot with
`share_first = 0.8` and `share_next = 0.3` or `0.1`, which test shark's put-the-money-into-one-store idea.

| Field | Ticks | SpiceBot | 80/50 | 80/30 | 80/0.1 | monopolist | shark |
|---|---|---|---|---|---|---|---|
| 8 evaluation bots | 50 | 0.81 | 0.62 | 0.62 | 0.66 | 0.93 | **0.95** |
| 8 evaluation bots | 150 | 0.29 | 0.51 | 0.51 | 0.53 | **0.79** | 0.72 |
| 8 evaluation bots | 300 | 0.26 | 0.46 | 0.44 | 0.45 | **0.65** | 0.48 |
| 20 teams | 50 | 0.80 | 0.86 | 0.82 | 0.82 | **0.89** | 0.49 |
| 20 teams | 150 | 0.56 | 0.73 | 0.74 | 0.68 | **0.89** | 0.62 |
| 20 teams | 300 | 0.46 | 0.73 | 0.69 | 0.69 | **0.82** | 0.46 |
| 5 challengers, no shark | 50 | 0.83 | **0.91** | **0.91** | **0.91** | 0.45 | 0.39 |
| 5 challengers, no shark | 150 | 0.74 | **0.80** | **0.80** | **0.81** | 0.57 | 0.58 |
| 5 challengers, no shark | 300 | 0.64 | **0.81** | **0.81** | **0.81** | 0.59 | 0.59 |
| +3 monopolists | 50 | 0.73 | 0.85 | 0.86 | **0.88** | 0.43 | 0.47 |
| +3 monopolists | 300 | 0.48 | **0.75** | **0.75** | 0.74 | 0.50 | 0.46 |
| +3 sharks | 50 | 0.69 | 0.74 | 0.75 | **0.77** | 0.40 | 0.39 |
| +3 sharks | 150 | 0.42 | 0.60 | 0.59 | **0.62** | 0.55 | 0.47 |
| +3 sharks | 300 | 0.38 | 0.55 | **0.56** | **0.56** | **0.56** | 0.42 |

Win rates follow the same pattern. Shark won 81% against the 8 evaluation bots at 50 ticks, but 0–6% in
20-team fields. DNQ: 0 for shark and every SpiceBot variant. Monopolist had 6% in one cell (challengers,
300 ticks).

### What the numbers say

1. **Shark is a SpiceBot-killer, not a strong bot.** In section 2's challengers field (with shark),
   SpiceBot's percentile is 0.68 / 0.44 / 0.43 at 50 / 150 / 300 ticks. Swap shark for monopolist and it
   becomes **0.83 / 0.74 / 0.64**. Shark's early jump bid takes the best store at a price that SpiceBot's
   final-call ceiling (35% × quality) never reaches, and SpiceBot is left with average stores. Today's
   real-server losses to shark are this effect.
2. **On its own, shark is fragile.** It beats passive fields (the evaluation bots, 50 ticks: 0.95). It is
   last-placed-level wherever stores are fought over: 20 teams at 0.46–0.62, or other aggressive bidders
   at 0.39–0.47. It pays ≈60% of its budget for 1.2 stores, and a jump bid only scares rivals that don't
   answer it.
3. **Putting the money into one store doesn't help.** 80/50, 80/30 and 80/0.1 are within noise of each
   other everywhere. What matters is the **first**-store budget; the second store is cheap anyway.
4. **The jump bid isn't worth copying.** It works only against bots that don't escalate. It gives up
   SpiceBot's two advantages: bidding when nobody can answer, and never going above what rivals can pay
   (`cap_at_rival_cash`). Shark's own results in contested fields show what happens when rivals do answer.

### Verdict on integrating shark

| Shark idea | Integrate? | How |
|---|---|---|
| Big first-store budget (80%) | **yes, in long games** | Already switch B (`share_first_long`). It is also the defence against shark: with an 80% ceiling, SpiceBot can answer the jump bid at the final call. |
| Put the money into one top store | no | No measurable effect (80/30 ≈ 80/0.1 ≈ 80/50) |
| Early jump bid to scare rivals | no | Fragile; throws away final-call bidding and the rival-cash cap |
| Stricter store choice (80% of best) | no change needed | SpiceBot's adaptive threshold (0.85) is already stricter |

**Combined answer:** the best mix is SpiceBot's machinery (final-call bidding, DNQ protection, rolling,
pricing) plus monopolist's exclusivity bonus (A), plus a first-store budget that grows with game length (B,
which is shark's one good idea), plus the bidding-war guard (C), which neither bot has and both need.

## 8. Open questions for the organizers

These decide how aggressive the auction should be:

1. **Game length:** how many ticks in each competition round, and is the length announced
   (`announceLength`) before the auction?
2. **Number of teams:** how many per game? A 20+ team field on the 24-store Default map makes stores
   scarce.
3. **Map:** Default, or one generated for the number of teams? This affects how many two-store zones and
   lone stores exist.
4. **Stores per team:** still 2?

## 9. Caveats

- Every rival in these measurements is a bot written by this team. They are hints about where SpiceBot is
  weak, not a prediction of the competition.
- The simulator simplifies the auction into polling slices. Bid timing matters for final-call strategies,
  so confirm any change on the real server.
- Section 2 has 36–48 games per cell. Differences of a few points are noise; the gaps that motivate this
  document (5% against 35% wins, 0.26 against 0.65 percentile) are not.
