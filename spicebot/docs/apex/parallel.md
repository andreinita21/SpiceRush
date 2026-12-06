# apex_predator, module `parallel`: the auction with several rounds open together

## STATUS (6 December 2026, resumed at 04:17; updated at every commit)

Branch `apex-parallel`, worktree `/home/razvan/SpiceRush-wt/apex-parallel`, merged with
`apex-predator` at `d076ea8` (fast-forward), then `e5d892e` (enhanced_v4, game 20) and `5352791`
(real-field cells); neither merge touched the strategies or `[strategy.apex_predator]`. Runs are played from a snapshot of the committed tree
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

**Measured** (whole games; sections W1-W4 below; every +- is a 95% interval)

* W1, the module alone against `enhanced_v3` at the defaults of the pause, 25 par cells x 4 games,
  seed `parallel-confirm1`: pooled +4.6% +- 6.9% of score, rank -0.14 +- 0.76, 22 better / 34 worse:
  no effect measured. Generated maps +34.8% +- 26.2% (11/5); practice17 -8.5% +- 7.9% (3/12),
  practice13 -2.6% +- 2.3% (0/5), strong19 -5.0% +- 4.1% over all maps. On the maps with 2 stores
  per team the plan spends 94% of the budget on the second store for no more customers.
* W2: a working-capital premium (`parallel_capital_worth` 10 or 40) lowers that spend to 77-90% and
  does not change the score (mean of 10 cells +11.2% / +12.1% / +11.8%): the loss is the store chosen.
* W3, decision (`c91f75f`): `parallel_spare_stores` = 1.25, the module acts only on maps with at
  least 1.25 stores per slot (generated maps 1.5); on Sunday40, the practice maps and Default it
  stands aside and the bot is `enhanced_v3` there.
* W4, seed `parallel-confirm2`, generated maps x 6 fields x 5 games: module alone against v3
  +18.6% +- 20.0% (15/9); **integrated defaults against `"modules":["supply","pricing","auction"]`
  +21.2% +- 20.3% (16/9), rank -2.03 +- 1.57**; `enhanced_v4` against v3 +26.5% +- 24.5% (13/8).
  Over both seeds (50 games) the module alone gains +25.1% +- 15.9% on generated maps, but **all of
  it in the fields that hold a copy of `enhanced_v3` (arena20, v3copies5: +63.7% +- 33.2%); in the
  others (openai2, strong19, pricewar19, investors19) it is level: +3.4% +- 11.2%, 11/12**, and
  strong19 is negative in both seeds. No game without a store, no error, in any arm.
* On the maps where the module stands aside the games are identical to `enhanced_v3`'s, game for
  game (checked on two cells), and `enhanced_v4` beats `enhanced_v3` there (19 better / 6 worse over 40
  games). **`enhanced_v3` itself ended one game without a store** (v3copies5:default:par, game 0,
  among five copies of itself): the integrated bot, which is `enhanced_v3` on Default, would too.

* Validation of the integrated defaults (W4b-W4f): no DNQ in any scenario (`@cash50 @cash300 @cap1
  @cap3 @fewstores @manystores @crowded @short @long`, 2 games each), auction decisions under 5 ms
  (mean 0.4-0.5 ms), a kept object plays every game of a series exactly like fresh ones, arena league
  on generated-par: apex_predator 3.67 mean place over 6 games (`enhanced_v3` 9.83, `enhanced_v4`
  7.17, opus-panther 5.00, opus-gamma 8.17, kelly_bidder 6.17). `cash0.py` with the supply module:
  a credit is worth 18 / 8 / 3 / 3 in the bands 2-6k / 6-12k / 12-20k / 20-35k.

