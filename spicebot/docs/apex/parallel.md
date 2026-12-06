# apex_predator, module `parallel`: the auction with several rounds open together

## STATUS (6 December 2026, resumed at 04:17; updated at every commit)

Branch `apex-parallel`, worktree `/home/razvan/SpiceRush-wt/apex-parallel`, merged with
`apex-predator` at `d076ea8` (fast-forward). Runs are played from a snapshot of the committed tree
in the scratchpad (`git archive` of the commit), so that edits cannot change a run in progress.
CPU: at most 2 workers, one run at a time; the machine is shared (load 16 on 16 cores), so a
20-team game takes 25-50 s of wall time here.

Shell for every command below:

    cd /home/razvan/SpiceRush-wt/apex-parallel/spicebot
    PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python

**Done**

* The two failing unit tests (`8d45633`): both were wrong, not the code. With 6 stores for 6 teams
  (test 1) and late in the 6-team generated auction (test 2) a first store is at risk, and then the
  module hands the decision to the adaptive protections on purpose (`_first_store_at_risk`), whose
  safety bids go out before the final call. Test 1 now uses maps with stores to spare; test 2
  checks "one sealed bid per lot, nothing early" only on the decisions the module takes, and that
  every early bid it did not take came with a first store at risk. Two more tests were passing
  for the strategy below without reaching the module (a first store at risk); they now own a store
  from a closed lot so that the plan decides (`87c4ad4`).
