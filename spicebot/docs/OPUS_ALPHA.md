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
  the largest gain. It always keeps 4% of the budget.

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

_(filled in when frozen)_
