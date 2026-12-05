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

### Frozen measurement (development pool and the other Opus bots; no SpiceBot strategy)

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
