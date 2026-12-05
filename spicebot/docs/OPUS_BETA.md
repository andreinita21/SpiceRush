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

### Measurement before the joint one (frozen; no SpiceBot in the field)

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