**Defaults now** (`2778bf3`): `parallel_plan = true`, `parallel_spare_stores = 1.25` (new),
`parallel_capital_ticks = 2.2`, `parallel_capital_worth = 9.0`, `parallel_cash_floor = 0.05` (new: the
supply agent's cash curve, W6, set at the coordinator's request at 06:30; **only 9 paired games measure
it: +3.9% +- 6.7%, no effect measured**); the others as at the pause. Every W1-W4g number above was measured with
`parallel_capital_worth = 0` and no floor.

**Unit suite** (worktree at `4aa7efc` before the last merge, 06:25): 1,916 passed, 1 failed, not
mine: `test_apex_pricing.py::test_with_the_plan_off_every_decision_is_the_one_of_enhanced_v3` compares
`apex(pricing_plan=False)` with `enhanced_v3` while the supply module is on by default (contract price
20 against 21): it must switch the other modules off (brief, 2b). The known opus test was deselected.
`tests/unit/test_apex_parallel.py` (23 tests), `test_apex_predator.py`, `test_hardcoding_audit.py`
pass at `2778bf3`; `ruff check src arena`: the 6 known findings of the team's merge, none ours.

**Red team (W7)**: with four deniers or two closers on Default ZONE_PARALLEL the integrated defaults
end without a store in 1 of 12 auctions each (seed `redteam-dev4`), exactly as `enhanced_v3`: the
planner stands aside there and the store-less calls are the adaptive protections'. Not fixed.

**Next**

* DNQ on Default par (W7): the at-risk path of zone-parallel auctions (all the cash sent as the lot
  opens once a DNQ is possible; start the at-risk logic before the last lot on scarce maps; a
  team-name tie spread); then `hostile_coalition19` and `hostile_closer2_19` on `default:par` with
  more seeds until DNQ is 0.

* More games on generated maps in fields without a copy of `enhanced_v3` (the only place where the
  module both acts and is not flattered): openai2, strong19, pricewar19, investors19, realistic
  line-ups; 32 paired games so far say +3.4% +- 11.2%.
* strong19 and investors19 lose in every run: find which store the plan prefers there and why.
* `@short` and `@manystores` lost in 2 games each (-36%, -16%): more games.
* The `realpar` cells (merged at 05:50) are all 40-store maps, where the module stands aside (W4g).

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

### W2. The worth of cash does not explain the losses (seed `parallel-confirm1`, the games of W1)

    $PY -m experiments.apex_parallel.arms --arm cap10='{..."modules":["parallel"],"set":{"parallel_capital_worth":10.0}}' \
        --arm cap40='{... 40.0}' --cells <10 cells> --games 4 --seed parallel-confirm1 --out e1_capital.json
    python3 -I experiments/apex_parallel/arms.py --compare r1 e1_capital.json

`arms.py` plays extra arms in exactly the games of an `apex_bench` run (same seed string per cell and
game), so they pair with its arms without replaying them. Raw:
`experiments/apex_parallel/probes/results/e1_capital_confirm1.{txt,json}`. Score against
`enhanced_v3`, 4 games a cell (`parallel_capital_ticks` = 2):

| cell | plan as paused | capital worth 10 | capital worth 40 |
|---|---|---|---|
| arena20:generated | +95.6% (paid 77%) | +102.3% (75%) | +98.7% (75%) |
| openai2:generated | +8.9% (93%) | +0.4% (89%) | +20.4% (86%) |
| strong19:generated | -9.2% (88%) | -8.1% (87%) | -8.2% (88%) |
| pricewar19:generated | +50.3% (81%) | +50.6% (79%) | +49.3% (77%) |
| pricewar19:sunday40 | -22.2% (94%) | -22.3% (93%) | -10.9% (77%) |
| v3copies5:sunday40 | +19.9% (93%) | +21.1% (90%) | +23.4% (80%) |
| openai2:practice17 | -30.6% (94%) | -22.1% (90%) | -31.1% (85%) |
| strong19:practice17 | -6.8% (92%) | -6.0% (90%) | -7.8% (87%) |
| pricewar19:practice17 | -7.6% (94%) | -8.5% (89%) | +2.1% (82%) |
| v3copies5:practice17 | +13.2% (94%) | +13.2% (94%) | -17.7% (85%; 334 customers) |
| mean of the 10 cells | +11.2% | +12.1% | +11.8% |

