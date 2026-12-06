# Opus bots: independent rivals for the arena

**Status:** 6 December 2026, branch `arena-claude`. Six rivals written by Claude (Opus 5.5) so that our
strategies can be tested against opponents of comparable strength that do not share their blind spots.
The last three (alpha, beta, gamma) were written in parallel, each tuned without SpiceBot and frozen; their
comparison with SpiceBot is left to the team.
They live in the `opus` opponent group (`src/spicebot/sim/opponents/opus/`), next to `challengers`, and
appear in the arena app and in any line-up as `{"kind": "opponent", "name": "opus-panther"}`.

| Bot | Approach | Built against |
|---|---|---|
| `opus-apex` | The first draft, as proposed: a store's money value, final-call bids at the learned clearing price, rival-cash cap, backup bids in parallel auctions, rating-investment pricing, rolled contracts | Its bar was set by our bots' documented weaknesses (see below); not tuned |
| `opus-panther` | Every decision is the one with the best expected payoff, from the rules up | Development opponents (`bidders`, `traders`, `strategists`) and copies of itself only |
| `opus-geno` | A board-game strategist: zones as Monopoly colour sets, two-zone stores as Catan settlements | Development opponents, the other Opus bots and copies of itself |
| `opus-alpha` | The planner: rollouts of the rest of the auction against a field model fitted by maximum likelihood; model-predictive pricing over the rating war | Development opponents, the other Opus bots and copies of itself |
| `opus-beta` | The Bayesian: a posterior over every rival's bidding type and price response, and the best reply to it | Development opponents, the other Opus bots and copies of itself |
| `opus-gamma` | The game theorist: equilibrium bidding by fictitious play over simulated auctions, blended with the field's play; repeated-game pricing with tit for tat | Development opponents, the other Opus bots and copies of itself |

None imports SpiceBot's strategies (`spicebot.strategy.adaptive`, `enhanced`, `enhanced_v2`,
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

## `opus-alpha`

The planner: it decides by simulating what comes next. In the auction it plays out the rest of the auction
many times against a model of the field fitted to every closed round; in the shop it simulates the next
twenty ticks of the rating war before choosing a price. Different from Panther and Geno by design: no
price curve or price line, no portfolio enumeration; whole futures are simulated and scored.

### Buying: a rollout algorithm

- **A model of the field, fitted by maximum likelihood.** Every rival that can still buy takes part in a
  round with probability `join` and bids `min(cash, cash × min(1, share × u^tilt × hold))` times a
  log-normal factor of spread `noise` (`u` = the store's static quality: population per store over its
  zones, relative to the map mean; `hold` while the rival has two slots to fill). A share `keen` of the
  rivals are *selective*: they look at every store and their bid rises as `u³`, so they pay little for an
  ordinary store and a lot for a good one, at any stage. The parameters are fitted online over a grid of
  2,160 points from every closed round, with the rivals' cash and slots noted when the round opened. The
  likelihood is that of the *best* rival bid (who won is left out), so the fit goes to what a bid has to
  beat: the density of the price times the chance that every other rival bid less, for a round a rival
  won; the chance that every rival bid less, for a round Alpha won; nobody taking part, for a round
  without bids.
- **Recalibration.** Every price a rival paid is first scored against the model's distribution
  (probability integral transform). Alpha's chance of winning with a bid is then the share of past prices
  that fell below the model's quantile for that bid, shrunk towards the model by four pseudo-rounds:
  whatever the model gets wrong about the field, its chances are right on average.
- **Rollouts of the rest of the auction.** At the final call (bids there are sealed) Alpha plays the
  rest of the auction 120 times. Stores come in a random order (in a ZONE_PARALLEL auction the batches
  follow the zone ids, as the server forms them, so the order is known); every rival is drawn to be
  selective or not for the whole path; rivals bid by the model, their cash and slots run down, late
  stores get cheap or go unsold. Two trajectories per path, sharing their random numbers: the store on
  offer won by Alpha, or by the rival the model drew. Alpha's own later bids follow a base policy: a
  store at least 85% as good as the k-th best still to come, at the path's best rival bid without noise
  × 1.15 (any store when few are left; with two slots open, at most 60% of the cash on one).
