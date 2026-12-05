# Opus bots: independent rivals for the arena

**Status:** 5 December 2026, branch `arena-claude`. Three rivals written by Claude (Opus 5.5) so that our
strategies can be tested against opponents of comparable strength that do not share their blind spots.
They live in the `opus` opponent group (`src/spicebot/sim/opponents/opus/`), next to `challengers`, and
appear in the arena app and in any line-up as `{"kind": "opponent", "name": "opus-panther"}`.

| Bot | Approach | Built against |
|---|---|---|
| `opus-apex` | The first draft, as proposed: a store's money value, final-call bids at the learned clearing price, rival-cash cap, backup bids in parallel auctions, rating-investment pricing, rolled contracts | Its bar was set by our bots' documented weaknesses (see below); not tuned |
| `opus-panther` | Every decision is the one with the best expected payoff, from the rules up | Development opponents (`bidders`, `traders`, `strategists`) and copies of itself only |
| `opus-geno` | A board-game strategist: zones as Monopoly colour sets, two-zone stores as Catan settlements | Development opponents, the other Opus bots and copies of itself |

Neither imports SpiceBot's strategies (`spicebot.strategy.adaptive`, `enhanced`, `enhanced_v2`,
`baseline`, `estimator`); a test (`test_no_opus_module_reaches_into_spicebots_strategies`) checks the
imports. They use the rules port (`spicebot.rules`), the demand forecast helpers
(`spicebot.strategy.forecast`) and the common opponent plumbing (`BaseOpponent`), like every other rival.
They are not written to lose to SpiceBot, nor tuned to beat it.

## What they share (`kit.py`)

The game's formulas applied to an observation, nothing that decides:

- `Horizon`: the game's end from the announced length, the contract-duration limit (which encodes it to
  within ten ticks) or a prior;
- customers and demand of a store for any rating (`zone_rows`, `willing_units`, `sell_out_price`,
  `rating_share_slope`);
- `SalesWatch`: after every tick, what each of our stores sold and how much its customers wanted, from our
  own books and the public ratings; from the rest of the rating change, the part that came from price,
  and from that the **sales-weighted average price of the zone**, which rivals never publish. A test
  replays 40 ticks against the engine and recovers sales, willing demand and the zone average exactly;
- contract arithmetic: deliveries per tick, refunds, cost per delivered unit with and without the
  cancel-one-tick-early trick.

## `opus-apex`

As proposed in the first draft (section "Proposal: opus-apex" of the conversation that produced it):

- **Value:** customers the store adds once rivals fill their slots, times peak profit per customer and
  tick, times the ticks left; a 500-tick game is assumed while the length is unknown.
- **Bid:** only at the final call; the learned price per expected customer of closed rounds (70th
  percentile, +5%), capped at 55% of spendable cash for the first of two stores, at half the store's
  value, and at what the richest rival with a free slot could pay.
- **Parallel auctions:** the final bid on the round with the best surplus; earlier, a bid 2% above the
  visible one on rounds whose leader leads more rounds than it has slots.
- **Shop:** 8% under the inferred zone average while the rating climbs, 6% above it at the top, the
  most profitable price near the end; longest contracts from the cheapest suppliers, +1 where nearly full.

One fix after the first measurements: on maps that publish zones only when a store's round opens, it
compared each store with an *average* store still to come and spent its cap early on mediocre stores.
It now compares with the best store the visible zone populations allow.

**Known weakness, by design:** in 50-tick games it ranks 9–14 of 20. It assumes 500 ticks and spends
about 95% of its budget, which a 50-tick game cannot repay.

## `opus-panther`

### Auction

- A store is worth the customers it adds to the portfolio, with every unsold store of its zones counted
  by its odds of finding an owner (open slots shared out by appeal, water-filling, none above
  certainty), times the profit per customer and tick, times the ticks expected to remain (500 while
  unknown: the organizers' announced length).
- The final call is a sealed-bid, first-price auction. Every closing price, divided by the cash of the
  richest third of rivals with a free slot, is a point on a curve against the store's quality (its
  percentile among the stores left); a kernel along quality and a few assumed points before any data
  give a win probability for every amount, and certainty above what the richest rival could pay.