A premium of 40 brings the spend down to what `enhanced_v3` pays (77-87%), and the score does not
follow: openai2:practice17 loses 31% with the same 496 customers at 85% paid as with 94%. The loss on
the maps with 2 stores per team is the choice of the second store (where it shares its zones, how
strong the zone-mates are), not the cash left. `parallel_capital_worth` stays 0 (off) and stays a
setting for the supply agent's numbers.

### W3. Decision: the module acts only on maps with stores to spare

`parallel_spare_stores` = 1.25: the module decides only where the map has at least 1.25 stores per
slot of all teams (stores / (teams x store cap)). Generated maps of the organizers' generator have
1.5 (3 per team for 2 slots), Sunday40, practice13 and practice17 1.0, Default 0.6; `@fewstores` 0.75,
`@cap3` 1.0, `@manystores` 2.5, `@cap1` 3.0. Elsewhere `enhanced_v3` decides every bid, which is what
W1 says is best there (practice13 0/5, practice17 3/12). The threshold is a setting; 0 = every map.

### W4. Confirmation with the switch, and the other arms (seed `parallel-confirm2`)

    $PY -m experiments.apex_parallel.arms --arm v3='{"kind":"spicebot","strategy":"enhanced_v3"}' \
        --arm par='{"kind":"spicebot","strategy":"apex_predator","modules":["parallel"]}' \
        --arm v4='{"kind":"spicebot","strategy":"enhanced_v4"}' --arm integ='{"kind":"spicebot","strategy":"apex_predator"}' \
        --arm nopar='{"kind":"spicebot","strategy":"apex_predator","modules":["supply","pricing","auction"]}' \
        --cells <generated x arena20, openai2, strong19, pricewar19, v3copies5, investors19> --games 5 \
        --seed parallel-confirm2 --workers 2 --out c2a.json
    python3 -I experiments/apex_parallel/arms.py --table c2a.json --ref v3 --vs par,v4,integ
    python3 -I experiments/apex_parallel/arms.py --table c2a.json --ref nopar --vs integ

Code at `c91f75f` (the switch of W3 on). Raw: `experiments/apex_parallel/probes/results/c2a.{txt,json}`.
Generated maps, 5 paired games a cell (score against the reference, 95% interval):

| field | par vs v3 | integ vs nopar | v4 vs v3 | customers v3 / par / v4 | paid v3 / par / v4 |
|---|---|---|---|---|---|
| arena20 | +31.5% +- 32.1% (5/0) | +30.0% +- 32.1% (5/0) | +13.6% +- 58.3% (2/3) | 271 / 346 / 301 | 83 / 76 / 79% |
| openai2 | +10.7% +- 27.0% (3/2) | +20.3% +- 36.6% (3/2) | +17.8% +- 41.1% (3/2) | 397 / 387 / 456 | 91 / 80 / 91% |
| strong19 | -6.6% +- 10.9% (1/2) | -4.5% +- 12.2% (2/2) | +4.9% +- 3.9% (2/0) | 511 / 499 / 507 | 92 / 85 / 87% |
| pricewar19 | -14.3% +- 31.9% (1/3) | -13.4% +- 36.8% (1/3) | +1.6% +- 4.1% (0/0) | 663 / 522 / 663 | 89 / 75 / 89% |
| v3copies5 | +98.5% +- 76.3% (4/0) | +101.4% +- 72.3% (5/0) | +125.1% +- 90.4% (5/0) | 289 / 557 / 589 | 47 / 93 / 91% |
| investors19 | -8.0% +- 9.3% (1/2) | -6.8% +- 8.1% (0/2) | -3.8% +- 37.4% (1/3) | 850 / 780 / 728 | 72 / 78 / 60% |
| all 30 | **+18.6% +- 20.0%** (15/9), rank -1.90 +- 1.71 | **+21.2% +- 20.3%** (16/9), rank -2.03 +- 1.57 | +26.5% +- 24.5% (13/8), rank -2.03 +- 1.76 | 497 / 515 / 541 | 79 / 81 / 83% |

