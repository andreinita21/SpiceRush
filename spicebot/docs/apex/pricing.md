# apex_predator, module `pricing`

Code: `src/spicebot/strategy/apex/pricing.py` (`PricingMixin`), settings `pricing_*` in
`[strategy.apex_predator]`, tests `tests/unit/test_apex_pricing.py`. Tools written for it:
`arena/apex_pricing_lab.py` (one zone on the real rules engine, best price path by search, replay of
the real practice match) and `arena/apex_pricing_probe.py` (per-tick truth of full simulated games).

Status: DRAFT, numbers are filled in as they are measured. Sections marked TODO are not done.

## 1. The problem and its mathematics

### 1.1 Rules that matter (rules/engine.py, checked against the server's formulas)

Per zone `z` and tick, with `r_k` the ratings of the stores that have an owner:

    customers_i = P_z * r_i / sum_k r_k            pool_i = 1.5 * customers_i
    willing_i   = pool_i * (1 - p_i / R)           R = k * mean supplier list price  (61.7 on Sunday40)
    sold_i      = min(willing_i, stock_i)

    rating change_i = fulfilment_i + price term_i, then clamped to [0.5, 5.0]
    fulfilment_i    = (sold/willing - 0.8) * 0.02 if >= 0 (at most phi = +0.004), else * 0.05 (down to -0.04)
    price term_i    = sum_z (sold_iz / sold_i) * kappa * (A_z - p_i) / A_z,   kappa = 0.05
    A_z             = sales-weighted mean price of the stores that sold in z this tick, OUR OWN INCLUDED;
                      needs two sellers in the zone and a sale of ours

Score = cash + stock at the cheapest list price + refund value of live contracts. Rating itself is
worth nothing at the end.

### 1.2 Three identities

1. **The price term is zero-sum.** `sum_i sold_i * term_i = 0` in every zone. A store below the
   average takes rating from the stores above it. With everybody served, every store drifts up by
   `phi`: 3.0 to 5.0 takes exactly 500 ticks on fulfilment alone, so the top is reached only by
   pricing below the average.
2. **What a price buys.** Share `s = r_i / (r_i + O)`. With equal ratings and `n` stores, our price
   term `x`, our share of the zone's sales `w` and each rival selling `u` units against our `u_i`:

       d ln s / dt = (x / r) * [ (1 - 1/n) + (u_i / u) / n ]

   The first part is our own rating rising (what `enhanced_v3` counts); the second is the rivals'
   rating falling by identity 1. For `n = 4` the second part adds 35 to 45%, for `n = 2` it doubles
   the effect.
3. **The price that holds a rating.** Rating does not fall while `phi + price term >= 0`, i.e.
   `p <= A * (1 + phi/kappa) = 1.08 A`, or `p <= 1.11 p_rivals` for `w = 0.25`. When every store of a
   zone is at 5.0 this ratchets all prices up to the one-tick best price `p* = (R + c)/2`, 40 to 41.

Profit per unit of pool is `pi(p) = (1 - p/R)(p - c)`; pricing `d` credits off `p*` costs the
fraction `(2d/(R - c))^2` of a tick's profit: 2 credits cost 0.9%, 5 cost 5.8%, 10 cost 23%.

### 1.3 The control problem

State: our rating `r` (and the rivals' ratings), time `t`. Control: the price `p_t`. Dynamics
`r' = clamp(r + g(p))`, `g(p) = phi + x(p)`. Payoff `sum_t m(p_t) * C(r_t)`, with `m(p)` the profit per
customer and tick and `C(r) = sum_z P_z r / (r + O_z)` our customers. Pontryagin: the price of every
tick maximises

    H = m(p) C(r) + lambda * g(p) + sum_j lambda_j * g_j(p)

where the co-state `lambda` is what one more rating point of ours is worth from the next tick on, and
`lambda_j < 0` what one more point of rival `j` costs us:

    lambda(t)   = sum_{s > t} m_s * dC_s/dr        dC/dr   = sum_z P_z (S_z - r) / S_z^2
    lambda_j(t) = sum_{s > t} m_s * dC_s/dr_j      dC/dr_j = - sum_z P_z r / S_z^2

each sum running only while the perturbation lasts: until the store in question sits on a rating
bound, or the game ends. Consequences, in the order of their weight:

* **Frozen rivals, long horizon: the Hamiltonian is constant.** If the rivals' prices and ratings
  stay put the problem is autonomous, `H` is constant along the best path, and at the top rating
  (`g(p_hold) = 0`) it equals `m(p_hold) C(5)`. With `lambda = -m'(p) C / g'(p)` from the first-order
  condition this gives the best price as a function of the rating alone, no time in it:

      C(r) * [ m(p) - m'(p) g(p) / g'(p) ] = m(p_hold) * C(5)

  For Sunday40 numbers, three rivals fixed at 33 and at rating 3 (`R` = 61.7, `c` = 20.2, zone of
  470): `p*(3.0)` = 23.4, `p*(4.0)` = 28.6, `p*(4.5)` = 31.3, `p*(4.9)` = 34.9, `p_hold` = 36.7. The
  price starts near cost and rises smoothly into the holding price; rush, then hold.
* **At the junction the co-state is not zero.** One more point at the top lets the store charge more
  than the holding price for a while: `lambda_hold = m'(p_hold) C(5) / |g'(p_hold)|`, about 32,000
  credits per point in the example (zero when `p_hold >= p*`, i.e. when the field is dear enough).
  Before the top, `lambda(t) = lambda_hold + sum up to the arrival`.
* **The end.** With `N` ticks left at the top, letting go pays once `m dC/dr * N < lambda_hold`:
  about the last 100 to 150 ticks against a field at 33, never against a field at 38 or more. On
  that last arc `C(r_T) = C(5) m(p_hold)/m(p*)`: the rating ends near 4.7, not at 5.0.
* **What `enhanced_v3` does instead.** `value = rating_weight (0.5) * today's best one-tick profit
  per customer * dC/dr * ticks left`, the rivals' terms ignored. At tick 0 (500 left, top about 175
  ticks away) the true own co-state is `m dC/dr * 175 + lambda_hold`, which is 0.5 * 500 by accident
  of the numbers, so the rule is right early for our own rating and misses only the rivals' part
  (which is why the best path starts at 22 and `enhanced_v3` at 29). At tick 300 with rating 4.2 it
  is `m dC/dr * 100 + lambda_hold`, about 1.8 times the rule: it lets go of rating too early, which
  is what the practice matches show (we raise above the zone after tick 150 and stall at 3.7-4.3).