- **The score of a path**: Alpha's customers under the path's final owners of every zone (population /
  owners; 85% of that where a zone is shared) × the peak profit per customer × the ticks still to play
  × 0.75, plus the cash, less the profit lost while short of the cash that keeps the shelves full (the
  shop then grows from its own revenue, a couple of ticks per halving). No store is naturally the worst.
- **One-step improvement.** For candidate bids at quantiles of the (recalibrated) distribution of the best
  rival bid, plus all it can spend: `value(b) = F(b) × W(b) + (1 − F(b)) × L`, with `W` the mean rollout
  after winning at `b` and `L` after losing. Alpha bids the best candidate, or nothing if no bid beats
  losing. In a ZONE_PARALLEL auction only one bid fits in the final slice, so it bids on the round with
  the largest gain. It always keeps 4% of the budget. Without a store once fewer than two stores per
  storeless team are left, it stops trusting the rollouts' hope of a late bargain and always bids.

### Running the stores: model-predictive control

- Every tick, for every store, the next 20 ticks are simulated with the game's formulas: customers by
  rating share, demand, fulfilment and price rating changes with their clamps, the rivals' ratings
  moving with their own price against the zone average. Their price is inferred from the zone average
  that the store's rating change reveals and from Alpha's own sales in the zone.
- The simulation knows the shelf and every delivery already contracted. Those units are paid for, so
  they may be sold below the unit cost only where more is coming than the shelf holds and customers
  want (otherwise it would be wasted). The shortfall is bought at the unit cost, at most as much as the
  cash allows: a shop short of cash prices for margin, a rich one for rating.
- Three searches per store: the price new supply is planned for (every unit bought), the plan price
  given the shelf and the deliveries, then the next tick's price given the plan. The horizon's end is
  valued by the customers it leaves × the peak profit per customer × the next 150 ticks × 0.8. An
  empty shelf is shut (a price nobody pays).
- Supply covers the planned demand plus 8%, contracts as long as the cash allows (at least three ticks),
  the cash shared between the stores; contracts of six ticks or more are cancelled a tick before their
  last delivery; queued orders are cancelled after three ticks.

### How it was tuned

Paired runs at 500 ticks with Panther, Geno and Apex seated in the development field, plus *auction
labs*: the same line-up at 50 ticks, where the auction plays exactly as at 500 (the length is not known
then) and the portfolio (customers at the start of play) measures it in a tenth of the time. The model
of the field was also tuned offline, on the 359 closed rounds of six recorded games, by its prequential
log score (each round predicted by the fit on the rounds before it).

| Change | Effect |
|---|---|
| First draft spent everything at auction and could not stock its shelves | score 0 → a 4% reserve and a cash value that charges each halving of the starting stock money |
| Shelf and contracted units priced as paid for (sunk) | waste 3.0% → 0.2%, but a poverty trap: prices at the floor, five of 32 games bankrupt |
| Below cost only for a surplus; new supply limited by cash in the MPC; contracts under six ticks no longer rolled | rank 7.0 → 2.3 and 25 → 38 budgets (500 ticks, same seeds) |
| Rating worth after the horizon ignored (persistence 0) | −2.2 ± 0.9 budgets |
| Field model: bids shrinking with filled slots, then two kinds of rivals | portfolio 1.55 → 1.61 (auction lab) |
| Field model: no shrinking, wider spreads, older rounds decaying 0.85× | prequential log score −1.96 → −1.13; portfolio 1.61 → 1.67; sequential 1.47 → 1.64 |
| Recalibration of the chance to win | same portfolio, 0.08 budgets less paid |
| Rollout stores trusted at 80% / 60% | portfolio 1.59 / 1.39: worse |
| Base-policy markup 0.9–1.4, choosiness 0.7–0.95, efficiency 1.0, reserve 8%, cover 4%, cash flow ×3 | within the noise |