No game without a store in any arm, no error.

**What the gain on generated maps is made of** (W1 and W4 together, 50 paired games, par against v3):
all fields +25.1% +- 15.9%, rank -2.42 +- 1.43 (26 better / 14 worse). But `arena20` holds one
`enhanced_v3` rival and `v3copies5` five: there `enhanced_v3` in the focus seat chooses the same
stores as its copies (271 and 289 customers, 1.4 stores in v3copies5), and any other logic gains:
+63.7% +- 33.2% (15/2; v4 gains the same way). **In the fields without a copy of `enhanced_v3`
(openai2, strong19, pricewar19, investors19) the module is level: +3.4% +- 11.2%, rank
-0.13 +- 1.02, 11 better / 12 worse**, with strong19 negative in both seeds (-9.2%, -6.6%).

**Maps without stores to spare** (seed `parallel-confirm2`, `c2b`/`c2c` in the same results folder):
with the switch the module stands aside there, and the games are the same game for game: on
openai2:practice17 and pricewar19:sunday40 the module alone scored exactly what `enhanced_v3` scored
(2,260,886 and 3,218,940) and the integrated bot exactly what it scores without this module
(2,151,955 and 3,450,513). So on Sunday40, practice13, practice17 and Default both numbers are 0 by
construction. `enhanced_v4` against `enhanced_v3` on those 20 cells (2 games each): rank
-1.50 +- 1.20, 19 better / 6 worse (practice13 +11.7% +- 15.5%, practice17 +12.1% +- 10.8%, Sunday40
-2.3% +- 8.4%, strong19 field +14.8% +- 4.6%, 4/0).

**A store-less game of `enhanced_v3`**: v3copies5:default:par game 0, the focus `enhanced_v3` ended
without a store (rank 18, 100,000) among five copies of itself on the Default map. This module is
silent on Default, so the integrated bot would end the same way in that game: the first-store
protections of `enhanced_v3`/adaptive are what fails, with copies of the same logic choosing the
same rounds. `enhanced_v4` held two stores in that game.

### W4b. Robustness scenarios (seed `parallel-confirm2`, arena20 on generated maps, 2 games each)

    $PY -m experiments.apex_parallel.arms --arm v3=... --arm par=... --arm integ=... \
        --cells arena20:generated:par@{cash50,cash300,cap1,cap3,fewstores,manystores,crowded,short,long} \
        --games 2 --seed parallel-confirm2 --workers 2 --out v1_scen.json

**No game without a store in any arm and any scenario** (including `@cap1`, `@fewstores`,
`@crowded`), no error. Module alone against v3 (integrated against v3 in brackets):
@cash50 +36.3% (+44.1%), @cash300 +102.6% (+118.4%), @cap1 +2.7% (+5.5%), @cap3 0 (-0.3%: the
module stands aside, 1.0 store per slot), @fewstores 0 (+9.3%: stands aside, 0.75), @manystores
**-16.1% +- 4.3%** (-11.1%), @crowded +89.8% (+103.9%), @short **-35.8% +- 6.5%** (0/2; 341 customers
against 550: two auctions, the length is not announced so the auction is played as in any game),
@long +4.4% (+6.7%). All 18: +20.4% +- 23.5% (8/5). arena20 holds a copy of `enhanced_v3` (W4), so
the gains are inflated the same way; two games a cell decide nothing beyond "no DNQ, no error".

### W4c. Decision time (integrated defaults, one game a cell, seed `parallel-confirm2`, loaded machine)

    $PY -m arena.apex_timing --spec '{"kind":"spicebot","strategy":"apex_predator"}' \
        --cells arena20:generated:par,strong19:generated:par --games 1 --seed parallel-confirm2 --budget-ms 150