* Interaction with the module `auction` (`8d45633`): with every `auction_` switch on, a
  zone-parallel auction (four generated maps, every answer compared) and a whole 60-tick parallel
  game (every team's rank, score, stores, payments, sales) are identical to this module alone.
  Reason: `AuctionMixin._choose_bid` only learns (its own state) and returns `super()` when more
  than one round is open, and the parallel path of the base never calls `_single_bid`.
* The worth of cash left after the auction is now a setting (`87c4ad4`):
  `parallel_capital_ticks` (working capital a store needs, in ticks of full stock for a fair share of
  the customers) and `parallel_capital_worth` (a credit short of it is worth up to that much more,
  the premium falling with the square of the share missing: the shape of the module `auction`).
  Default 0 = every credit is worth `parallel_cash_value` = 1, as before. To follow the supply
  agent's numbers when they come.
* **Where the module decides at all** (arithmetic of `_first_store_at_risk`, checked on the maps):
  a team without a store is "at risk" when the stores still to come do not exceed the rivals' free
  slots. With 40 stores for 20 teams of 2 (Sunday40, practice13, practice17) that holds from the
  first lot to the last (to come - free rival slots = 2 - stores open + (rival stores - closed
  rounds) < 1 for every lot of two or more), and on Default (24 stores) as well. So on those maps the
  **first store is always bought by the adaptive protections of `enhanced_v3`** in both arms and
  this module decides only the second store; on generated maps (3 stores per team, 60 for 20) it
  decides both unless it is still without a store late in the auction. Micro-timing of the plan on
  three 20-team generated maps: 4 ms for the first call of the first lot (the plan of every later
  lot), 3-5 ms for all final calls of a lot, on a loaded machine.

**Measured** (whole games; section W below)

* W1, the module alone against `enhanced_v3` at the defaults of the pause, 25 par cells x 4 games,
  seed `parallel-confirm1`: pooled +4.6% +- 6.9% of score, rank -0.14 +- 0.76, better in 22 games,
  worse in 34: no effect measured. Generated maps +34.8% +- 26.2% (11/5); strong19 -5.0% +- 4.1%
  over all maps; practice17 -8.5% +- 7.9% (3/12), practice13 -2.6% +- 2.3% (0/5). On the maps with 2
  stores per team the plan spends 94% of the budget (all but the seed money) on the second store and
  gets no more customers than `enhanced_v3`, which keeps 10-30% of its cash. No DNQ, no error.

**In progress / next**

* R1: `"modules":["parallel"]` against `enhanced_v3`, 25 par cells (generated, sunday40, practice13,
  practice17, default x arena20, openai2, strong19, pricewar19, v3copies5), 4 games each, seed
  `parallel-confirm1` (the defaults were fixed before the pause on auction-only screens; nothing was
  tuned on these games).
* R2: the integrated defaults against `"modules":["supply","pricing","auction"]`, same cells and seed.
* `cash0.py` with the focus `"modules":["supply","parallel"]`; robustness scenarios; `apex_timing`;
  `apex_series` keep against fresh; the whole unit suite.

## Whole games (resumed work, 6 December)

### W1. The module alone against `enhanced_v3` (seed `parallel-confirm1`, 4 paired games a cell)

    $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator","modules":["parallel"]}' \
        --cells <the 25 par cells> --games 4 --workers 2 --seed parallel-confirm1 --out r1
    python3 -I experiments/apex_parallel/bench_summary.py r1

Raw: `experiments/apex_parallel/probes/results/r1_par_vs_v3_confirm1.{txt,json}`. The defaults are
those of the pause (`dd81b45`), chosen on auction-only screens; nothing was tuned on these games.
No game without a store in either arm, no agent error, no rejected action (100 paired games).

| cell | rank v3 / par | rank par-v3 | score par/v3-1 | par better / worse | customers v3 / par | paid v3 / par |
|---|---|---|---|---|---|---|
| arena20:generated:par | 11.75 / 2.25 | -9.50 ± 5.09 | +95.6% ± 84.3% | 4/0 | 236 / 425 | 66% / 77% |
| openai2:generated:par | 2.75 / 2.50 | -0.25 ± 1.67 | +8.9% ± 18.5% | 2/2 | 423 / 454 | 92% / 93% |
| strong19:generated:par | 1.50 / 2.00 | +0.50 ± 0.57 | -9.2% ± 6.1% | 0/4 | 663 / 579 | 88% / 88% |
| pricewar19:generated:par | 5.25 / 2.25 | -3.00 ± 2.40 | +50.3% ± 53.0% | 3/1 | 508 / 677 | 77% / 81% |
| v3copies5:generated:par | 9.75 / 6.00 | -3.75 ± 9.00 | +28.7% ± 55.4% | 2/2 | 353 / 420 | 67% / 89% |
| arena20:sunday40:par | 5.50 / 3.75 | -1.75 ± 2.70 | +16.5% ± 31.9% | 2/2 | 375 / 459 | 82% / 94% |
| openai2:sunday40:par | 2.25 / 2.75 | +0.50 ± 0.98 | +3.4% ± 3.6% | 3/1 | 399 / 406 | 84% / 90% |
| strong19:sunday40:par | 2.50 / 2.75 | +0.25 ± 1.23 | -5.3% ± 15.3% | 1/3 | 599 / 541 | 89% / 94% |
| pricewar19:sunday40:par | 1.25 / 3.50 | +2.25 ± 1.67 | -22.2% ± 23.7% | 1/3 | 623 / 486 | 91% / 94% |
| v3copies5:sunday40:par | 7.00 / 4.00 | -3.00 ± 8.58 | +19.9% ± 53.3% | 3/1 | 468 / 528 | 67% / 93% |
| arena20:practice13:par | 2.75 / 3.25 | +0.50 ± 0.98 | -4.2% ± 6.9% | 0/2 | 505 / 505 | 94% / 94% |
| openai2:practice13:par | 4.75 / 4.75 | +0.00 ± 0.00 | +0.0% ± 0.0% | 0/0 | 485 / 485 | 94% / 94% |
| strong19:practice13:par | 3.50 / 4.00 | +0.50 ± 0.57 | -3.2% ± 3.7% | 1/3 | 561 / 543 | 85% / 94% |
| pricewar19:practice13:par | 8.00 / 8.00 | +0.00 ± 0.00 | +0.0% ± 0.0% | 0/0 | 277 / 277 | 0% / 0% |
| v3copies5:practice13:par | 5.00 / 6.00 | +1.00 ± 1.13 | -5.6% ± 8.2% | 1/3 | 527 / 480 | 74% / 94% |
| arena20:practice17:par | 5.25 / 7.50 | +2.25 ± 2.02 | -10.9% ± 4.7% | 0/4 | 430 / 421 | 90% / 93% |
| openai2:practice17:par | 1.25 / 7.25 | +6.00 ± 2.65 | -30.6% ± 7.0% | 0/4 | 528 / 496 | 82% / 94% |
| strong19:practice17:par | 3.00 / 4.00 | +1.00 ± 1.79 | -6.8% ± 13.6% | 1/3 | 476 / 468 | 84% / 92% |
| pricewar19:practice17:par | 1.00 / 1.75 | +0.75 ± 0.94 | -7.6% ± 9.9% | 1/3 | 715 / 691 | 94% / 94% |
| v3copies5:practice17:par | 4.75 / 3.75 | -1.00 ± 1.79 | +13.2% ± 20.0% | 2/1 | 483 / 555 | 82% / 94% |
| arena20:default:par | 5.25 / 5.75 | +0.50 ± 2.47 | -4.1% ± 12.5% | 1/1 | 174 / 160 | 87% / 87% |
| openai2:default:par | 5.25 / 5.25 | +0.00 ± 0.00 | -1.1% ± 2.2% | 0/1 | 152 / 152 | 86% / 86% |
| strong19:default:par | 4.75 / 5.00 | +0.25 ± 0.49 | -0.6% ± 1.2% | 0/1 | 198 / 198 | 79% / 79% |
| pricewar19:default:par | 3.00 / 5.75 | +2.75 ± 4.11 | -18.0% ± 28.1% | 1/3 | 241 / 180 | 87% / 72% |
| v3copies5:default:par | 8.25 / 8.00 | -0.25 ± 0.49 | +8.4% ± 16.5% | 1/0 | 136 / 160 | 73% / 86% |

Pooled (+- is the 95% interval):

| group | n | rank par-v3 | score par/v3-1 | better/worse | customers v3/par | paid v3/par |
|---|---|---|---|---|---|---|
| generated (3 stores per team) | 20 | -3.20 +- 2.49 | **+34.8% +- 26.2%** | 11/5 | 437/511 | 78%/86% |
| sunday40 | 20 | -0.35 +- 1.85 | +2.5% +- 14.0% | 6/7 | 493/484 | 83%/93% |
| practice13 | 20 | +0.40 +- 0.33 | **-2.6% +- 2.3%** | 0/5 | 471/458 | 70%/75% |
| practice17 | 20 | +1.80 +- 1.30 | **-8.5% +- 7.9%** | 3/12 | 526/526 | 86%/93% |
| default | 20 | +0.65 +- 0.99 | -3.1% +- 7.3% | 2/5 | 180/170 | 82%/82% |
| strong19 (all maps) | 20 | +0.50 +- 0.44 | **-5.0% +- 4.1%** | 2/8 | 499/466 | 85%/89% |
| all | 100 | -0.14 +- 0.76 | +4.6% +- 6.9% | 22/34 | 421/430 | 80%/86% |

Reading:

* Overall: no effect measured (+4.6% +- 6.9%), and the module loses more games than it wins
  (22/34). The sign depends on the map, which is what the arithmetic of the first store predicts.
* **Generated maps** (the module chooses both stores): +34.8% +- 26.2%, 74 more customers on
  average; the gain is in arena20 (+96%: `enhanced_v3` itself bought only 236 customers there),
  pricewar19 (+50%), v3copies5 (+29%), openai2 (+9%); **strong19 loses** (-9.2% +- 6.1%, 0/4:
  579 customers against 663), as in the auction-only screens before the pause.
* **Maps with 2 stores per team** (the module chooses only the second store): the plan spends all
  but the seed money (94% in 64 of 100 games: 100,000 less 3% x 2 stores), against 70-90% for
  `enhanced_v3`, and gets no more customers (526/526 on practice17, 471/458 on practice13).
  practice17 -8.5% +- 7.9% (openai2 -30.6% +- 7.0%, 0/4; arena20 -10.9% +- 4.7%, 0/4), practice13
  -2.6% +- 2.3% (0/5). With the customers equal, the loss is the cash: a team that starts the game
  with 6,000 grows slowly or dies in our simulated shop (module `auction`: -10,000 of cash after the
  auction costs 24% of the score).
* Default: the module rarely acts (first store always at risk; one store in most games).

## Findings before the pause (auction only, seed `parallel-dev`)

### 1. What is finished

* **The mechanism, read from the Java** (`AuctionService.java` 57-148, `GameService.calculateBatches`
  900-940) and compared with `src/spicebot/sim/auction.py`:
  * Lots: zones sorted by id; a store belongs to the lot of its lowest zone id; a lot left with one
    store is merged into the next lot (into the previous one if it is the last). Lots open in
    ascending order, so the whole schedule follows from the map.
  * `placeBid`: amount within min/max, round open, bidder below the store cap, amount strictly above
    the current high bid, bidder **not already the leader of that round** (a leader can neither
    raise nor defend), balance >= amount (nothing is reserved), 500 ms cooldown per attempt.
  * `closeRound`: the rounds of a lot close in descending order of their high bid (ties: earliest
    top bid). Each round walks its bids from the highest, skipping bidders at the cap or unable to
    pay (`FALLBACK`). So a team's leads are bought in descending order of its own amounts while
    slots and cash last, and the leads beyond that fall through at no cost.
  * Consequences: a bid below the leader is impossible; any visible lead can be topped by 1 credit
    in the last moments and the leader cannot answer; once the lot of zone z has closed, the
    owners in zone z are final (every store of z is sold in that lot or an earlier one).
  * Simulator against Java: the same lot rule and closing rule. One difference: the simulator
    appends stores that are in no zone as one more lot (does not occur on real maps). The
    simulator's timing is a model: a round is cut into slices (2 s = 8 slices, cooldown 2 slices),
    a team is asked about a round at slice 0, when that round's (high bid, leader) changed since it
    was last asked, and at the final slice; the first non-empty answer of a slice is the attempt;
    rounds are asked in random order. So at most 3 early bids and 1 final bid per lot in 2-second
    rounds, and the final bid is seen by nobody. **Every result below rests on that model.**
  * Live runtime (`runtime/bot.py` 480-720): one task per open round, an early call at open and at
    every event of the round, one final call per round shortly before the end (the first non-empty
    answer is sent, the rest fall to the cooldown). At the first event of a lot `obs.open_rounds`
    may hold a single round: that call goes to the one-round logic (`AuctionMixin` is before this
    module in the class order). Not handled, to be flagged to the coordinator.
* **The module** `src/spicebot/strategy/apex/parallel.py` (`ParallelMixin`, overrides `_choose_bid`
  and `__init__` only; everything else is named `_par_*`):
  1. `_lots`: the lot schedule from the map; `_par_lot` refuses (and the strategy below decides)
     when the open rounds are not exactly one lot of that schedule.
  2. `_par_learn`: every closed round becomes a `Sale` (kept in `parallel_sales`): the store's
     standing, the bid in view at our last look and the highest later rival bid, both as multiples
     of the store's *unit* = (cash of rivals that still have a slot / sum of the appeal of the best
     R stores left, R = their free slots) x the store's appeal; appeal = sum over its zones of
     population / (1 + owners already in the zone). Rounds where our own sealed bid was the highest
     are not recorded (rival bids under it were never shown).
  3. `_par_curve`: for a store of a given standing, the chance that the highest rival bid stays
     below a price: closed rounds of similar standing (triangular weight, half-width
     `parallel_band`), each price spread by +-`parallel_spread`, on top of a prior worth
     `parallel_prior_weight` rounds. Three questions: a store of a later lot; a store nobody
     seriously bids on at the final call; a store with a serious bid in view. Standing =
     (appeal / best appeal left) x (appeal / best appeal of its own lot): rivals aim their one
     sealed bid at the best store of a lot (measured, table in 2.4).
  4. `_par_customers`: exact expected customers of a set of stores over which unsold zone-mates
     find a rival owner (customers shared with rivals count `contested_worth` = 0.8, as in
     enhanced_v3).
  5. `_par_plan`: worth of the lots still to come by (free slots, cash in `parallel_grid` steps):
     at most one store per lot, each bid weighed against what the lots after it offer; cash kept
     counts `parallel_cash_value` per credit; ending with no store costs
     `parallel_storeless_cost` x the customers of an average team; seed money per store is kept.
  6. `_par_sealed`: at the final call, the one bid of the lot: the (store, amount) with the largest
     `chance to win x (customers gained x value of a customer + worth of the later lots with one
     slot and that much cash less - worth of the later lots as we are)`. Nothing is bid before
     the final call.
  7. It hands the decision to the strategy below (`super()._choose_bid`) when `parallel_plan` is
     off, when one round is open, when the map's zones are not published, while a first store is
     at risk (`_first_store_at_risk`: the protections of `adaptive`/`parallel_safety_bids` decide),
     at the store cap, and when the open rounds do not fit the schedule.
  8. State is cleared when `obs.rounds_closed` falls, and also when nothing has closed and the
     first lot is not the one the state was built for. What is worth carrying to a next game of
     the same field is kept apart in `parallel_sales` (cleared today).