### Measurement (frozen; no SpiceBot in the field)

20 teams, 500 ticks, the four Opus bots seated among 16 development opponents; fresh seeds `fz_gen`,
`fz_def`. Average rank (win share, top-3 share, budgets of score, portfolio):

| Format | `opus-alpha` | `opus-panther` | `opus-apex` | `opus-geno` |
|---|---|---|---|---|
| Generated map, sequential (24) | 3.1 (0.33, 0.62, 31.2, 1.49) | **2.5** (0.21, 0.88, 33.4, 1.68) | 3.0 | 3.7 |
| Generated map, parallel (24) | 3.1 (0.33, 0.75, 39.0, 1.90) | **2.4** (0.38, 0.79, 40.1, 1.95) | 3.5 | 3.3 |
| Default map (24) | 3.7 (0.12, 0.62, 11.8, 1.63) | 2.9 | **2.3** | 4.1 |

Alpha wins most often on generated maps (a third of the games) but finishes outside the top seven more
often than Panther: its auction is the riskier one.

Five copies of Alpha in one field (32 games, 160 seats): average rank 4.7, no seat without a store
(one in 100 before the no-store safety net). Robustness (60 games over the organizers, parallel, blind,
scarce and misbelief families at 50–600 ticks, Alpha alone among the development field): no error, no
rejected action, no game without a store; ranks 1.0–4.0 on the organizers families, 2.3–6.3 blind.
About 4 ms a decision (the shop's simulation was made three times faster before freezing: fewer
coarse prices, the next-tick search skipped when the shelf covers the plan, the formulas inlined).

### Known weaknesses

- **Its auction is behind Panther's**: in the Opus field it ends with fewer customers (portfolio
  1.49 and 1.90 against Panther's 1.68 and 1.95 on generated maps). The model of the field still under-predicts what good stores
  fetch late, when the remaining bidders are patient ones, so its second store is too often a leftover.
- **Misbelief at 50 ticks** (11.3) and **scarce maps at 300 ticks** (7.5): the rollouts assume 500 ticks
  and the documented rules.
- The slowest Opus bot: about 4 ms a decision, 2–3 s for a 500-tick game (the others take under 1 ms).

## `opus-beta`

The Bayesian. It keeps a belief about every rival, updates it from everything the game shows, and plays
the best reply to it. Different from the other Opus bots by design: Panther and Geno model the market as
a whole (a price curve against rival cash, a price line in customers and pressure); Beta models every
rival separately, and the market is whatever those rivals add up to.

### Buying

- **A type for every rival.** A rival's bid on a store is a share of its cash that depends on the store's
  quality (customers on equal terms, relative to the map's average store) and on whether it still has
  more than one slot to fill, with a chance of not bidding at all and log-normal noise. The grid has 108
  types (9 shares × 3 quality tilts × 2 hold factors × 3 chances of bidding); every rival has its own
  posterior over them.
- **Evidence.** Rivals' cash and free slots at the time of each round are public (standings, owners).
  A rival seen leading at `h` bid at least `h`; the winner's bid is the price (first price: a density
  over a 15% bracket); a rival that still had a slot and the cash and lost bid less than the price; a
  round nobody bid on says nobody took part.
- **Empirical Bayes.** A rival's prior is the population of types, estimated by EM from all rivals'
  evidence at once (85%) mixed with a weak base prior, so a rival never seen bidding gets a sensible
  belief and one that has shown its hand gets its own.
- **Two levels.** Individual beliefs are diffuse early in the auction and the highest of twenty diffuse
  bids runs high. A second, market-level posterior (a shift of every log-bid × a factor on every chance
  of bidding, 18 points) is fitted to what decides a round, its highest rival bid, from the beliefs held
  before the round.
- **Urgency.** Once fewer stores are left than the rivals have free slots, every type's chance of
  bidding rises toward certainty: rivals with free slots take whatever is left.