| cell | auction decisions | mean | p95 | p99 | max (ms) | ticks: mean / max (ms) |
|---|---|---|---|---|---|---|
| arena20:generated:par | 123 | 0.50 | 2.55 | 3.77 | 4.20 | 5.22 / 8.60 |
| strong19:generated:par | 152 | 0.36 | 2.52 | 3.40 | 4.94 | 5.22 / 8.73 |

Every auction decision under 5 ms (asked: under ~20 ms, worst under 150 ms).

### W4d. Kept object against fresh ones (integrated defaults)

    $PY -m arena.apex_series --a '{"kind":"spicebot","strategy":"apex_predator"}' --b '{same}' --keep b \
        --cells strong19:generated:par --series 2 --rounds 3 --seed parallel-confirm2 --workers 2

Every game of the 2 series x 3 rounds identical between the kept object and fresh ones.

### W4e. What cash after the auction is worth to our shop with the supply module (`cash0.py`)

    $PY -m experiments.apex_parallel.cash0 --cells strong19:generated:par --games 4 \
        --levels 2000,6000,12000,20000,35000 --seed parallel-dev2 --workers 2 \
        --focus '{"kind":"spicebot","strategy":"apex_predator","modules":["supply","parallel"]}'

The same games (same stores: 594 customers) with the focus seat's balance set when the auction ends:

| cash at tick 0 | profit over the game | worth of one more credit in that band |
|---|---|---|
| 2,000 | 3,124,289 | |
| 6,000 | 3,193,199 | 18.2 +- 13.5 |
| 12,000 | 3,237,145 | 8.3 +- 7.2 |
| 20,000 | 3,252,324 | 2.9 +- 3.0 |
| 35,000 | 3,278,824 | 2.8 +- 3.6 |

With the supply module the game no longer dies at 2,000 (strong19 field, 594 customers), but a credit
under about 12,000 is still worth several credits of score. In the terms of the setting: the need
per store on a 20-team generated map is 11,476 at `parallel_capital_ticks` = 2 (23,000 for two
stores), and the two first bands fit `parallel_capital_worth` of about 20-25. It stays 0 because W2
found no effect on the score at 10 or at 40: the plan's choices are dominated by the worth of the
customers, and the cash it keeps changes little. To revisit with the supply agent's numbers.

### W4f. Full standings, arena field on generated maps with ZONE_PARALLEL (6 games)

    $PY -m arena.apex_league --field arena --format generated-par --ours apex_predator,enhanced_v3,enhanced_v4 \
        --games 6 --workers 2 --seed parallel-confirm2

| team | mean place | wins | top 3 | DNQ | net worth / budget | paid |
|---|---|---|---|---|---|---|
| **apex_predator (integrated defaults)** | **3.67** | 50% | 67% | 0% | 23.52 +- 3.94 | 77% |
| gpt62_sovereign_v2 | 4.50 | 33% | 50% | 0% | 23.20 +- 6.14 | 88% |
| opus-panther | 5.00 | 17% | 67% | 0% | 22.36 +- 5.86 | 53% |
| sol_compounder_v2 | 5.67 | 0% | 50% | 0% | 20.48 +- 3.64 | 90% |
| kelly_bidder | 6.17 | 0% | 17% | 0% | 18.26 +- 3.35 | 28% |
| enhanced_v4 | 7.17 | 0% | 0% | 0% | 18.24 +- 2.94 | 82% |
| opus-gamma | 8.17 | 0% | 17% | 0% | 16.80 +- 2.46 | 81% |
| enhanced_v3 | 9.83 | 0% | 0% | 0% | 14.77 +- 3.17 | 77% |
| opus-geno | 12.33 | 0% | 0% | 0% | 12.24 +- 5.95 | 92% |