- Buying now is weighed against keeping the slot. Later stores arrive in random order: with a uniform
  arrival time for each, the value of a free slot is the expected surplus of the first store won among
  those worth trying (two slots: the first two), computed exactly for that order and maximised over how
  many stores to try. Ending without a store costs 60% of the budget, so the bot grows bolder as chances
  run out.
- Cash for three ticks of the portfolio's expected sales is kept back (at most a quarter of the budget):
  an empty shelf costs more than a slightly dearer store.
- Parallel auctions: one sealed bid at the final call on the round with the best expected payoff; at
  the opening, cheap bids on two other good rounds, which win when nobody bids or when the leader is
  skipped at closing.

### Shop

- **Price:** the one that maximises this tick's profit plus the worth of the rating change. A rating
  point is worth the customers it draws from the zone's rivals (ratings are public) times the profit per
  customer over the next 160 ticks at most. The change for every candidate price is computed with the
  server's formulas; the rivals' sales-weighted price that enters it is solved from the zone average
  `SalesWatch` infers. A shut shelf is a candidate too (no sale, no rating change). Units that would
  overflow the shelf at the next delivery are priced as free.
- **Supply:** forecast sales plus 5% cover; the cash is shared between the stores before any contract,
  on contracts as long as the cash allows (never below three ticks unless the server allows no more),
  cancelled one tick before their last delivery. Per supplier, the bot learns the premium it takes to be
  served at once (+1 credit each time an order of ours waits in the queue, −1 after three served at
  once, at most +4) and ranks suppliers by what it would actually pay. A queued order is cancelled only
  after half the ticks whose lost deliveries would equal the cancellation penalty. When deliveries keep
  beating sales on a nearly full shelf, contracts are given back, never more than the surplus.

### How it was tuned

Only against the development opponents and copies of itself (fields of 20 teams with five Panthers), in
paired runs (`arena/opus_lab.py`, `--variant`): every variant plays exactly the same games in the same
seat. What moved the result (score in starting budgets, 60 paired games, 500 ticks):

| Change | Development field | Five Panthers |
|---|---|---|
| Supplier premium learned per supplier, ranking by what is paid (bug fix: on the Default map it signed up to 1,600 contracts and cancelled 487 from queues) | rank 5.5 → 2.0 on the Default map | 4.6 → 4.2 |
| Rating worth 1.0 instead of 0.6 of the horizon, cover 5% instead of 15% | +1.28 ± 0.62, better in 50/60 | +0.77 ± 0.48, 43/60 |
| Later rounds counted in full (`future_haircut` 1.0 instead of 0.85) | +6.98 ± 2.94, 40/14 | −0.89 ± 2.91 (neutral) |
| First of two stores may take 75% of cash instead of 60% | +0.19 ± 1.24 | +0.89 ± 1.08 |
| Rejected: a larger rating worth (×3), splitting cash evenly (45%), later rounds at 120% | clearly worse in at least one field | |

All four adopted changes together, against the settings before them, on the families `organizers`,
`organizers-parallel`, `blind`, `scarce` and `misbelief` at 50–600 ticks: better in 92 of 120 games.

### Final measurement (frozen before it was played)

Each game: 20 teams, both Opus bots, the three SpiceBot strategies, and 15 rivals drawn from the
held-out, arena and development sets. Simulator, `arena/opus_lab.py`, seeds `final1*`. Average rank
(lower is better):

| Format, 500 ticks | `opus-panther` | `opus-apex` | `enhanced_v2` | `enhanced` | `adaptive` |
|---|---|---|---|---|---|
| Generated map, sequential (39 games) | **3.3** | 4.1 | 4.0 | 4.1 | 5.8 |
| Generated map, parallel (39) | **3.3** | 5.9 | 5.2 | 7.6 | 6.7 |
| Default map, sequential (39) | 5.7 | 3.6 | 3.1 | **3.0** | 5.4 |