* **The spend rule in measured terms** (the coordinator's request of 6 December): a bid is not a
  share of the budget. It is the amount that maximises the expression in point 6, with
  * the value of a customer = `peak_profit_per_customer` x game length (5,493 credits for 500
    ticks with the documented settings; x `contested_worth` 0.8 = 4,394 in a shared zone). The
    game length is `obs.playing_ticks` when announced, else `parallel_ticks` = 500 (the base
    strategy's `assumed_ticks` = 150 made the first version three times too thrifty). Measured:
    4,300-4,850 per customer for the top four of live game 13, regression slopes 4,418 / 5,127 /
    4,994 / 4,594 in the four live games, 4,000-5,600 in the simulated league (2.2, 2.3);
  * the value of a credit of cash at tick 0 = `parallel_cash_value` = 1.0. Measured in the live
    games: the coefficient of starting cash is -0.33, +0.21, -7.69 (noise), -0.31 credits per
    credit beside the customer term (2.2): no more than face value;
  * scarcity enters through the plan: fewer stores per team means later lots promise less, so
    the worth of waiting falls and the bid of today rises; and through the unit (rival cash per
    unit of appeal of the stores rivals still have room for).
  Not yet checked on maps with 2 stores per team and on Default: see section 3.

### 2. What is measured (seed `parallel-dev`; nothing on `parallel-confirm*` yet)

**2.1 Baseline: `enhanced_v3` in the focus seat, full games, 20 per cell**

    PYTHONPATH=src $PY -m experiments.apex_parallel.league --cells arena20:generated:par,openai2:generated:par,strong19:generated:par,pricewar19:generated:par,arena20:sunday40:par,v3copies5:generated:par,arena20:default:par,strong19:default:par --games 20 --seed parallel-dev --workers 3 --out DIR

Full table: `experiments/apex_parallel/probes/results/baseline_league_v3_parallel-dev.txt`.

| cell | rank | score | customers | paid | stores | DNQ |
|---|---|---|---|---|---|---|
| arena20:generated:par | 9.40 | 1,675,429 | 309 | 69,878 | 1.75 | 0 |
| openai2:generated:par | 4.95 | 1,905,846 | 408 | 87,854 | 2.00 | 0 |
| strong19:generated:par | 3.15 | 2,846,812 | 551 | 90,693 | 2.00 | 0 |
| pricewar19:generated:par | 2.60 | 2,982,228 | 623 | 86,558 | 2.00 | 0 |
| arena20:sunday40:par | 5.25 | 1,921,655 | 384 | 85,578 | 2.00 | 0 |
| v3copies5:generated:par | 8.85 | 1,974,099 | 359 | 76,160 | 1.80 | 0 |
| arena20:default:par | 8.15 | 744,329 | 133 | 60,271 | 1.25 | **1** |
| strong19:default:par | 3.45 | 1,179,778 | 225 | 83,246 | 1.30 | 0 |

`enhanced_v3` itself is not free of a game without a store on `arena20:default:par` (1 in 20). On
Default every call without a store is "at risk" and goes to the adaptive logic, so this module
only acts there once a first store is owned.

**2.2 The four live practice matches** (all SEQUENTIAL auctions; probe
`python3 -I experiments/apex_parallel/probes/exports.py battles/exports/<match>/`). Customers =
zone population split equally among the stores owned in the zone; cash0 = 100,000 - paid.

| match (map) | fit over working teams: score = | top 6: score per customer / spent |
|---|---|---|
| game 7 (Sunday40) | 5,127 x customers + 0.21 x cash0 - 281,710 | 5,055 / 81,918 |
| game 12 (Sunday40) | 4,994 x customers - 7.69 x cash0 + 112,272 | 5,290 / 81,653 |
| game 13 (practice13) | 4,418 x customers - 0.33 x cash0 - 81,561 | 4,754 / 83,891 |
| game 17 (practice17) | 4,594 x customers - 0.31 x cash0 + 7,955 | 4,689 / 79,437 |

Game 13 verified from the raw files: the top four paid 91,791 / 91,865 / 88,521 / 91,892, started
with 8,209 / 8,135 / 11,479 / 8,108 in cash, held 520 / 507 / 444 / 449 customers and scored
2.53M / 2.32M / 1.97M / 1.94M (4,868 / 4,581 / 4,435 / 4,329 per customer). Teams that kept
56,000-99,000 finished 9th-17th. Residual sd of the fits is 145,000-390,000: who plays the game
well matters as much as 30-80 customers.

**2.3 Why `kelly_bidder` wins simulated parallel auctions while paying 30%** (probe
`python3 experiments/apex_parallel/probes/simfit.py DIR/<cell>.json` on the records of 2.1):

| cell | kelly: rank / customers / paid / credits per customer | v3 focus: same | field pays per customer |
|---|---|---|---|
| arena20:generated:par | 7.50 / 322 / 31,154 / 97 | 9.40 / 309 / 69,878 / 226 | 211 |
| openai2:generated:par | 4.85 / 346 / 30,558 / 88 | 4.95 / 408 / 87,854 / 215 | 211 |
| v3copies5:generated:par | 7.45 / 354 / 34,352 / 97 | 8.85 / 359 / 76,160 / 212 | 161 |
| strong19:generated:par | 6.10 / 399 / 48,328 / 121 | 3.15 / 551 / 90,693 / 165 | 145 |
| pricewar19:generated:par | 4.92 / 438 / 28,700 / 65 | 2.60 / 623 / 86,558 / 139 | 127 |
| arena20:sunday40:par | 4.20 / 423 / 84,751 / 200 | 5.25 / 384 / 85,578 / 223 | 217 |
| arena20:default:par | 9.20 / 128 / 72,236 / 566 | 8.15 / 133 / 60,271 / 452 | 525 |

Answer to the first half of the question: on generated maps (3 stores per team, 32-39 of 60
sold) the late lots are cheap for everybody, and kelly gets as many customers as `enhanced_v3`
for a third of the money; where rivals buy well (strong19, pricewar19) it ends 150-190 customers
short and ranks lower; with 2 stores per team (Sunday40) it pays 85% of its budget like the
others. So it wins by buying late and cheap, not because cash is worth more in the simulator.
The second half (do simulated shops grow too slowly from little cash?) is NOT measured: the
cross-team regression on these records gives cash coefficients from -0.5 to +9 that are
confounded with which bot it is. The clean experiment is written and was never run:
`experiments/apex_parallel/cash0.py` (the same game with the focus seat's balance set to a
chosen amount when the auction ends).

**2.4 The market in simulated parallel auctions** (auction only, `enhanced_v3` in the focus seat,
30 auctions arena20, 60 each for the others; records were in the scratchpad, regenerate with
`experiments.apex_parallel.lab`; probes `an7.py` ... `an13.py`):

* Among contested stores the price per unit of naive appeal is flat across appeal levels inside
  a field (arena20 about 100-110 in every phase; openai2 80-112 early, 64-89 late; strong19 about
  70 then 50-68; pricewar19 70-80, then 58-65, then 11-36).
* What changes with appeal is the chance of a rival bid, and it depends on being the best store
  of the lot (`an12.py`; x = appeal / best appeal left; chance of a rival bid, not top of lot ->
  top of lot): arena20 x<0.35: 0.14 -> 0.34; 0.35-0.5: 0.27 -> 0.46; 0.5-0.7: 0.37 -> 0.73;
  >=0.7: 0.91 / 0.86. pricewar19: 0.06 -> 0.18; 0.09 -> 0.28; 0.29 -> 0.55; 0.72 / 0.66.
* A visible early lead attracts bids: one-zone stores with no early lead get a bid at the final
  call in 22-47% of cases; with an early lead of 10-10,000 credits they are topped in 64-81%;
  leads of 30,000 and more in 32-100%; of 60,000 and more in 0-6%. Prizes are topped in 86-99%.
  Early bidders exist (`gpt62_blackout_v2` about 30 one-credit leads a game, `claude_plan`,
  `leader_hunter`, `shark`, `supply_ladder`, `gpt6_fortress_v2`), `kelly_bidder` tops visible
  leads by 1, `opus-apex` tops over-committed leaders by at most 5%.
* The FALLBACK rule almost never decides a round (`an13.py`): 0 of 1,084 sold rounds in arena20,
  2 of 2,326 in openai2, 6 of 2,309 in strong19, 10 of 1,931 in pricewar19, 2 of 2,135 in
  v3copies5. An early "seed" that wins, wins as the high bidder nobody topped. So the fallback
  trap of `gemini-carbon` (`parallel_seed_share`, `parallel_seed_bar`) cannot be worth much
  through the fallback rule itself; its on/off duel is NOT run yet.
* Hindsight best response (all rival bids known, `an10.py`): the best pair of stores gives 749
  (arena20) / 807 / 840 / 1,027 / 893 customers for 67,000-82,000, mostly two-zone stores; the
  best pair costing at most 1,000 each gives 411-681. The ceiling is far above what any bot gets.

**2.5 The planner against `enhanced_v3`, auction only, 60 auctions per field, 2-second rounds**
(worth = customers x 5,000 - paid; differences are paired game by game, +- is the 95% interval):

    PYTHONPATH=src $PY -m experiments.apex_parallel.quick --fields strong19,pricewar19,openai2,v3copies5 --games 60 --set '{}' --set '{"parallel_plan": false}' --set '{"parallel_foresight": 0.8}' --set '{"parallel_foresight": 0.6}' --set '{"parallel_cash_value": 0.5}' --set '{"parallel_cash_value": 2.0}'

Full output: `experiments/apex_parallel/probes/results/screen_foresight_cash_60games.txt`.

| field | planner (defaults): customers / paid / stores | enhanced_v3: same | v3 minus planner, worth |
|---|---|---|---|
| strong19 | 545 / 88,938 / 2.00 | 570 / 90,737 / 2.00 | +121,381 +- 170,899 (no effect measured) |
| pricewar19 | 626 / 74,946 / 1.97 | 637 / 84,360 / 2.00 | +49,614 +- 325,333 (no effect measured) |
| openai2 | 467 / 88,504 / 1.97 | 433 / 89,156 / 2.00 | -172,208 +- 190,239 (no effect measured) |
| v3copies5 | 527 / 82,514 / 1.90 | 375 / 74,356 / 1.78 | **-750,315 +- 287,254** (planner better in 47 of 60) |

No game without a store and no agent error in any of these 1,440 auctions. `arena20` (slow: the
Opus rivals) has NOT been run with the planner, and **no full game has been played with the
planner yet**: there is no score or rank number for it.

Settings screened in the same run (worth against the default planner):

| setting | strong19 | pricewar19 | openai2 | v3copies5 |
|---|---|---|---|---|
| `parallel_foresight` 0.8 | -40,549 +- 127,403 | +145,811 +- 174,544 | -49,416 +- 133,791 | +176,751 +- 145,533 |
| `parallel_foresight` 0.6 | -12,020 +- 145,822 | +251,723 +- 254,528 | -58,245 +- 170,191 | **+322,530 +- 177,158** |
| `parallel_cash_value` 0.5 | -2,311 +- 12,452 | -265 +- 392 | +6,643 +- 16,522 | +24,642 +- 67,294 |
| `parallel_cash_value` 2.0 | -3,349 +- 98,001 | +12,797 +- 85,906 | +811 +- 21,316 | -1,574 +- 57,743 |

Reading: the value of a kept credit does not matter between 0.5 and 2 (the measured 1.0 stays).
`parallel_foresight` below 1 helps in two fields and does nothing in two: undecided, 240 games
were about to be run (section 4). With full foresight the planner ends 10% of the v3copies5
auctions with one store only (too patient there); 0.8 gives 2.00 stores.

**2.6 Planning across lots is worth it (hypothesis 1).** An earlier run (same command and games,
older meaning of the setting) had a variant in which every lot is judged as if it were the last:
289 / 466 / 362 / 331 customers (strong19 / pricewar19 / openai2 / v3copies5) against 545 / 626 /
467 / 527 with the plan, and only 1.45-1.60 stores. The intermediate values of that run (0.7,
0.4) are INVALID: the old formula shrank the storeless penalty too, which made any first store
look worth 1.6 million. The setting now is the share of a later bid's estimated win chance that
the plan believes.

**2.7 What the two buy** (`an14.py` on the records of 2.5). strong19: v3 buys 286 customers for
46,610 (lot 5.9 of 17.6) and 284 for 44,127 (lot 10.3); the planner 305 for 51,839 (lot 6.9) and
240 for 37,099 (lot 11.1). pricewar19: v3 315 for 39,711 (lot 2.5) and 322 for 44,649 (lot 5.7);
the planner 360 for 42,856 (lot 5.4) and 275 for 33,197 (lot 9.3). Same price per customer
(strong19 about 160, pricewar19 about 120-135); the planner buys later, pays more for its first
store and ends with a weaker second one, and in pricewar19 leaves 25,000 unspent (about 80
customers at the going price). Per game the difference swings from -217 to +149 customers
(quartiles), which is why 60 auctions decide nothing.

**2.8 Calibration of the planner's own forecasts** (`calib.py FIELD 30`, 30 auctions per field,
state of `dd81b45`): its sealed bids win about as often as it expects at the high end
(predicted 0.7 -> won 0.56-0.84; 0.9 -> 0.85-1.00) and less often in the middle (0.3 -> 0.10-0.17;
0.5 -> 0.30-0.54). The worth it expects from the whole auction at the first lot is 1.18-1.39 times
what it gets (strong19 1.28, pricewar19 1.18, openai2 1.39, v3copies5 1.36), although its win
chances store by store are if anything too low (`calib2.py`): the optimism comes from taking the
best of many chances lot after lot, which is what `parallel_foresight` is meant to correct.
"Stores won bring 13-30% more customers than predicted" is not a bias: the prediction counts
shared customers at `contested_worth` 0.8.

**2.9 The lots of the three real maps in ZONE_PARALLEL** (40 stores, 6,701 people each; store
[zone populations]; probe `exports.py`):

Sunday40 (14 zones, 13 lots, 14 two-zone stores):
lot 0: O02[453+549] O23[453] O26[453+505] O39[453] | lot 1: O11[549+506] O25[549+481] O29[549+505] |
lot 2: O01[505] O22[505+469] | lot 3: O08[402] O32[402] O35[402+481] | lot 4: O05[428] O07[428+371]
O12[428+664] O38[428] | lot 5: O06[597] O15[597+481] O31[597] O40[597] | lot 6: O19[469] O34[469+664]
O37[469] | lot 7: O14[664] O36[664+371] | lot 8: O16[506] O17[506] O28[506] | lot 9: O04[382+424]
O20[382] O21[382] | lot 10: O03[470] O09[470+424] O24[470] O27[470] | lot 11: O30[424] O33[424] |
lot 12: O10[371] O13[371] O18[481].

practice13 (12 zones, 12 lots, 9 two-zone stores):
lot 0: O4 O8 O45 O72 [416] | lot 1: O42[667] O46[667+719] O51[667] O65[667] | lot 2: O5[507+678]
O50[507] O52[507] O66[507] | lot 3: O3[599] O54[599+349] O58[599] O71[599] | lot 4: O9[678] O44[678]
O57[678+714] | lot 5: O60[719] O69[719+376] O70[719+504] | lot 6: O2[714] O56[714+691] O62[714] |
lot 7: O41[481] O48[481+504] O67[481] O68[481+691] | lot 8: O6 O53 O64 [504] | lot 9: O7 O63 [691] |
lot 10: O49 O55 O59 [349] | lot 11: O43 O47 O61 [376].

practice17 (12 zones, 12 lots, 10 two-zone stores):
lot 0: O202[726] O204[726] O207[726+485] O216[726] O219[726] | lot 1: O201 O205 O220 O229 [714] |
lot 2: O209[504] O211[504+694] O217[504] O226[504+663] | lot 3: O194[485+445] O206[485+455] O215[485]
O222[485+424] | lot 4: O214[455] O221[455] O225[455+731] | lot 5: O196[445] O199[445+455] O210[445+424] |
lot 6: O193 O232 [424] | lot 7: O203 O212 O231 [455] | lot 8: O213[731+405] O224[731] O227[731] |
lot 9: O197 O200 O208 [405] | lot 10: O195 O218 O223 [663] | lot 11: O198 O228 O230 [694].

Where the thin lots are: (a) lots of two stores, where one sealed bid takes half of what is on
offer: Sunday40 lots 2, 7, 11; practice13 lot 9; practice17 lot 6. (b) The last lots hold only
one-zone stores of zones that earlier two-zone stores already serve, so each is worth little if
everything sells: practice13 lots 8-11 are 11 of the 40 stores at about 100 / 173 / 87 / 94
customers each (zone 23 has five stores, zone 24 four, zones 25 and 26 four each); Sunday40 lots
11-12; practice17 lot 9 (about 101 each) and, less so, lots 10-11 (166 and 174 each if all four stores of
the zone sell).
(c) The prizes come early and in the middle: Sunday40 lots 0-1 and 4-7 (O34 1,133, O12 1,092,
O15 1,078, O11 1,055, O29 1,054, O36 1,035 people); practice13 lots 1-7 (O56 1,405, O57 1,392,
O46 1,386, O70 1,223, O5 1,185, O68 1,172); practice17 lots 0, 2, 3, 4, 8 (O207 1,211, O211 1,198,
O225 1,186, O226 1,167, O213 1,136). With 40 stores for 20 teams of 2 there are no leftovers as on
generated maps: a team that waits for the last lots gets a store, but a poor one. A two-zone
store bought early is shared later with the stores of its second zone's own lot (O46 of
practice13 lot 1 shares zone 20 with O60, O69, O70 of lot 5), which the plan counts in expectation.