(Full table: `experiments/apex_parallel/probes/results/v5_league.txt`.) In this line-up no rival plays
`enhanced_v3` (our own `enhanced_v3` sits in the same games, but the apex seat does not bid like it),
so the copy effect of W4 does not apply; six games are few (the baseline league before the
modules had `enhanced_v3` at 8.67 over 30 games).

### W4g. The real line-ups in ZONE_PARALLEL (`realpar`, seed `parallel-confirm2`, 2 games each)

    $PY -m experiments.apex_parallel.arms --arm v3=... --arm par=... --arm v4=... \
        --cells real20:sunday40:par,real13:practice13:par,real17:practice17:par,real20b:sunday40:par,realg20:practice20:par \
        --games 2 --seed parallel-confirm2 --workers 2 --out w1_realpar.json

All five are 40-store maps (practice20 too): the module stands aside and every game of `par` is the
game of `enhanced_v3` (same scores to the credit). Mean place v3 / v4: real20 11.5 / 11.0, real13
4.5 / 2.0, real17 6.5 / 6.5, real20b 9.0 / 4.0, realg20 7.5 / 10.5. No DNQ. (The clones never played
this format and their late lots are softer than the real ones: one more field, not ground truth.)

### W6. The worth of cash from the supply module's curve (06:30, at the coordinator's request)

The supply agent measured, with the supply module on (confirm seed, same stores, cash set after the
auction), a kept credit worth 6-9 at 5k, about 4 at 8k, about 2 at 15k and face value from 25k up.
In the terms of the setting (marginal worth = `parallel_cash_value` + `parallel_capital_worth` x m^2,
m = share of the need still missing): `parallel_capital_ticks` = 2.2 makes the need 25,200 for two
stores on a 20-team generated map (11,476 per store at 2.0, W4e), and `parallel_capital_worth` = 9
gives 6.8 at 5k, 5.2 at 8k, 2.5 at 15k and 1.0 from 25k. My own `cash0.py` (W4e: 18 / 8 / 3 / 3 in the
bands 2-6k / 6-12k / 12-20k / 20-35k) agrees within its intervals. `parallel_cash_floor` = 0.05: no bid
of the plan leaves less than 5,000 (credits under it are not measured; the seed money alone keeps 3,000
per store). W2 found no effect of the premium on the score at 10 or 40 with `enhanced_v3`'s shop; the
measurement with supply on:

    $PY -m experiments.apex_parallel.arms --arm cap='{"kind":"spicebot","strategy":"apex_predator"}' \
        --arm nocap='{... "set":{"parallel_capital_worth":0.0,"parallel_cash_floor":0.0}}' \
        --cells openai2:generated:par,strong19:generated:par,pricewar19:generated:par --games 3 --seed parallel-confirm2

Integrated defaults with the curve against the same without it, 9 paired games: **+3.9% +- 6.7%**, rank
-0.11 +- 0.51, 1 better / 1 worse (openai2 -0.3%, strong19 +11.1% +- 19.6% with 553 customers against
482, pricewar19 +0.8%); paid 80% against 81%; no DNQ. No effect measured: the curve rarely changes a
bid, because what the plan expects from customers dwarfs the cash premium. It is on because the
coordinator asked for it and nothing measured says it hurts; nine games cannot say it helps.

### W7. The red team's DNQ on Default ZONE_PARALLEL (06:36)

    cd <snapshot of 2778bf3>/spicebot; REDTEAM_SHADOW=apex_predator $PY -m arena.hostile_probe --auction-only \
        --focus '{"kind":"spicebot","strategy":"apex_predator"}' --base arena20 \
        --hostile hostile_coalition19,hostile_closer2_19 --map default --auction par --games 12 --workers 2 --seed redteam-dev4