`opus-panther` finished ahead of `enhanced_v2` in 22 of 39 sequential games, 25 of 39 parallel games and
17 of 39 on the Default map. No errors, no rejected actions and no game without a store, for any of the
five, in the 117 games.

Across game lengths (generated maps, sequential and parallel, 78 games):

| Ticks | `opus-panther` | `opus-apex` | `enhanced_v2` | `enhanced` | `adaptive` |
|---|---|---|---|---|---|
| 50 | **4.1** | 12.9 | 6.7 | 5.3 | 7.2 |
| 150 | 4.8 | 6.1 | 4.3 | **3.8** | 4.6 |
| 300 | 4.6 | 6.0 | **4.3** | 5.6 | 8.1 |
| 600 | 4.6 | 5.3 | 4.7 | **4.3** | 5.7 |

### Known weaknesses

- **Default map with 20 teams** (24 stores for 40 slots): 5.7, behind every SpiceBot strategy except
  `adaptive`. Against the development field alone it was 2.0, so it is the stronger field that hurts
  there; not investigated, by the rule below.
- **Maps that publish zones only at each store's round** (`blind`): ranks 7–11 against the development
  field. Every unseen store looks average, which undervalues waiting. The organizers' server publishes
  zone membership since 4 December, so this is a legacy format.
- **Wrong rule parameters** (`misbelief`) in short games: ranks 7–9. It trusts the documented
  parameters and does not re-estimate them.

Changing `opus-panther` after these results would make SpiceBot a development opponent for it; a change
should be recorded as a new version with its own measurement.

## `opus-geno`

The classic heuristics of Monopoly and Catan, turned into algorithms. Different from Panther by design: it
plans whole portfolios instead of judging one round at a time, models prices as a line in customers and
auction pressure instead of a curve against rival cash, and allocates one rating budget across its stores.

### Buying

- **Colour sets.** After every round it values every pair among the 16 most promising stores left (plus
  the one on offer) as a whole. A zone whose other stores end up unsold is held alone: all its customers
  and no rival to drag the price down (a zone held alone counts at full profit per customer, a shared one
  at 85%). It bids on the store on offer only if the store is in its best plan (or within 5% of it), and
  never above the amount at which the plan with the store stops beating the best plan without it.
- **Counting pips.** For each zone the number of rival owners is a sum of independent chances (owned
  rivals for sure, unsold stores by odds that fall along an attractiveness ranking around the number of
  sales still to come); its exact distribution gives expected customers and their variance. Portfolios
  are scored by expectation minus a quarter of a standard deviation.
- **"There are other properties of that colour."** A store still to come is trusted as much as the
  chance of landing it or one of the stores at least 90% as good, each bid at the planned margin: with
  several alternatives left Geno waits; with one, it is a gamble and counts as such.
- **Price per customer and pressure.** Closing price = a + b × customers + c × pressure (rival slots per
  store left), by weighted least squares with recency decay; three assumed points before data. Stores
  still to come are priced at half of today's pressure. The bid is the prediction plus 0.6 residual
  spreads.