### 3. What is implemented but not measured

* The whole module in **full games**: no `arena.apex_bench` duel has been run. No rank, no score.
* `arena20` cells (the Opus rivals) even auction-only; `sunday40`, `practice13`, `practice17`
  and `default` maps with the planner; DNQ on Default; short and long games; `@round10`.
* Decision time (`arena.apex_timing`). The plan computes every (slots, cash) state of every later
  lot when a lot opens, once per lot; if the worst case is above 20 ms, restrict it to reachable
  states and lower `parallel_grid`.
* `parallel_jitter` (default 0 = off): a share of a store's worth that depends on the team name,
  so that copies of this logic do not all pick the same of several identical stores. Untested;
  the cells are `apexcopies5:generated:par`, `apexcopies10:generated:par`.
* The reset for a new auction and `tests/unit/test_apex_parallel.py` (16 tests): written, compile,
  pass `ruff`, **never run** (the one attempt never started). `tests/unit/test_apex_predator.py`
  got one line of mine (`MEANT[ParallelMixin] = {"__init__", "_choose_bid"}`, a file I do not
  own); before that line 4 of its 5 tests passed, including "every switch off = enhanced_v3" and
  "whole games without an error"; not re-run since. `tests/unit/test_hardcoding_audit.py` and
  `ruff check src` passed at `dd81b45`.