- **The best reply.** The chance that `b` wins is the product over rivals of their posterior-predictive
  chance of bidding less. Beta bids, at the final call only, the `b` maximising
  `F(b) (V − b + C(k−1, c−b)) + (1 − F(b)) C(k, c)`. `C`, the value of the stores still to come with `k`
  slots and cash `c`, comes from backward induction over the rounds to come (stores grouped by value,
  cash in buckets), each future store's win chances from the same beliefs, thinned by a mean-field
  forecast of the rivals' free slots. In ZONE_PARALLEL the other stores of the batch close at the same
  time: they are alternatives now, not chances later. Ending without a store costs 1.5 average stores.
- **Values** are expected extra customers (the odds that the other unsold stores of a zone find an owner
  come from the same forecast; a zone shared with rivals counts 85%) × the peak profit per customer ×
  75% × the ticks to come.

### Running the stores

- **A Kalman filter on rival prices.** Rivals' prices are never published, but every rating is. The price
  part of Beta's own rating change is a sales-weighted mix of its price against each contested zone's
  average, so it is a (nonlinear) measurement of the rivals' prices there: an extended Kalman filter
  corrects every rival store's price belief with it. Each rival's own rating change (assumed full
  service plus its price against the zone average) corrects its belief alone. Readings far from the
  belief are trusted as if they were 3 sds off (Huber), so an outlier moves it a little and a belief that
  has gone wrong finds its way back.
- **A belief about how each rival reacts**: it keeps its price, it follows the zone average, or it
  undercuts the zone average by 10%; posterior from the filtered price track, with forgetting.
- **The best response.** Each store's price is chosen by simulating its zones 6 ticks ahead, rivals
  reacting as the posterior predicts, ratings (ours and theirs) moving by the game's rules, plus the
  customers its rating will hold for up to 120 more ticks (90% of them). A thin shelf gets a first-tick
  price of its own (the sell-out price or a closed shelf), and is never closed while cash is too short
  to restock: its revenue pays for the next order.
- **Supply.** Forecast sales at the planned price plus 3% (a cover is delivered for the whole contract,
  so it is small), the cash shared out between stores first, contracts rolled a tick before their last
  delivery when that is cheaper, orders placed only where a supplier has room now (room our own
  retiring contracts will free comes a tick too late), and queued orders cancelled after three ticks.

### How it was tuned

Paired runs at 500 ticks, 20 teams, organizers and organizers-parallel, development pool with Panther,
Geno and Apex seated; checks of calibration from single games.

| Change | Effect |
|---|---|
| The winner's bid is the price (a density), not "at least the price" | calibration of the highest rival bid: mean PIT 0.17 → 0.41, median real/predicted 0.65 → 0.93 |
| Rivals pressed only once fewer stores than free slots are left (was 3 per slot) | no more early overbids (one round-7 bid of 81k against a top rival bid of 37k) |
| ZONE_PARALLEL batch-mates are not later chances | no game without a store in the parallel test games (was the case in one of two) |
| Shelves with stock never closed while cash is short | a 6-tick deadlock (stock on a closed shelf, no cash to restock) gone |
| Orders only where a supplier has room now | waste 1.9% → 0.4% of units, fewer queued orders cancelled at 20% |
| Supply cover 8% → 3% | 8%: −0.71 ± 0.42 budgets; 0%: −0.87 ± 0.51 |
| Rival price filter on our multi-zone price signal (EKF) + Huber | price errors from ~10 credits to 2–3; field rank 3.4 → 2.6 |
| Rating persistence 0.7 → 0.9 | +0.27 ± 0.36, +0.48 ± 0.41 budgets |
| Undercut hypothesis 5% → 10% | +0.35 ± 0.33 |
| Price look-ahead 12 → 6 ticks | same score, half the time |
| Rejected: rating tail 200 (−7.2 ± 2.8) or 60 (−1.0 ± 0.4), persistence 0.4 (−1.1 ± 0.4), contracts ≤ 25 ticks (−1.0 ± 0.7), bid noise 0.5, larger cash reserve | worse or no better |
| Kept off: a value on the working capital left after the auction (`liquidity`) | generated maps −1.3 ± 2.2; Default map +0.6 ± 1.4, scarce +1.8 ± 2.0 (both n.s.) |