* **Why a larger `rating_weight` loses (E43).** Measured, `pricewar19:sunday40:seq`, seed
  `pricing-dev`, 3 games, weight 1.0 against 0.5: score -5.9%. By phase: ticks 0-100 price 30.7
  against 34.6, 16% more units at a margin of 4.8 instead of 10.4, -141k; 100-300 -60k; 300-500 +76k.
  Three causes: (a) the weight multiplies the value over the whole game, also where it is already
  too high (early, near the cost floor, where goods are dear: 24 to 26 per delivered unit in the
  first 100 ticks against 21 later); (b) the field followed: our price fell by 2.8, the zone average
  by 1.5 where 0.8 would be mechanical, so the rating gained was 60% of the predicted; (c) the value
  uses today's best one-tick profit for every future tick.
* **Rivals that follow.** A rival that prices at `mu * A` (the OpenAI plans: 0.96 / 1.06 / 1.08 by
  rating) makes our rating gain depend on the ratio `p/A` only: against pure followers a lower price
  LEVEL buys nothing and drags the zone down. The best path there keeps the ratio (33 against 38)
  where the frozen-field solution would go to 22.
* **Rivals that attack** (`delta` below the average): our loss is scale-free in the same way; the
  best reply is not to follow them down but to keep a moderate price until they hit their floor.
* **Short of stock.** Below the clearing price the fulfilment term loses 0.00069 rating per credit
  of profit given up while the price term gains 0.00114 with goods and nothing without: never below
  the clearing price (`rating_within_stock` stays).
* **Symmetric game.** Four identical optimisers in one zone: the rating race is a prisoner's dilemma
  whose equilibrium is about 25 to 26 at the start against 41 if nobody raced.

## 2. What the laboratory says (arena/apex_pricing_lab.py)

One zone of 470 people, four stores, goods without limit at the long-run cost (20.17), our store
against scripted rivals; `best path` is found by coordinate ascent on a piecewise-constant path of
25-tick segments, every candidate played on the rules engine (it knows the future; a bound, not a
strategy). Command: `python -m arena.apex_pricing_lab --field <name>` (profit of our store, 500 ticks).

| field | best path | enhanced_v3 | one-tick best price |
|---|---|---|---|
| fixed33 (three rivals at 33) | 605,985 | -9.0% | -54.0% |
| leader31 (31 until rating 5, then the holding price) | 546,109 | -8.7% | -58.9% |
| collapse (fixed33, one rival empty from tick 200) | 699,916 | -9.4% | -55.8% |
| followers (OpenAI-plan rule) | 734,017 | -4.0% | -15.3% |
| mixed (leader, follower, fixed 36) | 641,110 | -3.2% | -31.3% |
| attack28 (one rival 28% under the average, two followers) | 388,554 | -7.6% | -48.9% |
| fixed38 | 1,066,198 | -36.6% | -50.6% |
| myopic (rivals at their one-tick best price) | 1,314,071 | -45.1% | -52.7% |
| fixed33, 150 ticks | 160,533 | -2.7% | -9.6% |
| followers, 150 ticks | 193,206 | -3.7% | -5.5% |

Best paths (price per 25 ticks): fixed33 `22 22 22 24 29 31 33 36 37 37 37 37 36 37 37 36 38 38 40 40`
(rating 5.00 from tick 200 to 400, 4.72 at the end, as section 1.3 predicts); followers
`32 33 33 33 33 33 34 37 36 36 36 36 36 37 38 39 39 41 40 40`; fixed38 and myopic are predation
(22 for 150 to 200 ticks, the rivals' ratings fall to the floor and the zone is ours): real only
against rivals that never react.

**Replay of the real practice match** (analysis_E43.md; `--real zone10`, `--real zone3_7`): the
rivals charge what they charged and their ratings follow the recorded path, whatever we do.

| zone | best path | as played (enhanced_v2) | enhanced_v3 |
|---|---|---|---|
| zone 10, our Outpost 21 | 742,087 | -2.1% | -3.1% |
| zones 3 and 7, our Outpost 22 | 1,208,306 | -2.4% | -2.0% |

Best paths: 28-29 for 125 to 150 ticks, 31-33 to tick 250-300, 37-41 after; rating 4.6 and 5.0 at the
end where we had 3.9 and 4.4. Honest reading: (1) with perfect foresight and rivals that do not
react, pricing alone was worth 2 to 3% of those stores' profit, not more; (2) the replay cannot
credit the rating our price would have taken from rivals (their ratings are replayed), and it
cannot charge us for their reaction; (3) goods are unlimited at 20.17 here.

TODO: sections 3 onwards (algorithm, full-game measurements, robustness, risks).