* `experiments/apex_parallel/cash0.py`: written, never run.
* Every default of the `parallel_` keys in `config/defaults.toml` is provisional (chosen by
  reasoning and by the 60-auction screens above, none confirmed).
* `seq` cells unchanged, and "all switches off prints +0.00": not run with `apex_bench`.

### 4. What was in progress

Two things were about to start: the first run of the unit tests, and a 240-auction screen of
`parallel_foresight` (1.0 / 0.8 / 0.6 / 0.4). No process of mine is running.

Pitfall met twice at the end: `until ! pgrep -f PATTERN; do sleep 2; done; next-command` never
ends when it is typed in the same command line as PATTERN (pgrep finds the waiting shell
itself). Wait for the completion notice of the background task instead.

### 5. Next steps, in order

    # 0. the tests that were never run; fix what fails
    PYTHONPATH=src $PY -m pytest tests/unit/test_apex_parallel.py tests/unit/test_apex_predator.py tests/unit/test_hardcoding_audit.py -q -x -p no:cacheprovider
    PYTHONPATH=src /home/razvan/SpiceRush/spicebot/.venv/bin/ruff check src arena

    # 1. settle parallel_foresight (about 10 minutes); keep 1.0 unless a lower value wins in the sum of the four fields
    PYTHONPATH=src $PY -m experiments.apex_parallel.quick --fields strong19,pricewar19,openai2,v3copies5 --games 240 --set '{}' --set '{"parallel_foresight": 0.8}' --set '{"parallel_foresight": 0.6}' --set '{"parallel_foresight": 0.4}'

    # 2. the yardstick: paired full games against enhanced_v3 (fast fields first, then the slow arena20 cells)
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells strong19:generated:par,openai2:generated:par,pricewar19:generated:par,v3copies5:generated:par --games 20 --workers 3 --seed parallel-dev
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells arena20:generated:par,arena20:sunday40:par,arena20:default:par,strong19:default:par --games 20 --workers 3 --seed parallel-dev

    # 3. the spend rule on maps with 2 stores per team (auction only is fast), then as full games
    PYTHONPATH=src $PY -m experiments.apex_parallel.quick --fields strong19,openai2,pricewar19 --map sunday40 --games 120 --set '{}' --set '{"parallel_plan": false}'
    #    the same with --map practice13 and --map practice17, and --map default (watch the column "none": games without a store)
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells strong19:practice13:par,strong19:practice17:par,arena20:practice13:par --games 20 --workers 3 --seed parallel-dev

    # 4. what a credit of starting cash is worth in the simulator (second half of the kelly question)
    PYTHONPATH=src $PY -m experiments.apex_parallel.cash0 --cells strong19:generated:par,openai2:generated:par --games 12 --levels 2000,10000,30000,60000,100000

    # 5. is the early seed of gemini-carbon worth anything
    PYTHONPATH=src $PY -m arena.apex_bench --a '{"kind":"spicebot","strategy":"gemini-carbon","set":{"parallel_seed_share":0}}' --b '{"kind":"spicebot","strategy":"gemini-carbon"}' --cells strong19:generated:par,openai2:generated:par,arena20:generated:par --games 20 --workers 3 --seed parallel-dev

    # 6. decision time, then the seq cells and the switches-off identity
    PYTHONPATH=src $PY -m arena.apex_timing --spec '{"kind":"spicebot","strategy":"apex_predator"}' --cells arena20:generated:par,arena20:sunday40:par
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells arena20:sunday40:seq,strong19:generated:seq --games 6 --workers 3 --seed parallel-dev
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator","set":{"parallel_plan":false}}' --cells strong19:generated:par --games 6 --workers 3 --seed parallel-dev

    # 7. copies and scenarios (a few games each: DNQ 0, no errors, no loss), then confirmation on a new seed
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells apexcopies5:generated:par,apexcopies10:generated:par,arena8:generated:par,arena12:generated:par,arena30:generated:par --games 8 --workers 3 --seed parallel-dev
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells arena20:generated:par@cash50,arena20:generated:par@cap1,arena20:generated:par@cap3,arena20:generated:par@round10,arena20:generated:par@short,arena20:generated:par@long,arena20:generated:par@fewstores,arena20:generated:par@manystores --games 6 --workers 3 --seed parallel-dev
    #    headline cells again with --seed parallel-confirm --games 30