| line-up | DNQ | one store | customers | paid |
|---|---|---|---|---|
| arena20 | 0/12 | 12/12 | 148 +- 27 | 68,058 |
| four deniers (`hostile_coalition19`) | **1/12** | 11/12 | 89 +- 16 (paired -59 +- 36) | 84,566 |
| two closers (`hostile_closer2_19`) | **1/12** | 9/12 | 121 +- 41 (paired -26 +- 44) | 60,978 |

**The integrated defaults reproduce the red team's DNQ exactly** (same seed, same rates as its
`enhanced_v3` run). On Default the planner stands aside (`parallel_spare_stores`; 0.6 stores per slot)
and every store-less call is "first store at risk" anyway, so these bids are the adaptive
protections' (`AdaptiveAgent._first_store_bid` and the parallel path of `AdaptiveAgent._choose_bid`),
the same code in both auction formats. NOT FIXED: the candidates (a team-name tie spread; all the cash,
sent as the lot opens, once a DNQ is possible; the at-risk logic started before the last lot on scarce
maps) change the protections every module relies on and need their own validation; the at-risk path
of zone-parallel auctions is the next item of this module. The red team found no effect of walls of
bids (`hostile_flooder`) on this planner (Default par, `redteam-dev8`: four flooders +35 +- 35
customers, one flooder -13 +- 41; `docs/apex/redteam.md`, A4).

### W5. Risks, when to switch it off, open questions

* **What the module now does**: on maps with stores to spare (generated maps), it chooses both
  stores of a team with one sealed bid per lot at the final call, planned against the lots still to
  come; everywhere else, and whenever a first store is at risk, `enhanced_v3` decides.
* **Simulator dependence.** Every number rests on the simulator's auction timing (one early answer
  per slice, one sealed bid per lot that nobody can answer) and on our own opponents. On the
  practice server rounds last 10 s; a live bot sees the first event of a lot possibly with one round
  open (then the one-round logic answers an early call, which in `enhanced_v3` bids nothing before
  the final call).
* **Lobby count.** `parallel_spare_stores` divides by `obs.team_count`. With teams in the lobby that
  do not play (24-27 counted for 20 in the practice matches) a generated map looks like 1.1-1.25
  stores per slot and the module stands aside, unless the module `auction`'s
  `auction_playing_teams` (on by default) corrects the count from the standings. Measured alone
  (`"modules":["parallel"]`) in the simulator this cannot happen (no extra lobby teams).
* **strong19 loses on generated maps** in every run so far (auction-only before the pause:
  545 / 570 customers; W1 -9.2% +- 6.1%; W2 -8%). Not explained; a field of classic rivals that buy
  well. If the real field looks like strong19 rather than arena20 or openai2, switch the module off.
* **Switch off** (`parallel_plan = false`) if the confirm seeds do not show it level with
  `enhanced_v3` on generated maps; with it off the bot is `enhanced_v3` in parallel auctions (test
  `test_with_its_switch_off_every_answer_is_the_one_of_the_strategy_without_it`).
* **Open**: why the plan's second store on full maps is worse than `enhanced_v3`'s (W1/W2: same
  customers, lower score: zone-mates or rating dynamics, not measured); the plan spends all but the
  seed money whenever its win-chance curve keeps rising (the rivals' "unit" is large late in the
  auction); `parallel_foresight` below 1 (helped v3copies5 and pricewar19 in auction-only screens) never
  tried in whole games; carrying the learned price curve between rounds of a series (kept apart in
  `parallel_sales`, cleared today).

## Findings before the pause (auction only, seed `parallel-dev`)

### 1. The mechanism and the module (as written before the pause; still true)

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

### 3-5. (Superseded)

The lists "implemented but not measured", "in progress" and "next steps" of the pause are replaced
by the STATUS section at the top: the unit tests have been run and fixed, whole games have been
played (W1-W3), the `@scenario` cells, decision time, series and `cash0.py` are in STATUS.
Not done from the old list: the 240-auction screen of `parallel_foresight`, the duel of
`gemini-carbon`'s early seed bids, early bids of our own (old step 8).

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