The response model (who follows, who undercuts) measured neutral against the development field
(+0.2 ± 0.3 budgets without it): those rivals mostly keep their prices. It stays, as the part of the
design meant for rivals that do react.

### Measurement (frozen; no SpiceBot in the field)

20 teams, 500 ticks, Beta, Panther, Geno and Apex seated with 16 development opponents; seeds `bfin*`.
Average rank:

| Format | `opus-beta` | `opus-panther` | `opus-geno` | `opus-apex` |
|---|---|---|---|---|
| Generated map, sequential (24) | 2.8 | 3.4 | **2.1** | 3.8 |
| Generated map, parallel (24) | **2.8** | **2.8** | 3.2 | 3.3 |
| Default map (20) | 4.3 | **1.9** | 3.5 | 2.0 |

On generated maps Beta paid 0.76 budgets for a portfolio of 1.74 (Panther 0.69 / 1.78, Geno 0.80 /
1.60) and finished in the top 3 in 71% of games, never below 7th. Five Betas in one field: rank 6.5,
5% of seats without a store. Decisions take 3 ms on average. Across blind, scarce, misbelief and the
organizers families at 50 to 600 ticks: no errors, no rejected actions, no game without a store.

### Known weaknesses

- **Default map and scarce maps:** 4.3 on the Default map, 7.8 on scarce maps at 300 ticks (15.5 at 50).
  Big stores and few of them: Beta pays nearly all its cash (0.96 budgets) and then stocks its big shelves
  slowly. The working-capital value fixes part of it there but costs on generated maps, so it is off.
- **Copies of itself:** identical beliefs wait for the same late stores; 5% of seats ended without one.
- **Short games:** it assumes 500 ticks while the length is unknown.

## `opus-gamma`

The game theorist. It assumes its rivals are as rational as itself, computes how such a field would
play, and answers that; what the real field does enters as data. Different from Panther and Geno by
design: instead of a price model fitted to closing prices it simulates whole auctions in which every team
follows a bidding policy, and finds the policies by fictitious play; instead of investing in rating
against fixed rivals it treats pricing as a repeated prisoner's dilemma.

### Buying: equilibrium bidding

- **A policy class.** A bidding policy is four numbers: the share of its cash a team bids on the best
  store still to come, how steeply its bids fall with a store's quality relative to that best (q^0.5,
  q or q²), the share it keeps back while a second slot is open, and the quality under which it does
  not bid (7 × 4 × 3 × 3 = 252 policies). A team still without a store bids 90% of its cash on the last
  three stores.
- **Mean-field equilibrium by fictitious play.** On the real map and state (every team's cash and slots,
  the stores left, their order when ZONE_PARALLEL makes it public), the rest of the auction is simulated
  with every rival drawing its policy from the population's mixture (bids jittered by 25%). Every policy
  is then scored as a single deviator on the same 16 simulated auctions (common random numbers): its
  final stores' customers under the final owner counts of their zones × peak profit per customer × ticks
  left × 0.9 (a zone shared with rivals at 85%), plus cash, minus a liquidity cost, minus one budget for
  ending without a store. The best reply joins the mixture with weight 1/n: the mixture is the running
  average of best replies. 16 iterations before the first bid, 2 more at every later decision, each
  policy's score kept as a moving average (70% memory) so that one noisy iteration does not swing the
  reply.
- **Cognitive hierarchy.** Before any data the field is assumed to be 95% level-0 players (any policy of
  the class equally likely) and 5% equilibrium players. The pure equilibrium of this model is a field
  that bids nearly all its cash on good stores (stores are worth many budgets), and played against the
  real field it overpays early: every step towards level 0 measured better (0% → 50%: +2.0 ± 2.7
  budgets; 50% → 80%: +2.7 ± 2.3; 80% → 95%: +1.8 ± 2.0).