8. Then, only if the full games show the planner at least level with `enhanced_v3` everywhere:
   early bids. Plan: (a) with one free slot, an early lead on a second store priced below the
   sealed bid ("this one, else that one": if both stand, the dearer is bought and the other falls
   through at no cost); (b) with two free slots, the same made exclusive by cash (two bids whose
   sum is above the balance); (c) an early low limit order in lots where the sealed bid passes.
   Expected gain is small: a visible lead is topped in 64-81% of cases (2.4), and on the practice
   server a round lasts 10 seconds (about twenty attempts per lot against four). At most
   `slices / cooldown - 1` early bids per lot in the simulator, decided when the lot opens (the
   agent has no clock), and never where it would block the final bid.
9. Write the report proper under this section and remove the experiment-only `parallel_trace`
   hooks from the module (or keep the one in `_par_sealed`).

### 6. Other things a successor needs to know

* `arena/maps/practice13.json` and `practice17.json` in this worktree are **untracked copies**
  from `/home/razvan/SpiceRush-wt/apex-realfield/spicebot/arena/maps/` (that agent's files; not
  committed here on purpose, so that its commit does not collide with mine). If they are gone,
  copy them again or wait for the merge that brings them.
* `experiments/apex_parallel/`: `lab.py` (auction-only and full-game runs with every bid
  recorded), `quick.py` (the screen used above), `league.py` (2.1), `anatomy.py`, `cash0.py`.
  `probes/` holds the throw-away analysis scripts as they were in the scratchpad (they read the
  JSON records that `lab.py`/`quick.py --out DIR` write; paths inside them point to the old
  scratchpad and must be given anew).
