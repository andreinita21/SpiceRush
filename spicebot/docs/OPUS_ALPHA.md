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

### Measurement (frozen, before any game against SpiceBot)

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
  1.46–1.67 against Panther's 1.72–1.86). The model of the field still under-predicts what good stores
  fetch late, when the remaining bidders are patient ones, so its second store is too often a leftover.
- **Misbelief at 50 ticks** (11.3) and **scarce maps at 300 ticks** (7.5): the rollouts assume 500 ticks
  and the documented rules.
- The slowest Opus bot: about 4 ms a decision, 2–3 s for a 500-tick game (the others take under 1 ms).