- **Fictitious play with data.** Every closed round is a sample of the field's real play: its closing
  price and winner have a likelihood under every policy (rivals' states as they were when the round
  opened; the winner's bid near the price, every other able rival under it; log-noise 0.5, tempered by
  2). The belief blends the hierarchy with that evidence, weighted n / (n + 6) after n rounds.
- **Residual calibration.** The log ratio of each closing price to the median the simulations predicted
  for it is kept (last 15 rounds), and simulated prices are moved by residuals drawn from that record
  (with weight n / (n + 3)). This is what taught it that late, "free" stores still go for a few hundred
  credits to bargain hunters.
- **The bid.** At the final call (sealed), on the store on offer: every candidate bid (quantiles of the
  simulated best rival bid, the policy's own bid, the lowest legal, the most it may spend) is scored as
  chance of winning × outcome with the store + chance of losing × outcome without it. The chance comes
  from the simulated rival bids smoothed in log price (0.15); each branch continues with whichever of
  the 24 best policies serves it best, so waiting is not undervalued against buying now. A bid must be
  worth 0.2% of the budget. Several rounds open (ZONE_PARALLEL): one bid fits the final slice, the round
  with the largest gain gets it.
- **Hidden zones.** When the map hides which zones a store serves until its round, a zone whose store list
  is incomplete counts its missing stores as expected owners (the share of the stores left that open
  slots can absorb). Without that every store seen looked like a near-monopoly: rank 10.4 → 7.1 on
  `blind` maps (+4.2 ± 2.3 budgets).
- **Never above what a rival could pay:** bids are capped at the richest rival's cash + 1.
- **Liquidity.** Cash is never spent below 3% of the budget at auction. Below the cash that runs both
  stores at full speed (12 ticks of supply) every halving of the cash costs 8 ticks of profit. Measured
  directly: started with 1 000 to 100 000 credits, Gamma's profit over 500 ticks grew by about 18 000 per
  doubling of its cash up to 30 000 and not beyond.

### Running the stores: the repeated pricing game

- Customers split by rating, not by price, so price touches a rival only through the rating war: a price
  under the zone's average buys rating the others lose, and over the zone that war is zero-sum. The
  cooperative price is each store's most profitable one (with fulfilment); the stage game's best reply
  also values the rating a cut buys (customers per rating point from the zone's rivals × profit per
  customer × up to 150 ticks × 0.8): a prisoner's dilemma, every tick.
- **Rivals' prices** are read back from Gamma's own rating change (kit's zone average with Gamma's own
  sales taken out, solving for the rivals' price with their demand at that price).
- **Cooperation where it can be enforced.** A zone's rival counts as reciprocating when its price follows
  Gamma's two ticks later (slope ≥ 0.3 over the last 40 ticks, with Gamma's price having moved enough to
  tell). With a reciprocating rival Gamma cooperates; a rival price more than 5% under the cooperative one
  is a defection, answered with the stage best reply for 8 ticks, after which cooperation is offered
  again (generous tit for tat). Everywhere else there is no shadow of the future and the stage best reply
  (rating valued over up to 250 ticks × 0.8) rules. Measured against the development field: cooperating
  everywhere with tit for tat cost 1.1 ± 0.3 budgets against always playing the stage best reply, and
  cooperating without ever punishing cost 2.1 ± 0.6: this field does not reciprocate. Cooperation offered
  only to reciprocating rivals plays the same as the stage best reply here (+0.01 ± 0.02), and stays
  available for fields that do answer (in self-play, too few zones are shared between Gammas for it to
  show). Zones held alone are priced for profit; thin shelves are priced so customers do not outnumber
  the stock; empty shelves are shut.
- **Supply:** forecast sales plus 5% cover, suppliers ranked by list price plus 2 credits where an order
  waited in the last 25 ticks, the cash shared between stores first, contracts of at least three ticks,
  rolled one tick before the last delivery, queued orders cancelled after three ticks.

### How it was tuned

Paired runs at 500 ticks on generated maps (sequential and ZONE_PARALLEL), 20 teams: the development pool
with `opus-panther`, `opus-apex` and `opus-geno` seated; fields of five Gammas; `blind` maps for the
hidden-membership fix. What moved it:

| Change | Effect |
|---|---|
| A cash floor and a liquidity cost (first version spent its last credits on a second store and could not stock either) | from a score of 0 in that game to normal play |
| Quality tilt added to the policy class (bids ∝ q² could not match a field that pays almost as much for typical stores) | predicted early prices from 1/3 of the real ones to within ±40% |
| Each branch of the bid continued with its best policy, not one rigid policy | stopped early buys of mediocre stores |
| Residual calibration of simulated prices | rank 4.7 → 4.2 with the three Opus bots seated (with the line above) |
| Level-0 share of the prior 0% → 50% → 80% → 95% | +2.0, +2.7, +1.8 budgets per step (each ± ~2) |
| Liquidity from measurement (12 ticks of supply, 8 ticks of profit per halving; was 8 and 3) and 6 rounds of evidence to equal the prior (was 2) | +0.4 and +1.4 budgets |
| Stage best reply where rivals do not reciprocate (was: cooperate everywhere) | +1.1 ± 0.3 budgets |
| Expected owners of unseen stores on hidden maps | `blind` rank 10.4 → 7.1, +4.2 ± 2.3 budgets |
| 48 simulated auctions per bid (was 24), 16 per fictitious-play iteration (was 8), value share 0.9 (was 0.7) | +0.4, +0.5, +0.8 budgets (each within noise; adopted as a set) |
| Rating horizon 250 ticks (was 150), cover 5% (was 8%) | +0.25 ± 0.24 and +0.15 ± 0.19 budgets |
| Rejected: contested share 0.7, value share 0.5, persistence 0.6, cover 12%, cash floor 6% or 10%, evidence untempered, faster residual weight, no minimum gain | worse or no different |

### Measurement (frozen; no SpiceBot in the field)

20 teams: `opus-gamma`, `opus-panther`, `opus-apex`, `opus-geno` and 16 development rivals; seeds `gfin*`.

| Format, 500 ticks | `opus-gamma` | `opus-panther` | `opus-apex` | `opus-geno` |
|---|---|---|---|---|
| Generated map, sequential (39) | **2.1** | 3.6 | 3.1 | 3.4 |
| Generated map, parallel (39) | 2.8 | **2.3** | 3.5 | 3.5 |
| Default map (26) | 2.8 | **2.7** | 3.2 | 4.9 |

On generated maps (78 games) Gamma won 35% of games, was in the top three in 79%, paid 0.83 budgets and
held 1.71 times the field's average customers (Panther: 0.71 and 1.79). Decisions average 1.3 ms; its
auction decisions take 3–5 s of a 20-team game.

Against the development pool alone (156 games, lengths 50–600): `announced` 1.9, `scarce` 4.2,
`misbelief` 8.9 (14.5 at 50 ticks, 3.2–7.6 from 150 on), `blind` 10.7 (8.1 at 600 ticks). Five Gammas in
one field (40 games, frozen version): average rank 3.8, none without a store. No errors, no rejected actions and no game
without a store in any run.

### Known weaknesses

- **Short games whose length is unknown** (`misbelief` and `blind` at 50 ticks: 14): the auction values
  stores over the assumed 500 ticks.
- **Hidden zones** (`blind`): 8–10 in long games. Unseen stores are only expected owners spread over
  their zones; which zone they join is learned too late.
- **ZONE_PARALLEL:** 2.8 against Panther's 2.3. A single sealed bid per batch, no backup bids.
- **Cooperation rarely fires.** The development field does not answer prices, so the repeated-game layer
  mostly reduces to the stage best reply; its value is against reciprocating opponents.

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