- **Pushing prices.** On a store outside the plan that a rich rival is set to snipe, an early visible bid,
  never above the price at which winning it would be as good as Geno's own plan. Measured: as first
  written (capped at half the store's worth) it cost 4 budgets per game; with the honest cap it hardly
  ever fires in 500-tick games, where a store's worth dwarfs its price. It stays, for short games.
- **First store.** Without a store, once fewer than four stores per storeless team are left, it bids
  with a wider margin (1.5 spreads) and a smaller reserve (3% of the budget, kept so the store can be
  stocked). Five Genos in one field ended without a store in 17% of seats under the first rule ("as
  many rounds as storeless teams"); in 0% under this one.

### Running the stores

- **Houses.** Each store starts at its most profitable price (or a shut shelf, if selling a thin stock
  would cost more rating than it earns). Then up to 30% of the tick's profit is invested in rating, one
  credit of price cut at a time (at most 18 credits), always where the next credit buys the most rating
  worth: customers per rating point from the zone's rivals × profit per customer × 150 ticks × 0.8.
- **The robber.** Rating counts 50% more in zones shared with the score leader while it is more than 5%
  ahead. Measured: neutral (+0.14 ± 0.33 budgets without it); kept as part of the design.
- **Supply.** Its own: forecast sales plus 8% cover, suppliers ranked by list price plus 2 credits where
  one of its orders waited in the last 25 ticks, the cash shared between stores first, contracts of at
  least three ticks, rolled one tick before the last delivery, queued orders cancelled after three ticks.

### How it was tuned

Paired runs at 500 ticks, field of development opponents with Panther and Apex seated, plus fields of five
Genos. What moved it:

| Change | Effect |
|---|---|
| Stores still to come trusted by their alternatives instead of a flat 75% | portfolio 1.00 → 1.13 |
| Auction pressure in the price line (stores to come priced at half today's pressure) | rank 6.4 → 3.4 with Panther and Apex in the field |
| Pushing capped at the fair-deal price (the first cap cost 4.1 ± 2.4 budgets) | neutral by construction |
| First store secured at four stores per storeless team | no game without a store among five Genos (was 17% of seats) |
| Rejected: pressure kept at 0.85–1.0 of today's, larger rating horizon or persistence, wider safety margin | worse |

### Final measurement (frozen before it was played)

Same protocol as Panther's: 20 teams, the three Opus bots, the three SpiceBot strategies and 14 rivals
from the held-out, arena and development sets; seeds `final2*`. Average rank:

| Format, 500 ticks | `opus-geno` | `opus-panther` | `opus-apex` | `enhanced_v2` | `enhanced` | `adaptive` |
|---|---|---|---|---|---|---|
| Generated map, sequential (39) | **3.7** | 4.1 | 6.3 | 4.3 | 4.4 | 7.2 |
| Generated map, parallel (39) | 3.8 | 4.1 | 6.5 | **3.9** | 6.4 | 7.8 |
| Default map (39) | 7.4 | 3.5 | **3.1** | 4.3 | 3.2 | 5.7 |

Geno finished ahead of `enhanced_v2` in 25 of 39 sequential games, 17 of 39 parallel games and 10 of 39
on the Default map. Across lengths (78 games): 9.8 at 50 ticks, 5.0 at 150, **3.6** at 300 (best of the
six), **3.8** at 600 (best of the six). No errors and no rejected actions; one game without a store on
the Default map.

### Known weaknesses

- **Default map with 20 teams:** 7.4, and once without a store. With 24 stores for 40 slots there are no
  cheap late stores for its patience to collect.
- **Short games:** 9.8 at 50 ticks; it assumes 500 ticks while the length is unknown.
- **Hidden zones** (`blind`): 9–12 against the development field. Unseen stores are stand-ins.

## How to use

```bash
cd spicebot
# fields of opponents only (development set by default), 500-tick games
.venv/bin/python -m arena.opus_lab run --seat opus-panther --family organizers --ticks 500 --games 30 --out var/opus/a.json
# paired variants: every game played once per variant, same seat
.venv/bin/python -m arena.opus_lab run --variant base=opus-panther \
    --variant 'h={"name": "opus-panther", "set": {"horizon_cap": 220}}' --family organizers --games 30 --out var/opus/d.json
# SpiceBot in the field (final measurements only)
.venv/bin/python -m arena.opus_lab run --seat opus-panther --seat '{"kind": "spicebot", "strategy": "enhanced_v2"}' \
    --pool holdout --pool challengers --pool bidders --pool traders --pool strategists --family organizers --games 30 --out var/opus/f.json
.venv/bin/python -m arena.opus_lab report var/opus/f.json --focus opus-panther --focus enhanced_v2
```

`--shard I,J/N` plays the games whose position modulo N is listed, so a run can be split across
machines; `report` merges the result files. `--map default` plays the organizers' Default map, `--ticks`
replaces the family's game lengths.