* Noise: the paired difference of auction worth has a 95% interval of +-130,000 to +-330,000 at
  60 auctions (26 to 66 customers). Use 240 or more for a setting, and full games for a claim.
* `value_bid_share` = 0.25 of enhanced_v3 still caps a bid at a quarter of what the store is
  expected to earn; with 500-tick values it binds only for stores adding fewer than about 75
  customers. `contested_worth` = 0.8 and `seed_share` = 0.03 are read from enhanced_v3 as well.
* Worth carrying to the next game of the same field (kept apart in `parallel_sales`, not carried
  today): the price curve by standing (how often nobody bid, what rivals paid as a multiple of
  the unit); on the same map each store's closing price and which stores went unbid; the price
  per unit of appeal by phase of the auction; which rivals lead early and which top visible
  leads (decides whether an early bid is safe); how many stores stay unsold (how cheap the late
  lots are).
* Risks to state in the final report: everything rests on the simulator's timing model; live,
  the first event of a lot may show one open round; two bots of our own team would pick the same
  store in every lot (jitter untested); on Default the module barely acts before a first store is
  owned; the planner is too patient in some fields (1.90 stores in v3copies5 with full foresight).
* Switch the module off (`parallel_plan = false`) if full games do not confirm it: with it off the
  bot is `enhanced_v3` in parallel auctions (unit test written; the whole-strategy test passed).
