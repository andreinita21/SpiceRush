# apex_predator, module `pricing`

## STATUS (resumed 6 December 2026, 04:17; this update 07:43)

Resumed from the STATUS AT PAUSE below (kept as the hand-over of the first session). Branch
`apex-pricing`, merged with `apex-predator` at 04:20 (d076ea8), 04:50 (e5d892e: game 20,
`rating_investor`, `investors19`, `enhanced_v4`) and 05:58 (5352791: the five real-field cells).

**Defaults: `pricing_defend` is ON (since 07:35); the plan and the readings stay OFF**
(`pricing_plan`, `pricing_exact_reading`, `pricing_top_reading`). With all four off the module is
`enhanced_v3` (unit test; `+0.00` in 4 duel games). The defence values a rating point more only while
the store's own rating falls, on the shelf price only (sec. 3 item 4, sec. 4.8).

**Headline** (paired duels against `enhanced_v3`, score B/A - 1, 95% interval, B better / A better):

| arm (module alone, `"modules":["pricing"]`) | where | seed | games | score |
|---|---|---|---|---|
| plan alone | 14 cells (sec. 4.2) | `pricing-dev2` | 56 | -0.7% +/- 1.3% (23/33) |
| plan + exact + top, value x0.7 ("PXT7") | 15 cells (sec. 4.2) | `pricing-dev2` | 60 | +0.3% +/- 1.0% (31/29) |
| PXT7 | the five real-field cells (`real`) and four others | `pricing-confirm2` | 36 | -0.3% +/- 1.1% (16/20); real cells alone 0.0% +/- 1.6% (9/11) |
| plan alone / PXT7 | red team's dumpers and predator, 300 ticks | `pricing-dev3` | 18 / 18 | 0.0% +/- 2.1% / +0.1% +/- 2.3% |
| PXT7 inside the integrated bot (defaults + PXT7 against defaults) | 8 cells | `pricing-dev2` | 32 | -0.1% +/- 1.0% (17/15) |
| **`pricing_defend`** next to two dumpers, `real20` / `investors19` / `arena20`, 500 ticks | 3 cells | `pricing-confirm3` | 18 | +3.7% +/- 1.5% (6/0) / +5.0% +/- 5.3% (5/1) / -3.7% +/- 8.4% (2/4); dev seed +1.9% / +4.2% / +1.3% |
| **`pricing_defend`**, no attacker (real20, arena20, investors19, pricewar19), 500 ticks | 4 cells | `pricing-confirm3` | 24 | +0.3% +/- 1.1% (14/10) |
| **`pricing_defend` inside the integrated bot** (defaults + defend against defaults) | real20 / arena20 with 2 dumpers, both without | `pricing-confirm3` | 24 | +4.6% +/- 0.6% (6/0) / +3.8% +/- 5.6% (3/3) / +0.1% / +0.1%; all +2.1% +/- 1.6% |
| `enhanced_v4` against `enhanced_v3` (the arm asked for; a whole strategy, mostly its auction) | 8 cells | `pricing-dev2` | 32 | +8.3% +/- 10.4% (22/10); `investors19`, same stores: +13.3% +/- 2.0% (4/0) |

Outside the simulator (rivals scripted or frozen, so the field does not answer): zone laboratory,
the plan +1 to +8% of a store's profit in every field, never below v3 (sec. 4.1, 4.5), and +2.6 to
+17% next to a dumper or the predator, within 1 to 6% of the best path with foresight where v3 is 8
to 17% below it (sec. 4.3); real seats with rivals frozen, game 20: plan +2.6%, PXT7 +3.0% over v3 on
six stores of the winners (sec. 4.5); game 13 (paused session): +8.5% / +3.1% plan, +14.9% / +7.4% plan
with exact reading, v3 +2.8% / +1.9% over as played.

**Why the simulator and the rest disagree (open).** In the simulator's generic fields the zone
follows the plan down (probe of `pricewar19:default`: zone average 0.7 lower, the extra rating paid
for by the lower price) and the added units cost more (+0.35 to +1.08 a delivered unit, a supply
interaction that the integrated supply module removes there). The real leaders do NOT follow their
zones (`following` on five exports: slope -0.10 to +0.16 for Nutmeg, Clove, Diana 2, Andrei,
Diana 1, αZ; our own bots 0.33 to 0.79), which is the case the laboratory and the replays describe.
But the real-field clones, which price by such schedules, show no effect either (0.0% +/- 1.6% on
the five `real` cells, confirm seed): so a non-answering field is not enough, and what else the
replays leave out (goods without limit at list cost, the supply plan answering the plan's volumes)
is the likely rest. The probe on `real13` says it: against the game-13 clones (zone at about 30) both
arms stay above the zone, our goods cost 21 to 25 a unit, and the plan's one-credit cut buys no
rating (sec. 4.2). The simulator says "no effect", not "harm".

**Checks at 07:42 (with the defence on):** the whole unit suite passes except three tests that are not
this module's (`test_apex_parallel.py`: two; `test_opponents_opus.py::...[11-blind-parallel]`, known);
`ruff check src arena`: the six findings of the team's merge, none in this module's files; switches
off = `enhanced_v3` (+0.00); kept agent = fresh agent (series, also next to dumpers).

**Done since the resume**
* Tests: every test of `tests/unit/test_apex_pricing.py` switches the other modules off
  (`OTHERS_OFF` = `"modules": ["pricing"]`; supply's defaults had broken the identity test). New
  tests: the solver (`_pricing_solve`), the exact reading against a known rival, the top reading
  with the switch on. 19 pass.
* `pricing_top_reading` did nothing when first switched on (the bound it reads at the top equals
  the belief whenever we charge the hold price). Fixed with `pricing_top_step` (0.25): the belief
  creeps up while the rating stays at the top and our price tests it; the next dip gives an exact
  reading. Test: rival 30 -> 34 while we hold the top; belief stays 30.14 without, reaches 34.0 with.
* Discount guard under the exact reading (priority 1): a tighter guard is not the fix (0.15 and 0.10
  trade the -4.8% for losses where rivals do not react); hedging the values (x0.7) removes it
  (+1.7%) at -2.2% against three v3 rivals (sec. 4.1). The loss is the plan's model treating the
  field's lagged following as an immediate partial response.
* **Zone defence (coordinator, 06:25):** `pricing_defend` built, measured and switched on (sec. 4.8):
  the plan (PXT7) next to dumpers at 500 ticks is -3.9% +/- 3.0%; letting the rating go -26%;
  valuing it at twice the product -7.6%; the defence on the shelf price only +2.5% (dev, 14/4) and
  +1.7% (confirm, 13/5; +3.7% 6/0 in `real20`), +4.6% (6/0) inside the integrated bot, 0 without an
  attacker. Mechanism in the arena: the zone follows our price down (probe), so only a modest share
  of the damage can be recovered by price.
* **`enhanced_v4`'s +13% in `investors19`** (coordinator, 06:50): supply, not price (sec. 4.9):
  unit cost -0.6 to -1.05 a unit from gemini-carbon's ordering and from `growth_start`; prices within
  0.4 credit of v3's. Passed to the supply agent.
* Full simulator, both arms, 15 cells; hostile cells; probe of the worst cell; lab of the leaders'
  rule and the investor in our seat; lab of five zone attacks with the best path; `following` on
  five exports; replay of game 20; timing; series; scenarios (sec. 4.2 to 4.7).

**Not done / not verified**: a plan without half measures (cut deep enough to gain rating, or not at
all; sec. 4.2, probe of `real13`); a marginal unit cost in the plan (would address part of the supply
interaction); `@target95` and `@crowded` scenarios; copies (`apexcopies5/10`) in the simulator (the
lab's four copies do not race: each earns 1.4% (plan) to 11.2% (exact reading, x0.7) more than four copies of v3); the
`replay --best` search in real seats; a fall-back when the readings do not fit hidden settings
(scenarios at 2 games each: `@ratefast` -4.6% and `@dpc1` -8.6%, both 0/2, are the ones to repeat).

**Next** (if the coordinator wants more): decide by policy, not by the simulator, whether the real
field answers; if one wants the plan on in a real match, PXT7 is the configuration
(`{"pricing_plan":true,"pricing_exact_reading":true,"pricing_top_reading":true,"pricing_value_weight":0.7}`),
no effect measured in the simulator (alone +0.3% +/- 1.0%, inside the integrated bot -0.1% +/- 1.0%),
+3.0% over v3 in the game-20 winners' seats with the rivals frozen, +1 to +8% in the laboratory.

## STATUS AT PAUSE (6 December 2026, about 04:05; paused on the user's request; hand-over of the first session)

Kept as written at the pause (its "next steps" are superseded by the STATUS above; sections 3 to 7
were written after the resume). This section is the hand-over: a later session can continue from this
file and the branch `apex-pricing` alone.

**In one paragraph.** The mathematics is done (section 1) and the plan built on it works in the zone
laboratory (+1 to +8% of a store's profit against `enhanced_v3` in every scripted field but one) and
in a replay of our own seats in a real match (+3 to +15%, rivals frozen). In the FULL simulator
nothing is confirmed: the only finished cell with the corrected solver shows no effect
(`pricewar19:sunday40:seq`, score -0.2% ± 2.9%). All pricing switches are therefore OFF in
`config/defaults.toml`: `apex_predator` plays like `enhanced_v3`. No confirm seed has been used yet.

### What is in the branch

| file | state |
|---|---|
| `src/spicebot/strategy/apex/pricing.py` | `PricingMixin`: the plan (`pricing_plan`), the exact reading of the zone (`pricing_exact_reading`), the one-sided reading at the top rating (`pricing_top_reading`), cash guard, discount guard, measured response of the field, fall-back to `enhanced_v3`. State reset on a new game; `PricingKnowledge` kept apart |
| `src/spicebot/strategy/apex_predator.py`, `config/defaults.toml` | 17 keys `pricing_*`; the three behaviours (`pricing_plan`, `pricing_exact_reading`, `pricing_top_reading`) are off; `pricing_cash_guard` is on but does nothing without the plan |
| `tests/unit/test_apex_pricing.py` | 15 tests, pass. None covers the exact reading, the top reading or `_pricing_solve` yet |
| `tests/unit/test_apex_predator.py` | NOT my file: one line changed, `MEANT[PricingMixin] = {"__init__", "actions", "_learn_rival_prices", "_best_for_rating"}` (the coordinator's registry of methods a module replaces on purpose; without it that test fails) |
| `arena/apex_pricing_lab.py` | one zone on the real rules engine: scripted rivals, best path by search, old replay of two zones of the E43 match |
| `arena/apex_pricing_probe.py` | per-tick truth of full simulated games (phases, cost per unit, believed zone average against the real one) |
| `arena/apex_pricing_real.py` | NEW: the four server exports: `rules`, `engine`, `recon`, `rating`, `following`, `replay` (see below) |
| `experiments/apex_pricing/*.py` | one-off scripts behind numbers quoted here (`lab_table.py`, `zones_of.py`, `price_check.py`, `demand_check.py`), and the partial bench output |

Checked at the pause: `pytest tests/unit/test_apex_pricing.py tests/unit/test_hardcoding_audit.py
tests/unit/test_apex_predator.py` (24 pass), `ruff check` on the files above. NOT re-run after the
last merge of `apex-predator` (949e05c): the whole unit suite, `ruff check src arena`, and the
all-switches-off duel (`+0.00` was last seen before the plan was rewritten; by construction the
overrides call `super()` when the switches are off, and a unit test compares 80 ticks with v3).

Common shell setup for every command below:

    cd /home/razvan/SpiceRush-wt/apex-pricing/spicebot
    PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
    E=/home/razvan/SpiceRush/spicebot/battles/exports
    G7=$E/20261205-234255-game7-practice-fixed;  G12=$E/20261206-010602-game12-practice-fixed
    G13=$E/20261206-015024-game13-practice-base; G17=$E/20261206-023059-game17-practice-base
    PLAN='{"kind":"spicebot","strategy":"apex_predator","set":{"pricing_plan":true}}'
    PLANX='{"kind":"spicebot","strategy":"apex_predator","set":{"pricing_plan":true,"pricing_exact_reading":true}}'
    EXACT='{"kind":"spicebot","strategy":"apex_predator","set":{"pricing_exact_reading":true}}'

### Measured so far

**1. The solver of the plan was wrong and is fixed.** The forward-backward sweep that replaced the
whole path each sweep does not converge: it alternates for ever between a cheap and a dear path
(on the hand-made model of the unit tests: 640,808 where the model's best path, by coordinate
ascent, earns 688,375, i.e. 7% lower; the values of a rating point alternate 47,130 / 132,332).
Every plan number produced before this fix (the plan columns of the tables in my earlier notes, and
the first simulator duel below) came from that solver. Fix: each sweep moves each step by ONE price;
a plan that starts from nothing gets as many sweeps as there are prices, later ticks start from the
last tick's plan with `pricing_plan_sweeps` (2); the values are averaged over ticks
(`pricing_value_memory` 0.8) because a path that just touches 5.0 and one a hair below value a point
very differently (72,991 against 103,111 in the model). From three different starts the fixed sweep
ends on paths worth 679,569 to 687,596 (98.7 to 99.9% of the best). Unit test:
`test_the_plan_is_close_to_the_best_path_of_its_own_model`.

**2. Zone laboratory, fixed solver** (`PYTHONPATH=src:. $PY experiments/apex_pricing/lab_table.py`;
one zone of 470, four stores, 500 ticks, goods without limit at 20.17; profit of our store against
`enhanced_v3` in the same seat; no seeds, the fields are deterministic):

| field | v3 profit | exact reading only | plan | plan + exact reading |
|---|---|---|---|---|
| fixed33 | 551,657 | +0.0% | +7.0% | +6.9% |
| leader31 | 498,509 | -0.0% | +8.0% | +7.8% |
| collapse | 634,124 | +0.0% | +8.0% | +7.8% |
| followers | 704,722 | -0.7% | +2.2% | +1.7% |
| mixed | 620,697 | +0.2% | +1.6% | +0.8% |
| attack28 | 358,998 | -0.8% | +5.5% | +3.1% |
| fixed38 | 675,973 | +0.2% | +1.3% | +1.7% |
| myopic | 722,003 | +0.2% | +2.0% | +2.2% |
| three `enhanced_v3` rivals | 492,645 | -0.6% | +2.3% | -0.4% |
| four copies of the arm itself (profit of one) | 492,645 | 493,862 | 499,456 | 504,403 |
| real zone 10 of E43 | 719,284 | +0.6% | +0.1% | +1.3% |
| real zones 3 and 7 of E43 | 1,184,118 | +0.1% | +1.3% | +0.3% |
| fixed33, 150 ticks | 156,217 | +0.0% | +2.3% | +2.4% |
| followers, 150 ticks | 186,103 | -0.0% | +3.1% | +2.3% |
| fixed33, store in two zones | 1,103,314 | +0.0% | +7.0% | +6.9% |
| followers, two zones | 1,409,444 | -0.7% | +2.2% | +1.7% |
| mixed, two zones | 1,146,869 | +0.0% | +1.1% | **-4.8%** |

Against the best path with foresight (section 2: fixed33 605,985) the plan gets 97.4%, v3 91.0%.
Four copies of the plan in one zone do not race to the floor (each earns 1.4 to 2.4% MORE than four
copies of v3). Decision time in the lab: mean 1.3 to 2.4 ms, p99 1.8 to 4.1 ms (one store).
The loss in "mixed, two zones" with the exact reading: price 24.7 against a zone at 28.5 in ticks
0-100 (v3's fit: 28.3 against 30.4). Cause, not yet fixed: `pricing_max_discount` 0.2 was chosen
while the belief was v3's fit, which reads the rivals 1 to 3 credits too dear; the same 20% under a
true reading is a deeper cut, and part of that field follows it down.

**3. Full simulator** (`PYTHONPATH=src $PY -m arena.apex_bench --b "$PLAN" --cells <cells> --games 6
--workers 3 --seed pricing-dev`; A is `enhanced_v3`; rank B-A and score B/A with 95% intervals):

| what | cell | rank B-A | score B/A | B/A better |
|---|---|---|---|---|
| OLD solver, no cash guard, v3's fit | `pricewar19:sunday40:seq` | | -2.1% ± 2.9% | 2/4 |
| same | `arena20:sunday40:seq` | | -4.3% ± 3.4% | 1/5 |
| same | `openai2:sunday40:seq` | | +2.0% ± 2.0% | 4/2 |
| same, three cells together | | +0.167 ± 0.427 | -1.5% ± 2.0% | |
| FIXED solver, cash guard on, v3's fit | `pricewar19:sunday40:seq` | +0.00 ± 0.00 | -0.2% ± 2.9% | 3/3 |

The last row is the only simulator result of the current code (output kept in
`experiments/apex_pricing/bench_plan_pricing-dev_partial.txt`); the run was stopped by the pause
before `arena20` and `openai2` finished. "No effect measured" is the honest reading of all of it.
The probe of the old run (`arena.apex_pricing_probe --cell arena20:sunday40:seq --games 3 --seed
pricing-dev`, A = v3 1,907,598, B = plan 1,852,046) located the loss in ticks 0-100: same units
sold (264.6 against 268.0 a tick) but goods at 25.17 a unit against 23.65: the plan's larger free
plan made the cash-short supply sign shorter contracts. That is what `pricing_cash_guard` (on by
default: while cash cannot pay the longest contract for the plan's units, the free plan is v3's)
is for; its effect is NOT measured yet.

**4. The four real matches** (`PYTHONPATH=src $PY -m arena.apex_pricing_real <command> $G7 $G12 $G13 $G17`).

* *Trap in the exports*: the `price` column of `stores_by_tick.csv` is a snapshot that already shows
  the next tick's price on 0.02 to 5% of rows (846 of 18,343 store-ticks with sales in game 7, 474 of
  17,203 in game 12, 441 of 16,924 in game 13, 3 of 14,852 in game 17). The price in force on tick t
  is the last row of `db/price_changes.csv` with TICK < t: it equals revenue/sold on 67,322 of 67,322
  store-ticks (`experiments/apex_pricing/price_check.py`). The loader uses that. A store with no
  price set has its whole pool as demand (and loses 0.04 a tick with an empty shelf): server and our
  engine agree.
* `rules`: 48,461 one-tick rating changes (11,210 + 11,661 + 10,620 + 14,970), every one within
  1e-9 of our formulas. `engine`: every store replayed as recorded on our rules engine reproduces
  every sale (71,500 store-ticks, 100%) and every rating (largest error 1.4e-13 in game 13; the
  other three were printed rounded: 0.0000), on three maps
  (Sunday40, practice-base-20261218, practice-base-20261222; reservation price 61.71, 64.29, 62.14).
  So the customers-from-ratings model is exact; model and reality can differ only in what rivals do.
* `recon` (every owned store as the observer, public ratings and its own sales only):
  the zone average from our own rating change is EXACT on every clean reading: 29,012 readings of
  one-zone stores (6,300 + 6,262 + 7,118 + 9,332), largest error 0.0; for a store in two zones the
  same formula gives exactly the harmonic mean of its two zone averages weighted by its sales
  (13,833 readings). Each rival's price `p_j = A (1 - (change_j - 0.004)/0.05)`: exact (the whole
  number itself) for a one-zone rival below the bounds that served everybody: 33,116 readings
  (5,990 + 6,450 + 8,794 + 11,882), all right, and the result is a whole number exactly then, so
  the test "is it an integer" tells a good reading from a bad one with no false positive. Not
  readable this way: part-served rivals (27 / 32 / 477 / 37 readings, flagged by the integer test),
  rivals in two zones seen from one (median error 0.55 to 0.87, 90th percentile 1.4 to 2.6), rivals
  on a rating bound (1,427 / 1,560 / 2,119 / 1,232, 5 to 11% of the rival readings), closed or empty
  shelves (recognised).
  Clean own readings: 9,840 of 18,962 store-ticks, 9,704 of 19,461, 9,407 of 17,964, 14,039 of
  14,970; the first three captures lack the rating on about 100 ticks each, a live bot sees all.
  This per-rival reading is in the analysis tool only; the BOT uses the zone average part
  (`pricing_exact_reading`) and each store's rating drift.
* What the bot itself believes in a real seat (game 13, our two stores; believed minus real
  sales-weighted price of the rivals): v3's fit +0.30 / +0.42 on average, 0.46 / 0.64 absolute;
  v3's fit while the plan prices lower +0.78 / +0.85, absolute 0.95 / 1.06; exact reading ±0.01,
  absolute 0.10 / 0.11.
* `rating`: where the money is. Per team: customers at the start (ratings all 3.0), all-in cost of
  a unit sold, earned per start customer, and the same at the list cost 18.15 (pricing alone):

  | game | team | customers at start | unit cost | earned per start customer | at list cost |
  |---|---|---|---|---|---|
  | 7 | Nutmeg House (1st) | 476 | 18.95 | 5,261 | 5,557 |
  | 7 | Clove House | 366 | 18.81 | 5,991 | 6,265 |
  | 7 | Ioan 1 | 430 | 20.42 | 4,933 | 5,776 |
  | 7 | Stefan 1 | 401 | 19.68 | 4,969 | 5,548 |
  | 7 | ours, `enhanced_v2` (5th) | 392 | 21.34 | 4,422 | 5,441 |
  | 12 | Diana 2 (1st) | 432 | 19.34 | 6,388 | 6,926 |
  | 12 | Andrei 70% | 449 | 19.41 | 5,111 | 5,558 |
  | 12 | Ioan 1 | 494 | 21.38 | 4,488 | 5,701 |
  | 12 | ours, `enhanced_v2` (7th) | 371 | 20.67 | 4,840 | 5,691 |
  | 13 | Diana 1 (1st) | 523 | 20.03 | 4,825 | 5,563 |
  | 13 | Diana 2 | 510 | 20.09 | 4,537 | 5,241 |
  | 13 | Andrei | 447 | 20.33 | 4,380 | 5,027 |
  | 13 | Stefan 1 (one store) | 282 | 20.41 | 5,350 | 6,315 |
  | 13 | ours, `gpt62_apex_v2` (11th) | 256 | 21.65 | 3,696 | 5,114 |
  | 13 | ours, `gpt62_blackout_v2` | 339 | 22.75 | 2,907 | 4,758 |
  | 17 | Diana 2 (1st) | 684 | 19.33* | 4,504* | 4,913 |
  | 17 | Diana 1 | 452 | 19.19* | 4,965* | 5,356 |

  (*game 17: the first row of `teams_by_tick.csv` is taken before the auction is paid, 100,000 for
  everybody, so cost and earnings are off by the auction payment; to fix in `Match.team_cost`.)
  Reading: the winners have 430 to 680 customers at the start where we had 256 to 392 (the
  auction), and pay 18.8 to 20.3 a unit where we paid 20.7 to 22.8 (supply). At equal cost our
  pricing earned per customer between +2% and -8% of most top teams (game 7: 5,441 against 5,557
  for the winner; game 12: 5,691 against 5,558 to 5,856; game 13: 5,114 against 5,027 to 5,563).
  The three larger gaps (Clove in game 7 -13%, Diana 2 in game 12 -18%, Stefan 1 in game 13 -19%)
  go with large gains of share (+28%, +75%, +21% of customers); whether a zone-mate collapsed next
  to them is not looked up yet.
* Did reaching 5.0 matter? Customers against the start, by phase (2-50, 51-150, 151-300, 301-500):
  Nutmeg (game 7) 1.01 / 1.04 / 1.08 / 1.11 with rating 3.21 / 3.67 / 4.45 / 5.00 and a price 0.5 to
  1.4 under its zone the whole game (34.4 against 35.8 at the end); Clove 1.05 / 1.14 / 1.23 / 1.28;
  Diana 2 (game 12) 0.97 / 1.04 / 1.22 / 1.75 with 32.9 / 27.1 / 31.1 / 37.8 against a zone at
  32.4 / 28.9 / 31.5 / 37.2 (the +75% needs a zone-mate that collapsed: which one is not looked up
  yet); Diana 1 (game 13) 0.91 / 1.01 / 1.18 / 1.17 with rating 2.23 / 2.81 / 3.46 / 3.79, never near
  5.0; Diana 2 (game 17) 0.99 / 0.99 / 1.01 / 0.99 with rating up to 4.80: no share gained at all,
  it won on 684 customers and a unit cost of 19.3. Our `enhanced_v2`: 35.3 / 30.6 / 34.5 / 38.9
  against a zone at 34.1 / 31.8 / 33.7 / 36.8 in game 7 (rating 4.16 at the end, share 1.02) and
  31.2 / 30.8 / 34.4 / 39.2 against 32.0 / 30.5 / 33.0 / 37.2 in game 12 (rating 3.99, share 1.13).
  So: share is relative; the top rating is worth what the zone-mates do NOT reach. The leaders
  stay a little under their zone to the end; we go above it from tick 150. The leaders' customers
  in the last 200 ticks are 11 to 28% above the start (Diana 2 in game 12: 75%; in game 17: none).
* The attacker (game 13, "Bot 6" at 26.0, its cost, for 500 ticks; zone 16, 667 people;
  `PYTHONPATH=src:. $PY experiments/apex_pricing/zones_of.py $G13 "Bot 6" "Bot 7"`): price by phase,
  final rating, and profit per start customer at list cost: our store 50 (`gpt62_apex_v2`)
  33.3 / 27.6 / 29.0 / 31.5, rating 4.37, 5,158; Diana 2's store 41.3 / 27.9 / 28.4 / 36.5, 3.54, 4,503;
  Erikobot-1, which held 31.6 / 31.8 / 34.0 / 34.6: rating 3.02 / 2.65 / 1.55 / 0.95, units 124 down to
  42 a tick, 3,297. In the attacker's other zone: 4,629 to 5,128. In zones where "Bot 7" never
  supplied: 5,717 to 6,859. So next to a rival at cost: staying 2 to 5 above it kept the rating and
  earned 56% more than holding at 32-35; nobody there earned what a normal zone pays.
* The first 50 ticks with 8,000 in cash (Diana 1, game 13): 148 units a tick against 451 later,
  everything sold (served 1.00) at 43.9 against a zone at 35.0, rating down to 2.23. Given a short
  shelf the clearing price is right: below it the empty shelf costs up to 0.04 a tick (or, staying
  just above 80% served, trades 0.004 of fulfilment for 0.0046 of price term at 3 credits a unit);
  above it sales and rating both fall. Whether to start short is the auction's and the supply's
  decision: Diana 1 earned 4,825 per start customer, Stefan 1 (one store, cash from the start)
  5,350, but on 523 customers against 282.
* `replay`: a strategy in a real seat, every other store charging what it charged and holding what
  it held, ratings by the rules (our effect on the rivals' ratings is counted; THEIR REACTION TO US
  IS NOT: they would have reacted). Our two seats in game 13, policies from tick 1, goods without
  limit, 21.18 a unit (`$PY -m arena.apex_pricing_real replay $G13 --team "Byte M3 Pro" --arm
  "exact=$EXACT" --arm "plan=$PLAN" --arm "plan+exact=$PLANX"`):

  | seat | as played | `enhanced_v3` | exact reading | plan | plan + exact |
  |---|---|---|---|---|---|
  | store 50 (zone of Bot 6 and Diana 2) | 646,443 | +2.8% | +3.4% | +8.5% | +14.9% |
  | store 63 | 347,922 | +1.9% | +2.1% | +3.1% | +7.4% |

  In store 50 `enhanced_v3` goes to 37.9 in ticks 301-500 next to the attacker and its rating falls
  to 1.80; the plan with the exact reading charges 24.7 / 24.7 / 30.0 / 38.1 and holds 3.4 to 4.5.
  Decision time, two stores: mean 3.9 ms, p99 7.7 ms, worst 9.5 ms; no error caught.

**5. `gemini-carbon`'s rival tomography against this module** (read: `strategy/gemini_carbon.py`,
`_learn_rival_prices`). Theirs runs only while OUR rating is on a bound (when v3's own reading is
silent), takes one-zone rivals below the bounds, assumes each served everybody, and fits one whole
price common to all rivals to their rating changes. Here: the zone average in closed form at every
rating from our own change (exact, see `recon`), each rival's own price in closed form with the
integer test (analysis tool only), and at the top the censored own reading as a lower bound
(`pricing_top_reading`, below). Not done: at the top, the rivals' ratios `p_j/A` give `A` exactly by
a quadratic when every seller in the zone is readable; theirs is the nearest thing to that.

### Implemented but NOT measured (treat as unproven)

* `pricing_top_reading` (written minutes before the pause): never run with the switch on, no test.
  Idea: at 5.0 the rating change is cut off, so the true change was at least what is seen, so the
  rivals charge at least the solved price; a belief below that is raised to it. It should end the
  stale belief at the top (measured before: 0.2 to 0.9 credits too low while we sit at 5.0).
* `pricing_exact_reading` and `pricing_cash_guard` in the full simulator; the fixed solver on
  `arena20` and `openai2`; any confirm seed; scenarios `@ratefast` and the others; copies
  (`apexcopies5/10`); 150 and 800 ticks in the simulator; `arena.apex_timing`; `arena.apex_series`.
* `arena.apex_pricing_real following` (do the two stores of a team each follow their own zone:
  slope of the price gap on the gap between their zones): written, never run.
* `arena.apex_pricing_real replay --best` (best path with foresight in a real seat): ran 14 minutes
  on six teams of game 13 and was stopped before it printed anything (output is buffered: run with
  `$PY -u`). One scripted replay takes 0.08 s, a seat about a minute.

### In progress at the moment of the pause

1. The duel `plan` / `plan + exact` / `exact` on three cells, seed `pricing-dev` (one cell done).
2. The best-path search in real seats (no output).
3. The decision how deep a cut to allow under an exact reading (the -4.8% above).

### Findings that are in no table yet

* Real leaders look like schedules, not followers (an impression from four of the six Diana
  stores, to be checked with `following`): they charge 27.7 to 28.3 in ticks 51-150 and 36.5 to 38.2
  from tick 301 whatever their zone charges (29.0 to 30.1); the House bots stay near 0.8 of the
  profit price all game. If `following` confirms it, the frozen-field
  branch of the model fits THESE rivals and the deep early cut pays against them (the replay above),
  while the simulator's `openai_plans` opponents follow the zone average by construction, so
  `openai2` cells test the opposite case. Both must not lose; the response estimate
  (`_pricing_response`, fall-back to v3 at slope 0.8) is what decides between them at run time.
* Pricing is not where most of the gap to the winners is: store size and unit cost are (table
  above). With foresight the best path beats `enhanced_v3` by 2 to 9% of a store's profit
  (section 2); the plan recovers half to four fifths of that in the lab (fixed33: 6.4 of 9.0
  points; followers: 2.2 of 4.0). It does not attempt the predation paths that are best against
  fixed38 and myopic rivals (22 for 150 ticks): the discount guard forbids them on purpose.
* v3's rating collapse next to an attacker (1.80 in the replay) is the largest single pricing error
  seen in the real data; the plan avoids it. Worth a simulator cell with an attacker at cost.
* Hidden settings: the module takes every rule constant from `obs.params`. If the real constants
  differ from the announced ones, the exact reading becomes inconsistent in a visible way (solved
  price at the peak or at 1 on many ticks). A check on that, falling back to v3's reading, is NOT
  implemented; the robust scenarios have not been run.
* Hypotheses 3 and 4 (first and last ticks): unchanged from the analysis, both under 0.5% and to be
  skipped: no rating is lost in the first 10 ticks of the real matches; selling stock off in the last
  ticks is worth about 0.06% of the last ticks' profit.
* Worth carrying to the next round on the same map (kept apart in `PricingKnowledge`, nothing
  carried yet): each rival's rating drift and price pattern, the measured response slope, the last
  plan, the game length; from the base: the rating constants and the demand curve.
* Assumptions towards the supply module: supply is sized from my free plan's units; while cash is
  short my free plan is v3's; the shelf price is never below the clearing price of the stock.

### Next steps, in order

Exact commands (after the shell setup above; one run at a time, at most 3 workers):

    # 1. whole unit suite and lint (five ruff findings in arena/campaign.py, live.py, server.py are not mine)
    PYTHONPATH=src $PY -m pytest tests/unit -q -x -p no:cacheprovider
    /home/razvan/SpiceRush/spicebot/.venv/bin/ruff check src arena tests/unit/test_apex_pricing.py
    # 2. all switches off must print +0.00
    PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells pricewar19:sunday40:seq --games 3 --workers 3 --seed pricing-dev
    # 3. the interrupted duel, one arm at a time (about 7 minutes each)
    CELLS=pricewar19:sunday40:seq,arena20:sunday40:seq,openai2:sunday40:seq
    for B in "$PLAN" "$PLANX" "$EXACT"; do PYTHONPATH=src $PY -m arena.apex_bench --b "$B" --cells $CELLS --games 6 --workers 3 --seed pricing-dev; done
    #    then PLANX with "pricing_top_reading":true, and with "pricing_max_discount":0.1 and 0.15
    # 4. mechanism (cost per delivered unit in ticks 0-100 must now equal v3's; belief error at the top)
    PYTHONPATH=src $PY -m arena.apex_pricing_probe --cell arena20:sunday40:seq --games 3 --seed pricing-dev --workers 3 --a '{"kind":"spicebot","strategy":"enhanced_v3"}' --b '{"kind":"spicebot","strategy":"apex_predator","set":{"pricing_plan":true,"pricing_exact_reading":true,"pricing_trace":true}}' --beliefs --table
    # 5. real data: do rivals follow their zone; best path and both policies in real seats (-u: unbuffered)
    PYTHONPATH=src $PY -m arena.apex_pricing_real following $G7 $G12 $G13 $G17
    PYTHONPATH=src $PY -u -m arena.apex_pricing_real replay $G13 --start 51 --best --team "Byte M3 Pro" --team "Diana 1" --team "Erikobot-1" --team "Stefan 1" --team "Andrei" --arm "plan=$PLAN" --arm "plan+exact=$PLANX"
    PYTHONPATH=src $PY -u -m arena.apex_pricing_real replay $G12 --start 51 --best --team "Diana 2" --team "Byte M3 Pro" --arm "plan=$PLAN" --arm "plan+exact=$PLANX"
    PYTHONPATH=src $PY -u -m arena.apex_pricing_real replay $G7 --start 51 --best --team "Nutmeg House" --team "Byte M3 Pro" --arm "plan=$PLAN" --arm "plan+exact=$PLANX"
    PYTHONPATH=src $PY -u -m arena.apex_pricing_real replay $G17 --start 51 --best --team "Diana 2" --team "α" --team "Byte M3 Pro" --arm "plan=$PLAN" --arm "plan+exact=$PLANX"
    PYTHONPATH=src:. $PY experiments/apex_pricing/zones_of.py $G12 "Diana 2"     # who collapsed next to it
    # 6. lab after every change of the guard: no arm may lose against v3 ("mixed, two zones" does today)
    PYTHONPATH=src:. $PY experiments/apex_pricing/lab_table.py
    # 7. confirm whatever wins (seed pricing-confirm), then sizes, copies, scenarios, timing, same-agent series
    PYTHONPATH=src $PY -m arena.apex_bench --b "$PLANX" --cells pricewar19:sunday40:seq,arena20:sunday40:seq,openai2:sunday40:seq,strong19:generated:seq,arena20:default:seq,arena20:generated:par --games 8 --workers 3 --seed pricing-confirm
    PYTHONPATH=src $PY -m arena.apex_bench --b "$PLANX" --cells arena20:sunday40:seq,strong19:generated:seq --games 6 --workers 3 --seed pricing-confirm --ticks 150
    PYTHONPATH=src $PY -m arena.apex_bench --b "$PLANX" --cells arena20:sunday40:seq,strong19:generated:seq --games 4 --workers 3 --seed pricing-confirm --ticks 800
    PYTHONPATH=src $PY -m arena.apex_bench --b "$PLANX" --cells copies --games 4 --workers 3 --seed pricing-confirm
    PYTHONPATH=src $PY -m arena.apex_bench --b "$PLANX" --cells arena20:sunday40:seq@ratefast,arena20:sunday40:seq@rateslow,arena20:sunday40:seq@target95,arena20:sunday40:seq@dpc1,arena20:sunday40:seq@dpc25,arena20:sunday40:seq@k2,arena20:sunday40:seq@k45,arena20:sunday40:seq@short,arena20:sunday40:seq@long,arena20:generated:seq@crowded --games 3 --workers 3 --seed pricing-confirm
    PYTHONPATH=src $PY -m arena.apex_timing --spec "$PLANX" --games 3
    PYTHONPATH=src $PY -m arena.apex_series --a "$PLANX" --b "$PLANX" --keep b

Around those commands: (1) add unit tests for `_pricing_solve` (two roots, the peak, no rival), the
exact reading, the top reading, and a second game on the same agent object with the exact reading
on; (5) fix `Match.team_cost` for game 17 first; (7) ship as defaults only what wins on the dev
seed AND holds on the confirm seed, otherwise the switches stay off; if a scenario misfires, add
the readings-do-not-fit fall-back to v3's reading; my share of decision time is 10 to 15 ms at p99
for two stores. Last: (8) write sections 3 onwards of this report (algorithm as implemented, every
measurement, what did not work, risks and when to switch the module off, open questions) and the
final message to the coordinator.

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


## 3. The algorithm as implemented (`strategy/apex/pricing.py`)

Every decision of `enhanced_v3` goes through `AdaptiveAgent._price_plan`; this module changes three
of its inputs and nothing else, so that with every switch off the decision is `enhanced_v3`'s
(unit test: 80 ticks, identical actions).

1. **What the rivals charge** (`pricing_exact_reading`, `_pricing_read_rivals`). `enhanced_v3`
   fits a whole rival price to our own rating change; the price term is a hump in the rivals'
   price (dear rivals sell nothing and leave the average to us), so a positive reading has two
   solutions and the fit jumps between them. Here the equation is solved on the rising branch
   (`_pricing_solve`: a scan of at most 96 prices, then 8 halvings), which for a store with one
   zone and rivals that served their demand is the zone's sales-weighted average exactly (section
   STATUS AT PAUSE, `recon`: 29,012 real readings, error 0.0). A rival short of stock reads dearer
   than it is (the model gives it its whole demand): +4 credits in a unit-test world where the
   rival sold out at 30.
2. **At the top rating** (`pricing_top_reading`, `pricing_top_step`). The change is cut off at
   5.0, so a reading there only bounds the rivals' price from below; the belief creeps up by a
   step a tick while our price tests it, and an exact reading comes back as soon as the rating
   dips (STATUS above).
3. **What a rating point is worth** (`pricing_plan`, `_pricing_view`, `_pricing_sweep`). Per store
   and tick: the zones are projected to the end of the game on `pricing_plan_steps` (16) steps,
   our rating under a planned price path, every rival's rating from the drift it shows
   (`pricing_drift_memory`); the co-states (value of one more point of ours, of one less for each
   rival) are summed backwards; the path moves one grid price per sweep towards the price that
   maximises the Hamiltonian (`pricing_plan_sweeps` 2 a tick, warm start from the last tick's
   path; values averaged over ticks with `pricing_value_memory` 0.8). The shelf price is then
   `enhanced_v3`'s search over the same candidates with `value = own co-state` and the rivals'
   co-states added (`_pricing_decide`), scaled by `pricing_value_weight`.
   Guards: the price never goes below cost x (1 + `min_margin`) nor below the believed rival price
   x (1 - `pricing_max_discount`); the measured slope of the rivals' price on ours
   (`_pricing_response`, prior `pricing_field_response`) enters the model, and from
   `pricing_follow_limit` (0.8) up `enhanced_v3` decides for that store; while cash cannot pay the
   longest contract for the plan's units the supply plan is `enhanced_v3`'s (`pricing_cash_guard`);
   any arithmetic or lookup error, a missing zone or no rival: `enhanced_v3` (`super()`).
4. **The defence of a bleeding rating** (`pricing_defend`, `pricing_defend_weight`,
   `_pricing_defence`; added at 06:40 for the red team's zone attack). Only on the shelf price
   (the call with the stock known), never on the plan that sizes supply: `enhanced_v3`'s value of a
   point is multiplied by `(rating_weight + s x (pricing_defend_weight - rating_weight)) /
   rating_weight`, where `s = min(1, -drift / 0.004)` is the share of the fulfilment reward the
   store's own rating is losing a tick (`drift` = its rating change, averaged with
   `pricing_drift_memory`). A store whose rating holds or rises keeps v3's value exactly. Weight 1.0
   is the full product of the frozen-field co-state (a point lost now is missing on every tick left);
   v3's 0.5 is measured best where ratings rise on their own.
5. **State.** Everything is reset when the tick goes back (a new game with the same object); what
   could be carried to the next round is kept apart in `PricingKnowledge` (nothing is carried).

## 4. Measurements since the resume

### 4.1 Zone laboratory: the discount guard under the exact reading

`PYTHONPATH=src:. $PY experiments/apex_pricing/lab_table.py '<arms>'` (profit of our store against
`enhanced_v3` in the same seat; fields as in the STATUS AT PAUSE table; deterministic, no seed).
`plan` alone (v3's fit, discount 0.2) is the paused session's column, re-checked unchanged.

| field | plan | +exact 0.2 | +exact 0.15 | +exact 0.10 | +exact, response prior 0.3 | +exact, value x0.7 | +exact +top | plan 0.15 |
|---|---|---|---|---|---|---|---|---|
| fixed33 | +7.0% | +6.9% | +5.4% | +4.1% | +7.1% | +7.2% | +7.0% | +5.4% |
| leader31 | +8.0% | +7.8% | +6.4% | +5.2% | +8.1% | +7.3% | +7.9% | +6.4% |
| collapse | +8.0% | +7.8% | +6.4% | +5.0% | +7.9% | +7.9% | +7.8% | +6.2% |
| followers | +2.2% | +1.7% | +0.9% | -2.1% | +1.9% | +2.3% | +1.7% | +0.7% |
| mixed | +1.6% | +0.8% | +0.3% | +0.2% | +1.3% | +1.5% | +1.3% | +0.5% |
| attack28 | +5.5% | +3.1% | +3.8% | +3.4% | +2.3% | +5.0% | +3.1% | +5.2% |
| fixed38 | +1.3% | +1.7% | -0.2% | -2.7% | +1.7% | +1.2% | +1.7% | -0.7% |
| myopic | +2.0% | +2.2% | -0.8% | -4.4% | +2.2% | +2.1% | +2.2% | -1.4% |
| three `enhanced_v3` | +2.3% | -0.4% | +0.5% | -1.8% | -0.6% | -2.2% | -0.4% | +1.1% |
| real zone 10 | +0.1% | +1.3% | +1.3% | +1.1% | +1.4% | -0.3% | +1.3% | -0.7% |
| real zones 3, 7 | +1.3% | +0.3% | +0.5% | +1.3% | +2.0% | +1.2% | +0.7% | +0.6% |
| fixed33, 150 ticks | +2.3% | +2.4% | +2.4% | +2.4% | +2.5% | +2.0% | +2.4% | +2.3% |
| followers, 150 ticks | +3.1% | +2.3% | +3.3% | +2.0% | +3.0% | +2.9% | +2.3% | +2.7% |
| fixed33, two zones | +7.0% | +6.9% | +5.4% | +4.1% | +7.1% | +7.2% | +7.0% | +5.4% |
| followers, two zones | +2.2% | +1.7% | +0.9% | -2.1% | +1.9% | +2.3% | +1.7% | +0.7% |
| mixed, two zones | +1.1% | **-4.8%** | -0.1% | +0.9% | -3.6% | +1.7% | -1.4% | +0.8% |
| sum | +54.0% | +41.7% | +36.5% | +16.8% | +46.1% | +49.5% | +46.2% | +35.3% |
| four copies of the arm (profit of one; v3 copies 492,645) | 499,456 | 504,403 | 506,142 | 513,100 | 554,821 | 547,873 | 504,403 | 505,525 |

Reading. A tighter guard is not the fix: 0.15 and 0.10 trade the loss in "mixed, two zones" for
losses where rivals do not react (fixed38, myopic, followers). The loss is not the guard binding:
in "mixed, two zones" the plan with the exact reading charges 24.7 / 27.6 / 35.8 by phase against
a zone at 28.5 / 29.7 / 35.6 (13% under, inside any guard tested); it reaches 5.0 by tick 200 and
holds 303 customers against 262, but the followers and the 10% attacker have dragged the zone
2.8 credits lower for the rest of the game (the plan alone: 28.3 / 31.9 / 39.0 against 30.4 / 32.1 /
38.4). The model treats the response as immediate and partial (measured slope); here it is lagged
and cumulative. Hedging the values (`pricing_value_weight` 0.7) removes the loss (+1.7%) and keeps
most of the gains (sum +49.5%), but it costs 2.2% against three `enhanced_v3` rivals. The plan
alone, with v3's biased fit (1 to 3 credits too dear), stays the most robust arm of the lab: no
field loses. The exact reading adds nothing in the lab on average; its gain is in the real replay
with frozen rivals (STATUS AT PAUSE, `replay`), which is the case most favourable to it.

### 4.2 Full simulator, the module alone against `enhanced_v3`

    cd spicebot; PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
    PYTHONPATH=src $PY -m arena.apex_bench --a '{"kind":"spicebot","strategy":"enhanced_v3"}' \
      --b '{"kind":"spicebot","strategy":"apex_predator","modules":["pricing"],"set":{...}}' \
      --cells <the cells below> --games 4 --workers 3 --seed pricing-dev2

Score B/A - 1 with the bench's 95% interval and the count B better / A better, per cell (4 paired
games each; the rank difference is inside its interval in every cell); "pooled" is over all games
of the run, 95% interval of the mean. Arm "plan alone": `pricing_plan` (v3's fit as the belief,
discount guard 0.2, cash guard on). Arm "plan + exact + top, value x0.7": `pricing_plan`,
`pricing_exact_reading`, `pricing_top_reading` (step 0.25), `pricing_value_weight` 0.7 (the best
arm of the lab with the exact reading). `investors19:sunday40:seq` was added after the plan-alone
run (coordinator, 05:00).

| cell | plan alone | plan + exact + top, value x0.7 |
|---|---|---|
| arena20:sunday40:seq | -3.4% ± 3.1% (1/3) | -2.8% ± 4.9% (2/2) |
| openai2:sunday40:seq | -0.9% ± 1.6% (2/2) | -1.4% ± 0.5% (0/4) |
| strong19:sunday40:seq | +0.1% ± 2.9% (2/2) | +3.0% ± 3.7% (3/1) |
| pricewar19:sunday40:seq | -0.3% ± 1.9% (2/2) | -0.5% ± 1.1% (1/3) |
| arena20:generated:seq | +2.4% ± 8.2% (2/2) | +2.3% ± 6.7% (1/3) |
| openai2:generated:seq | -0.1% ± 5.5% (2/2) | -0.9% ± 1.7% (2/2) |
| strong19:generated:seq | -1.5% ± 3.4% (1/3) | +0.2% ± 2.0% (2/2) |
| pricewar19:generated:seq | +2.4% ± 7.5% (2/2) | +3.3% ± 4.7% (3/1) |
| arena20:default:seq | +2.0% ± 2.0% (3/1) | +2.7% ± 2.9% (3/1) |
| openai2:default:seq | +2.6% ± 7.8% (2/2) | -1.0% ± 4.6% (2/2) |
| strong19:default:seq | -2.7% ± 4.6% (1/3) | +3.0% ± 2.9% (3/1) |
| pricewar19:default:seq | -5.2% ± 1.9% (0/4) | -3.6% ± 3.7% (1/3) |
| arena20:generated:par | -4.3% ± 2.5% (0/4) | -1.2% ± 5.3% (2/2) |
| real20:sunday40:seq | -0.7% ± 3.3% (3/1) | -0.3% ± 3.0% (3/1) |
| investors19:sunday40:seq |  | +1.8% ± 2.1% (3/1) |
| pooled | -0.7% ± 1.3% (n=56, 23/33) | +0.3% ± 1.0% (n=60, 31/29) |

Reading: **no effect measured** for either arm (plan alone -0.7% +/- 1.3%, 23/33; the other +0.3% +/-
1.0%, 31/29). Losses that look real at 4 games: `pricewar19:default:seq` in both arms (-5.2%, 0/4;
-3.6%, 1/3), and for the plan alone `arena20:generated:par` (-4.3%, 0/4) and `arena20:sunday40:seq`
(-3.4%, 1/3). The customers bought at the auction are identical in every pair (the module does
not touch the auction), so the differences are the shop's. The lab's +1 to +8% of a store's
profit does not survive the simulator's fields: rivals there move with the zone (the `openai_plans`
opponents follow the average by construction; the investors and leaders move on schedules) and
goods are not unlimited at a fixed cost.

**Confirm seed** (`--a enhanced_v3 --b <PXT7, modules pricing> --cells real,arena20:sunday40:seq,
openai2:sunday40:seq,pricewar19:default:seq,investors19:sunday40:seq --games 4 --workers 3 --seed
pricing-confirm2`, after the merge of 5352791: `real` is the five real-field cells, clones of the
teams of games 12, 13, 17, 7 and 20 on their own maps, whose price paths follow the real ones to
within a credit, docs/apex/realfield.md):

| cell | PXT7 against enhanced_v3, pricing-confirm2 |
|---|---|
| real20:sunday40:seq | -0.8% ± 5.3% (1/3) |
| real13:practice13:seq | -1.8% ± 2.4% (1/3) |
| real17:practice17:seq | -0.2% ± 4.7% (2/2) |
| real20b:sunday40:seq | +0.9% ± 2.7% (2/2) |
| realg20:practice20:seq | +1.9% ± 3.2% (3/1) |
| arena20:sunday40:seq | -1.5% ± 1.6% (1/3) |
| openai2:sunday40:seq | -0.1% ± 2.8% (2/2) |
| pricewar19:default:seq | -0.3% ± 4.5% (2/2) |
| investors19:sunday40:seq | -0.4% ± 1.8% (2/2) |
| pooled | -0.3% ± 1.1% (n=36, 16/20) |

**Confirmed: no effect** (-0.3% +/- 1.1%, rank -0.06 +/- 0.25). On the five real-field cells alone:
0.0% +/- 1.6% (20 games, 9/11). These clones are the most realistic rivals available, they price by
schedules like the real teams, and the gain of the frozen replays (+3.0% on game 20, more on game
13) still does not appear: so it is not only that the simulator's generic opponents answer. What
else separates a replay from a simulated game (goods not unlimited, our supply plan answering the
plan's volumes, the rivals' ratings moving with ours, and the clones' rules reading their own
rating) was not separated in this session. A probe on `real13` (`arena.apex_pricing_probe --a
enhanced_v3 --b <PXT7> --cell real13:practice13:seq --games 4 --seed pricing-confirm2`; the probe
plays the arena's 2 s auction rounds, not the cell's 10 s, so these are not the bench's games;
means of 4 games, A / B):

| ticks | price (zone) A | price (zone) B | units a tick | customers vs start | rating at end | cost per delivered unit | profit per customer-tick |
|---|---|---|---|---|---|---|---|
| 0-100 | 31.3 (30.8) | 32.0 (30.9) | 371 / 353 | 0.994 / 0.979 | 3.21 / 3.08 | 24.64 / 25.39 | 4.77 / 4.47 |
| 100-300 | 32.6 (30.8) | 31.7 (30.3) | 356 / 366 | 0.935 / 0.936 | 3.38 / 3.41 | 20.90 / 21.52 | 8.07 / 7.21 |
| 300-500 | 39.0 (35.6) | 39.5 (35.6) | 247 / 244 | 0.817 / 0.821 | 3.08 / 2.98 | 20.29 / 20.54 | 8.98 / 8.95 |

Score 2,021,432 against 1,901,688. Against the clones of game 13, which sell at about 30 in
mid-game, BOTH arms price above the zone all game (+2 to +11%) and lose share (0.82 of the start in
the last 200 ticks): the investor's path is not what the plan does here. With goods at 24.6 to 25.4 a
unit in the first 100 ticks and 21 later, the margin at the zone's price is thin, so a point of
rating is worth little to the plan; it cuts by about one credit in ticks 100-300, which buys no
rating (still 4% above the zone) and costs 11% of the profit per customer. So in real-like zones
the binding constraint is our unit cost, not the price rule: at equal unit cost our pricing was
within +2% to -8% of the winners' (STATUS AT PAUSE, `rating`), and here the price that would buy
rating is near our cost. A plan that either cuts deep enough to gain rating or not at all (no half
measures where the price term stays negative) is a candidate fix; not built.

**Where the loss comes from** (`PYTHONPATH=src $PY -m arena.apex_pricing_probe --a <v3> --b <plan
alone> --cell pricewar19:default:seq --games 4 --seed pricing-dev2`, the same games as the bench;
means over the 4 games, plan alone against `enhanced_v3`, same stores):

| ticks | price (zone) A | price (zone) B | units a tick A / B | customers vs start A / B | rating at end A / B | cost per delivered unit A / B | profit per customer-tick A / B |
|---|---|---|---|---|---|---|---|
| 0-100 | 34.9 (35.5) | 34.5 (35.1) | 167.8 / 166.9 | 1.025 / 1.017 | 3.44 / 3.41 | 25.79 / 26.87 | 6.32 / 5.21 |
| 100-300 | 36.6 (36.0) | 35.4 (35.3) | 165.4 / 173.2 | 1.037 / 1.042 | 4.04 / 4.18 | 22.10 / 22.49 | 9.95 / 9.21 |
| 300-500 | 41.5 (40.1) | 40.6 (39.4) | 132.1 / 141.2 | 0.995 / 1.028 | 4.48 / 4.66 | 20.98 / 21.33 | 11.23 / 11.23 |

Score 1,189,006 against 1,127,503 (-5.2%). The plan does what it is meant to do: a lower price
from tick 100, a higher rating (4.66 against 4.48) and 3% more customers in the last 200 ticks.
But (1) the zone follows it down (the zone average is 0.7 lower in both later phases), so the
last phase earns exactly what v3 earns, the rating gain paid for by the lower price; and (2) every
delivered unit costs more in every phase (+1.08, +0.39, +0.35): about 42,000 of the 61,500 lost,
from the supply plan that the plan's larger volumes ask for (the units sold in ticks 0-100 are the
same, so it is the contract mix, not the volume, that costs more early; the cash guard does not
catch it). The supply module of the integrated bot changes that mix (section 4.6). A marginal
unit cost in the plan would remove part of (2), not (1); it is not implemented.

### 4.3 A zone-mate that sells at its cost (priority 3)

**What the rules allow.** Let a dumper sell at `d` (its unit cost) with full shelves, our store at
`p` with unit cost `c`. Our rating holds while `p <= 1.08 A` (identity 3), and `A` is the sales-weighted
average that the dumper's volume pulls down. Two cases bracket the answer:

* *The dumper alone with us, equal volumes:* `p = 1.08 (p + d) / 2` gives a holding price of
  `1.174 d`, 24.7 for `d = 21`: a margin of about 4 where the one-tick price (41) has 20.
* *The dumper as one of four sellers (the others at 33):* `A` falls to about 30, the holding price
  is about 32 to 35 and its margin 11 to 14.

Neither "hold" nor "let go" is the answer, and a first back-of-the-envelope of mine (letting go
pays against a lone dumper) was wrong: it assumed a slow fall of the rating, but at 41 against an
average of 25 the rating falls 0.03 a tick and is at the floor within 80 ticks. The zone
laboratory gives the best path with foresight against scripted fields, and the answer is the same
in all five: **build early, harvest late**. Price low at the start (22 to 24, before the dumper's
own rating has climbed), then raise the price steadily and let the rating run down in the last
third of the game; never follow the dumper to cost, never jump to the one-tick price.
(`PYTHONPATH=src:. $PY -u experiments/apex_pricing/lab_dumper.py`; one zone of 470, 500 ticks,
goods at 20.17 for us, the dumper at 21 with full shelves; profit of our store, deterministic.)

| field | best path (foresight) | `enhanced_v3` | plan | plan + exact + top, x0.7 | let go (one-tick price) | follow to cost + 5% |
|---|---|---|---|---|---|---|
| dumper + 2 rivals at 33 | 508,626 | -16.2% | -2.4% | -3.8% | -54.3% | -59.8% |
| dumper + 2 followers | 308,932 | -11.3% | -6.3% | -6.7% | -43.5% | -60.5% |
| dumper alone with us | 422,320 | -9.6% | -1.0% | -5.1% | -18.6% | -53.5% |
| predator (cost + 3% to rating 4.7, then its one-tick price) + 2 at 33 | 608,598 | -8.2% | -5.8% | -4.3% | -61.5% | -12.3% |
| dumper in one of our two zones (the other: 3 at 33) | 1,210,471 | -17.1% | -2.8% | -5.2% | -62.4% | -27.8% |

Best paths (price per 25 ticks): next to a dumper and two at 33 `22 22 22 22 23 24 26 27 28 29 29 30
30 31 32 33 33 34 36 39`; dumper alone with us `22 22 23 23 24 24 24 24 25 25 26 26 27 27 29 29 30 31
33 36`; predator `22 22 22 22 23 29 32 33 35 36 37 39 39 39 40 39 40 39 39 40` (the predator harvests
from about tick 100 and the zone rises with it). `enhanced_v3` loses 8 to 17% of the best path in
every case: its price is a fixed share of a one-tick value that the dumper drags down, and its
rating sinks to the floor by the end (0.50 in four of five fields). The plan stays within 1 to 6%
of the best path and above `enhanced_v3` by 2.6 to 17%: **in the laboratory the plan is the
defence**. With the exact reading and the hedge (x0.7) it is a little worse here (it values a
point less).

**In the full simulator the attack costs much less and the plan's defence is not measurable**
(red team's line-ups: two dumpers or the predator take the seats of the weakest rivals of
`arena20` and buy next to the focus seat; 300 ticks as in the red team's runs; seed
`pricing-dev3`, 6 paired games a cell; A = `enhanced_v3` in the focus seat, B = the module):

| cell | plan alone | plan + exact + top, x0.7 |
|---|---|---|
| hostile_zone2_19:sunday40:seq | -0.7% ± 4.7% (2/4) | -0.8% ± 5.3% (3/3) |
| hostile_predator19:sunday40:seq | +2.2% ± 2.5% (4/2) | +0.9% ± 3.4% (4/2) |
| hostile_zone19:sunday40:seq | -1.6% ± 3.3% (2/4) | +0.4% ± 3.7% (3/3) |
| pooled | -0.0% ± 2.1% (n=18, 8/10) | +0.1% ± 2.3% (n=18, 10/8) |

Command: `PYTHONPATH=src $PY -m arena.apex_bench --a <enhanced_v3> --b <arm> --cells
hostile_zone2_19:sunday40:seq,hostile_predator19:sunday40:seq,hostile_zone19:sunday40:seq --ticks 300
--games 6 --workers 2 --seed pricing-dev3`. **No effect measured** (pooled 0.0% +/- 2.1% and +0.1% +/-
2.3%). The red team measured the attack's cost to `enhanced_v3` at -8.3% +/- 6.4% (two dumpers) and
-10.1% +/- 4.7% (predator) of the whole team's score; the store next to the attacker is one of two,
the arena's zones have more sellers than the laboratory's, and the zone price the red team saw
next to its dumpers was 35.6 to 38.1 (docs/apex/redteam.md) where the arena's zones sell at 38 to
41, against 33 falling to 25 in the laboratory (why the simulated attack moves the zone so much
less was not looked into). The laboratory's 3 to 17% of a store's profit becomes, for the team, a difference
the 18-game runs cannot resolve. No separate defence switch was built: in the laboratory the plan
is already within 1 to 6% of the best path with foresight against every attack tried, and a rule
of its own (detect the attacker, then price by a schedule) would be a second model of the same
trade with nothing measured to choose it.

### 4.4 The "rating investor" of practice game 20 against the plan's value of a point

The team's reading of game 20 (E47, `rating_investor` in `sim/opponents/observed.py`): Diana 1 and 3
and Erikobot-1 sold at 26 (0.64 of the one-tick price 41) to about tick 225 while their zones sold
at 28 to 31, gained 0.006 to 0.007 rating a tick (2.6 to 4.7 by the end), then rose in a line to
39. The raw table confirms it (Diana 3, zone of 634: 26 in ticks 100-200 against 26 to 31 around it,
units 250 to 268 a tick against 154 at tick 50).

What that price says a rating point is worth: at the best price the profit given up for one more
unit of rating change equals the value of a point (section 1.3, first-order condition),
`lambda = C m'(p) A / kappa`. With `C` = 300 customers, `p` = 26, `R` = 61.7, `c` = 20, `A` = 30:
`m'(26)` = 1.5 (1 - 2p/R + c/R) = 0.75 per customer and credit, so `lambda` = 300 x 0.75 x 30 / 0.05
= about 134,000 credits a point. What a point brings if the rivals stood still: `dC/dr` = P (S - r)/S^2
= 634 x 9 / 144 = 40 customers, at about 9 credits a customer-tick for the 400 ticks left: about
144,000. So the investor prices as if a point were worth the frozen-field co-state of section 1.3
at the start of the game: the same valuation as the plan when the rivals do not react, and twice
`enhanced_v3`'s (rating_weight 0.5 x ticks left). The plan reaches the same kind of path
(rush, then hold) wherever its measured drifts say the rivals do not keep up; where they do (the
simulator's fields, section 4.2) it does not, and it should not: a point is worth only the share
that the others do not also gain. The idea is the plan's own; the question is only the field.

### 4.5 Is the real winners' path a best response? (priority 2)

**In the zone laboratory**, the leaders' rule (a fixed low price until the rating is at the top,
then the dearest price that holds it; `Leader(27..33)`) and the game-20 investor (0.64 of the
one-tick price to 45% of the game, then a ramp to 0.96) in OUR seat, against the lab's fields;
profit of our store against `enhanced_v3` in the same seat
(`PYTHONPATH=src:. $PY experiments/apex_pricing/lab_leader.py`; deterministic):

| field | plan | leader 27 | leader 29 | leader 31 | leader 33 | investor |
|---|---|---|---|---|---|---|
| fixed33 | +7.0% | +6.2% | +4.7% | +2.0% | -4.6% | -2.4% |
| leader31 | +8.0% | +4.6% | +1.9% | -4.4% | -8.1% | -0.6% |
| followers | +2.2% | -9.1% | -4.8% | -1.0% | +1.5% | -23.6% |
| mixed | +1.6% | +1.3% | +0.8% | -0.5% | -2.0% | -9.0% |
| attack28 | +5.5% | -7.0% | -1.4% | -9.9% | -25.6% | +5.1% |
| fixed38 | +1.3% | +3.1% | +2.1% | +1.1% | -0.4% | +9.7% |
| myopic | +2.0% | +6.7% | +5.1% | +3.0% | +1.3% | +45.6% |
| three `enhanced_v3` | +2.3% | +0.8% | +2.6% | +6.3% | +6.2% | -4.7% |
| three investors | +8.2% | +3.1% | -10.0% | -17.0% | -32.0% | +8.6% |
| real zone 10 (E43, rivals as recorded) | +0.1% | -0.1% | -0.3% | -2.2% | -4.3% | -13.3% |
| real zones 3 and 7 | +1.3% | -0.8% | -0.2% | -1.1% | -4.7% | -15.4% |
| followers, two zones | +2.2% | -9.1% | -4.8% | -1.0% | +1.5% | -23.6% |
| mixed, two zones | +1.1% | -0.4% | -0.5% | -1.1% | -2.8% | -8.2% |
| mean | +3.3% | -0.1% | -0.4% | -2.0% | -5.7% | -2.4% |
| worst | +0.1% | -9.1% | -10.0% | -17.0% | -32.0% | -23.6% |

Reading. The winners' paths are best responses to fields that do not answer: the investor makes
+45.6% against rivals that keep their one-tick price and +9.7% against a field fixed at 38, the
low leaders +3 to +7% against fixed fields. Against rivals that answer (followers, attackers, a
zone of investors for the leaders' rule) the same schedules lose 9 to 32%. The plan, which reads
the drift and the response, is never below `enhanced_v3` in the lab (worst +0.1%) and its mean
(+3.3%) is the highest. So copying the winners' schedule is a bet on the field; the plan takes the
same path where the field allows it.

**When rivals react.** The frozen replay of our two game-13 seats gave the plan with the exact
reading +14.9% / +7.4% over what we earned and `enhanced_v3` +2.8% / +1.9% (STATUS AT PAUSE, `replay`):
a lead of 5.5 to 12 points over v3 with nobody answering. In the simulator, where every rival
answers through its own rules, the same arm is at -0.3% +/- 3.0% against v3 on the clones of the
game-12 field (`real20`) and +1.8% +/- 2.1% on `investors19` (section 4.2): the lead is gone. The
replay's gain is what a non-reacting field leaves on the table; the simulator says that rivals
built like ours take it back. Which of the two the real field is: see the next paragraph (the
real leaders do not follow their zones); note that the clones of `real20` are fitted to game 12
only (median clone/real score 0.96, docs/apex/realfield.md), so `real20` is not the real field.

**Do the real rivals answer?** (`PYTHONPATH=src $PY -m arena.apex_pricing_real following` on games
7, 12, 13, 17 and 20, ticks 60 on.) Per team with two stores: the slope of the difference between
its two shelf prices on the difference between what their zone-mates charged the tick before
(1 = each store follows its own zone, 0 = it does not look; the team's rule, cash and clock are
common to both stores, so only the zones differ). The winners do not follow their zones: Nutmeg
House 0.01 (share of variance explained 0.00), Clove House 0.01, Diana 2 (game 12) -0.03, Andrei 70%
0.00, Diana 1 (game 13) 0.12 (0.01), Andrei (game 13) 0.02, Diana 2 (game 17) -0.10, αZ (game 20)
0.01, Diana 1 (game 20) 0.16 (0.03); Diana 3 (game 20) 0.45 (0.13) and Stefan 1 (game 20) 0.42
(0.21) a little. Our own bots follow: `Byte M3 Pro` 0.79 (0.30) in game 7, 0.33 (0.24) in game 12,
0.75 (0.64) in game 13. So the leaders of the real field are schedules in this sense (the test
cannot see a rule that follows the market as a whole, which moves both stores alike), the
frozen-field branch of the model fits them better than it fits the simulator's opponents (the
`openai_plans` rule follows the zone average by construction), and the replay's gain is the more
relevant number for them. The simulator cannot confirm it: its fields answer.

**Game 20, the investors' own seats, rivals frozen** (`PYTHONPATH=src $PY -m arena.apex_pricing_real
replay <game 20> --team "Diana 3" --team "Erikobot-1" --team "αZ" --arm plan=... --arm pxt7=...`;
every other store charges and holds what it did, ratings by the rules, goods without limit at the
seat's list cost from tick 1; "as played" is not comparable (the real teams started cash-poor and
sold 47 to 113 units a tick in ticks 0-50), so the arms are compared with `enhanced_v3`):

| seat (store) | `enhanced_v3` | plan | plan + exact + top, x0.7 |
|---|---|---|---|
| Diana 3 (298, one zone) | 697,870 | +3.0% | +6.4% |
| Diana 3 (307, two zones) | 1,405,116 | +1.8% | +0.9% |
| Erikobot-1 (303, one zone) | 584,666 | +6.2% | +4.6% |
| Erikobot-1 (311, two zones) | 1,434,378 | +0.7% | +1.5% |
| αZ (289, two zones) | 1,277,408 | +3.6% | +4.9% |
| αZ (290, one zone) | 520,640 | +3.4% | +1.6% |
| six stores | 5,920,078 | +2.6% | +3.0% |

Against a real field that does not answer, the plan gains 0.7 to 6.2% of a store's profit over
`enhanced_v3`, as in the laboratory; its last-phase profit is close to what the investors earned
at their high ratings (store 311: 630k against 659k as played and 558k for v3). The exact reading
is the most accurate belief here (mean error -0.1 to +0.04 credit, absolute 0.10 to 0.19, against
+0.2 to +0.6 and 0.5 to 0.9 for v3's fit). No decision error in 3,000 decisions; decision time of
the whole agent 8.5 to 9.5 ms mean, p99 17 to 22 ms (two stores; v3 6.4 to 7.0 and 14 to 16).

### 4.6 Inside the integrated bot, and the `enhanced_v4` arm

**The module inside the integrated bot** (A = `{"kind":"spicebot","strategy":"apex_predator"}`, the
integrated defaults: supply on, auction `playing_teams`, parallel plan, pricing off; B = the same
with PXT7 set; 8 cells, 4 games, seed `pricing-dev2`, so the games are those of the module-alone
runs except that both arms now play the integrated bot):

| cell | module alone (PXT7 vs v3), pricing-dev2 | inside the integrated bot (defaults + PXT7 vs defaults) |
|---|---|---|
| arena20:sunday40:seq | -2.8% ± 4.9% (2/2) | -1.7% ± 3.6% (1/3) |
| openai2:sunday40:seq | -1.4% ± 0.5% (0/4) | -1.9% ± 3.8% (2/2) |
| pricewar19:sunday40:seq | -0.5% ± 1.1% (1/3) | +0.1% ± 4.9% (3/1) |
| strong19:generated:seq | +0.2% ± 2.0% (2/2) | +0.8% ± 0.8% (3/1) |
| pricewar19:default:seq | -3.6% ± 3.7% (1/3) | +0.1% ± 0.8% (2/2) |
| arena20:generated:par | -1.2% ± 5.3% (2/2) | -0.1% ± 1.2% (2/2) |
| real20:sunday40:seq | -0.3% ± 3.0% (3/1) | +2.3% ± 4.0% (3/1) |
| investors19:sunday40:seq | +1.8% ± 2.1% (3/1) | -0.4% ± 0.5% (1/3) |
| pooled | +0.3% +/- 1.0% (60 games, 15 cells) | -0.1% +/- 1.0% (32 games, 17/15) |

**No effect measured inside the integrated bot either.** One thing the supply module does change:
the loss of the module alone on `pricewar19:default` (-3.6%, and -5.2% for the plan alone, two
thirds of it dearer units) is gone (+0.1% +/- 0.8%), which fits the probe's reading that the loss
there was the supply plan's, not the price's. The integration decision this asks for: leave
pricing off in the defaults; switching PXT7 on inside the integrated bot costs nothing measurable
in the simulator.


**`enhanced_v4` as an arm** (coordinator, 05:00; `--a enhanced_v3 --b '{"kind":"spicebot","strategy":
"enhanced_v4"}'`, 8 cells, 4 games, seed `pricing-dev2`, the same games as the module's runs):

| cell | enhanced_v4 against enhanced_v3 |
|---|---|
| arena20:sunday40:seq | -31.6% ± 24.3% (0/4) |
| openai2:sunday40:seq | +36.0% ± 13.7% (4/0) |
| pricewar19:sunday40:seq | +16.5% ± 20.3% (3/1) |
| investors19:sunday40:seq | +13.3% ± 2.0% (4/0) |
| strong19:generated:seq | +3.0% ± 10.1% (3/1) |
| pricewar19:default:seq | -10.0% ± 18.6% (2/2) |
| arena20:generated:par | +17.1% ± 56.1% (2/2) |
| real20:sunday40:seq | +21.8% ± 11.6% (4/0) |
| pooled | +8.3% ± 10.4% (n=32, 22/10) |

Customers bought at the auction, v3 / v4: 361 / 277, 411 / 585, 572 / 688, 670 / 670, 524 / 499,
241 / 227, 282 / 306, 410 / 499 (in the order of the table); share of the budget paid 78 / 60, 80 / 82,
82 / 79, 75 / 58, 78 / 63, 83 / 77, 82 / 84, 65 / 68 (%). `enhanced_v4` is a different whole strategy
(gemini-carbon on `enhanced_v2`, with its own auction and start-up), so these numbers are mostly
its auction: the stores differ in seven of eight cells. Its shelf price is `AdaptiveAgent`'s (the
same search as v3's) with gemini-carbon's rival reading and an end-of-game sell-off; it has no
plan. The one cell where the stores are the same, `investors19`, gives v4 +13.3% +/- 2.0% (4/0)
while paying 17% less of the budget (about 17,000 credits, 1.5% of the score): about 12% of score
comes from its shop there (price and supply together; not separated here). That is the largest
shop effect measured in this session, and it is not pricing of the kind this module does: worth a
probe (`arena.apex_pricing_probe --a enhanced_v3 --b enhanced_v4 --cell investors19:sunday40:seq`).


### 4.7 Validation of the switches on (PXT7)

* **Decision time** (`PYTHONPATH=src $PY -m arena.apex_timing --spec <spec> --games 2 --seed
  pricing-timing`, cells `arena20:sunday40:seq` and `arena20:generated:par`, ms per tick decision of
  the whole agent; v3 / PXT7): Sunday40 mean 6.15 / 8.18, p95 8.43 / 11.39, p99 9.50 / 12.35, max
  16.7 / 21.7; generated map with ZONE_PARALLEL mean 6.96 / 8.65, p99 20.7 / 17.9, max 44.0 / 30.0. The
  module's share: about 2 ms on average and 3 ms at p99. Auction decisions unchanged.
* **Unit suite** (`PYTHONPATH=src $PY -m pytest tests/unit -q`): all pass except three that are not
  this module's: `test_apex_parallel.py::test_a_new_first_lot_is_a_new_auction_even_if_nothing_closed_before`,
  `test_apex_parallel.py::test_it_bids_once_per_lot_at_the_final_call_and_within_its_means` (module
  `parallel`, failing on the integrated branch as merged), and the known
  `test_opponents_opus.py::...[11-blind-parallel]`. `ruff check src arena`: the six findings of the
  team's merge (`arena/campaign.py`, `live.py`, `server.py`, `sim/opponents/challengers.py`), none in
  this module's files.

* **The same agent object over a series** (`PYTHONPATH=src $PY -m arena.apex_series --a <PXT7> --b <PXT7>
  --keep b --series 2 --rounds 3 --workers 3 --seed pricing-series`, `arena20:sunday40:seq`): a kept
  object against fresh ones, every one of the 6 games identical between the arms. Unit test with
  every switch on (`test_a_second_game_with_the_same_agent_is_played_like_the_first[everything]`).

* **Hidden settings and game length, switches on** (`--a enhanced_v3 --b <PXT7> --cells
  arena20:sunday40:seq@k2,...@long --games 2 --seed pricing-confirm1`; and `--ticks 800`): no error,
  no rejected action, no DNQ in any game; score B/A - 1 (2 paired games each, B better / A better):

  | scenario | score |
  |---|---|
  | `@k2` (demand elasticity 2) | +1.1% +/- 5.4% (1/1) |
  | `@k45` | -1.4% +/- 1.2% (0/2) |
  | `@ratefast` (rating scales doubled) | -4.6% +/- 7.1% (0/2) |
  | `@rateslow` (halved) | +3.5% +/- 9.9% (1/1) |
  | `@dpc1` (1 unit a customer) | -8.6% +/- 12.8% (0/2) |
  | `@dpc25` | +4.0% +/- 2.9% (2/0) |
  | `@short` (150 ticks) | +1.7% +/- 0.3% (2/0) |
  | `@long` (1000 ticks) | -1.4% +/- 3.5% (1/1) |
  | 800 ticks | -2.1% +/- 2.4% (0/2) |
  | all 16 scenario games | -0.7% +/- 2.7% |

  Two games a cell cannot show a misfire of a few percent; `@ratefast` and `@dpc1` (0/2 each) are
  the ones to repeat before any default goes on. The module reads every rule constant from
  `obs.params`; under a hidden rating scale the exact reading solves the wrong equation, and there is
  no check that the readings fit (sec. 6).

* **The shipped defaults (`pricing_defend` on)**: decision time of the module (`apex_timing --spec
  '{"kind":"spicebot","strategy":"apex_predator","modules":["pricing"]}' --games 2 --seed pricing-timing`):
  mean 6.39 / 6.57 ms against v3's 6.15 / 6.96 on the same games (the defence is a dictionary lookup
  and a product; p99 16.0 / 13.2 against 9.5 / 20.7, measured while the unit suite ran beside it, so the
  tails are the machine's). Series next to two dumpers (`apex_series --a <defaults> --b <defaults>
  --keep b --series 1 --rounds 3 --cells hostile_zone2_real20:sunday40:seq`): all games identical
  between the kept and the fresh object.
* **Switches off = `enhanced_v3`** (`--a enhanced_v3 --b '{"kind":"spicebot","strategy":"apex_predator",
  "modules":["pricing"]}' --cells arena20:sunday40:seq,pricewar19:default:seq --games 2 --seed
  pricing-off`, the shipped defaults): +0.00 in every game, rank and score.


### 4.8 The zone attack in the simulator at 500 ticks (coordinator, 06:25: top priority)

The red team's confirmed finding (docs/apex/redteam.md C1): two dumpers next to us cost `enhanced_v3`
-31.5% +/- 12.7% in `real20`, -15.7% +/- 6.7% in `arena20` at 500 ticks, -24.8% in `investors19`. Their
mechanism: our price stays at 35 to 38 while the zone's falls to 33 to 35, and our rating bleeds
(4.4 to 2.9 between ticks 300 and 500 in `arena20`). Every arm below is A = `enhanced_v3`, B = the arm,
in the same attacked games (line-ups `hostile_zone2_real20`, `hostile_zone2_19`,
`hostile_zone2_investors`, Sunday40, sequential, 500 ticks, 6 paired games a cell, seed
`pricing-def1`); per-game ratios in the JSON files.

| arm B | real20 + 2 dumpers | arena20 + 2 dumpers | investors19 + 2 dumpers | pooled (18 games) |
|---|---|---|---|---|
| PXT7 (the plan, exact and top readings, x0.7) | -0.3% +/- 3.9% (2/4) | -7.0% +/- 6.1% (1/5) | -4.4% +/- 4.7% (1/5) | -3.9% +/- 3.0% (3/15) |
| `pricing_defend`, weight 0 (let a bleeding rating go) | -34.0% +/- 3.2% (0/6) | -9.8% +/- 11.1% (2/4) | -34.4% +/- 3.9% (0/6) | -26.1% +/- 6.7% |
| `pricing_defend`, weight 1.0, first version (also on the supply plan) | -4.8% +/- 15.4% (5/1) | -2.8% +/- 2.9% (1/5) | -0.7% +/- 2.6% (2/4) | -2.7% +/- 5.0% |
| `pricing_defend`, weight 2.0, first version | -8.9% +/- 13.1% (2/4) | -2.0% +/- 6.4% (1/5) | -11.8% +/- 8.6% (0/6) | -7.6% +/- 5.6% |

What this says:
* **Letting the rating go is a catastrophe** (-34% in the two low-priced fields): the rating IS
  what the attack takes, and `enhanced_v3`'s weight 0.5 is already defending it.
* **Defending it harder does not pay in the simulator either**, because the zone follows us down.
  Probe of `hostile_zone2_19` (`arena.apex_pricing_probe --a enhanced_v3 --b <defend 1.0> --cell
  hostile_zone2_19:sunday40:seq --ticks 500 --games 3 --seed pricing-def1`): the defended store
  charges 1.3 to 1.4 less in every phase (32.9 / 33.4 / 37.0 against 33.6 / 34.7 / 38.4), and the
  zone's average falls by as much (33.8 / 32.2 / 34.1 against 34.9 / 33.4 / 35.6): the same +3.8% and
  +8.4% above the zone, the same rating path (3.59 and 2.89 against 3.55 and 2.78 at ticks 300 and
  500), 2 to 8% more units at a lower margin; score -3.0%. Our own volume is a large part of the
  zone's average, and the arena's rivals price off the zone.
* **The one large loss of the first defence was supply, not price.** Game 0 of `real20` (-43.6%;
  the other five +0.4 to +7.7%): the auction left 6,000 credits; the defended valuation also
  enlarged the free plan that sizes supply, and the store sold 125 units a tick at 31.85 a unit in
  ticks 0-100 against 251 at 27.20 for v3 (probe `--first 0 --games 2`). The defence now acts on
  the shelf price only (commit ca01302); its measurement follows.
* In the laboratory the same attack is answered by the plan (sec. 4.3: +2.6 to +17% over v3). The
  difference is the field: the laboratory's rivals at 33 do not follow, the simulator's do.

**The defence on the shelf price only** (`"set":{"pricing_defend":true}`, weight 1.0, the same seed
and games; no-attack controls at 500 ticks added):

| cell (500 ticks) | score B/A - 1 | B better / A better | per game |
|---|---|---|---|
| real20 + 2 dumpers | +1.9% +/- 3.9% | 4/2 | -6.1, 0.0, +0.9, +3.5, +8.6, +4.2 |
| arena20 + 2 dumpers | +1.3% +/- 3.5% | 4/2 | +0.1, +6.3, +4.3, +4.3, -4.5, -2.6 |
| investors19 + 2 dumpers | +4.2% +/- 2.2% | 6/0 | +4.2, +9.2, +5.0, +1.6, +3.0, +2.4 |
| real20, no attacker | -0.9% +/- 1.4% | 2/4 | |
| arena20, no attacker | -0.4% +/- 1.2% | 2/3 | |

With the supply plan left to `enhanced_v3`, the supply death of game 0 is gone (-43.6% -> -6.1%) and
the defence is positive in every attacked field (+2.5% +/- 1.9% over the 18 attacked games, 14/4), at no
measured cost without an attacker. It recovers a small part of what the attack takes (15 to 31%):
the rest is the zone's lower price level, which no price of ours can undo. Confirm seed below.

**Confirm seed** (`--a enhanced_v3 --b '{"kind":"spicebot","strategy":"apex_predator","modules":["pricing"],
"set":{"pricing_defend":true}}' --cells hostile_zone2_real20,hostile_zone2_19,hostile_zone2_investors,
hostile_predator_real20,real20,arena20,investors19,pricewar19 (all :sunday40:seq) --ticks 500 --games 6
--seed pricing-confirm3`):

| cell (500 ticks) | score B/A - 1 | B better / A better | per game |
|---|---|---|---|
| real20 + 2 dumpers | **+3.7% +/- 1.5%** | 6/0 | +2.0, +4.7, +1.1, +4.1, +4.2, +6.2 |
| arena20 + 2 dumpers | -3.7% +/- 8.4% | 2/4 | +0.5, -10.8, -1.8, +14.5, -13.0, -11.4 |
| investors19 + 2 dumpers | +5.0% +/- 5.3% | 5/1 | +4.4, +3.4, +6.2, +16.1, -4.2, +3.7 |
| real20 + predator | +0.3% +/- 1.8% | 4/2 | |
| real20, no attacker | +1.3% +/- 2.3% | 5/1 | |
| arena20, no attacker | +0.7% +/- 2.6% | 3/3 | |
| investors19, no attacker | +0.3% +/- 2.3% | 4/2 | |
| pricewar19, no attacker | -1.0% +/- 1.8% | 2/4 | |
| two dumpers, 18 games | +1.7% +/- 3.6% | 13/5 | |
| no attacker, 24 games | +0.3% +/- 1.1% | 14/10 | |

Dev and confirm together: next to two dumpers in `real20` +1.9% and +3.7% (10/2 games), in
`investors19` +4.2% and +5.0% (11/1), in `arena20` +1.3% and -3.7% (6/6; that cell swings by +/-14%
a game on both seeds: no effect measured there); without an attacker -0.65% +/- 0.9% (dev, 12 games)
and +0.3% +/- 1.1% (confirm, 24 games). Hidden settings (`--games 4 --seed pricing-confirm3`):
`@ratefast` +1.0% +/- 1.3% (2/1), `@dpc1` -2.2% +/- 3.5% (1/2) (the PXT7 arm had -4.6% and -8.6% there).

**Inside the integrated bot** (A = `{"kind":"spicebot","strategy":"apex_predator"}` with the defaults
before this change, B = the same with `pricing_defend` on; 500 ticks, 6 games, seed `pricing-confirm3`):

| cell (500 ticks) | score B/A - 1 | rank B - A | B better / A better |
|---|---|---|---|
| real20 + 2 dumpers | **+4.6% +/- 0.6%** | -1.00 +/- 0.72 | 6/0 |
| arena20 + 2 dumpers | +3.8% +/- 5.6% | -0.67 +/- 1.09 | 3/3 |
| real20, no attacker | +0.1% +/- 0.5% | 0.00 | 2/3 |
| arena20, no attacker | +0.1% +/- 0.1% | -0.17 +/- 0.33 | 1/0 (5 games identical: no rating fell) |
| all 24 games | +2.1% +/- 1.6% | -0.46 +/- 0.35 | |

**Decision: `pricing_defend` is ON by default** (commit after 8dc19c3). It is the only behaviour of this
module that wins on the dev seed and holds on the confirm seed where it is meant to act (next to
dumpers in the real-like and low-priced fields: +3.7% and +5.0% alone, +4.6% inside the integrated
bot), and costs nothing measurable where it is not (+0.3% +/- 1.1% over 24 games with no attacker
alone, +0.1% inside the bot; it changes no decision while no rating falls). It recovers a fifth to a
seventh of the attack's damage (-21.8% to -31.5% in `real20`), not more: the rest is the zone's lower
price level. The plan and the readings stay off.




### 4.9 Where `enhanced_v4`'s +13% in `investors19` comes from (coordinator, 06:50)

`PYTHONPATH=src $PY -m arena.apex_pricing_probe --a <A> --b <B> --cell investors19:sunday40:seq --games 4
--seed pricing-dev2 --workers 3` (the games of the bench run of sec. 4.6). The stores are the same in
every pair (customers 596, 641, 700, 744 in games 0-3 for every arm); only the cash paid at the auction
differs where noted. Means of 4 games; phases 0-100 / 100-300 / 300-500:

| arm A -> arm B | score A -> B | B/A | price A (zone) | price B (zone) | cost per delivered unit A | B | units a tick A | B | rating at end A | B | auction paid (mean) A / B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v3 -> gemini-carbon | 2,633,242 -> 2,794,050 | +6.1% (4/0) | 32.8 (32.1) / 34.2 (32.2) / 38.8 (35.8) | 32.5 (32.1) / 33.9 (32.0) / 38.4 (35.6) | 23.80 / 21.41 / 20.65 | 23.19 / 20.62 / 20.08 | 446 / 421 / 312 | 453 / 433 / 325 | 3.22 / 3.33 / 3.23 | 3.23 / 3.38 / 3.36 | 74,780 / 65,999 |
| v4 without `growth_start` -> v4 | 2,831,966 -> 2,985,261 | +5.4% (4/0) | 32.3 (31.9) / 34.0 (32.0) / 38.5 (35.7) | 32.2 (31.8) / 33.9 (32.0) / 38.1 (35.7) | 22.94 / 20.60 / 20.17 | 21.89 / 20.24 / 19.26 | 466 / 434 / 325 | 463 / 437 / 340 | 3.28 / 3.42 / 3.40 | 3.29 / 3.47 / 3.54 | 58,170 / 58,170 |
| gemini-carbon -> v4 | 2,794,050 -> 2,985,261 | +6.8% (4/0) | (as above) | (as above) | 23.19 / 20.62 / 20.08 | 21.89 / 20.24 / 19.26 | 453 / 433 / 325 | 463 / 437 / 340 | 3.23 / 3.38 / 3.36 | 3.29 / 3.47 / 3.54 | 65,999 / 58,170 |

v4 against v3 here: 2,985,261 against 2,633,242, +13.4% (the bench said +13.3% +/- 2.0%).

**It is supply, not price.** Between any two arms the mean price differs by 0.4 credit at most and
stands at the same distance above the zone (+1 to +8%); units sold differ by 0 to 4% (the same stores,
so units per customer differ by as much). What moves is the cost of a delivered unit:
* gemini-carbon's shop against v3: 0.6 to 0.8 less a unit in every phase, about 133,000 of its
  160,000 gain (455 x 0.61 x 100 + 434 x 0.79 x 200 + 325 x 0.57 x 200); about 9,000 is cash kept
  at the auction (two games of four paid 17,000 to 19,000 less for the same stores); the rest,
  about 20,000, is price and rating together.
* `growth_start` on top: 1.05 a unit less in ticks 0-100, 0.36 in 100-300 and **0.91 in 300-500**,
  about 142,000 of its 153,000 gain. The late saving says it is not only the start: the
  contracts it signs early change what the shop holds for the rest of the game.
* Rating ends 0.1 to 0.3 higher for the cheaper arms, a consequence (a lower cost moves the best
  price down a little), not a cause.

So the lead belongs to the supply agent (`growth_start` and gemini-carbon's ordering), not to this
module: at equal unit cost the price rules of v3, gemini-carbon and v4 are within 0.4 credit of each
other. It agrees with the `real13` probe (sec. 4.2): our goods cost 21 to 25 a unit, and that, not
the price rule, is what keeps us above the zone.

## 5. What did not work

* **A tighter discount guard** under the exact reading (0.15, 0.10): trades the -4.8% of "mixed,
  two zones" for losses of 1 to 4% against rivals that do not react (sec. 4.1).
* **A response prior** (`pricing_field_response` 0.3): -3.6% in "mixed, two zones" and -0.6% against
  three v3 rivals; it shrinks every cut alike instead of the ones that start a slide.
* **The top reading as first written** (a lower bound only): inert by construction (STATUS).
* **The plan in the simulator**: no effect in 15 cells for either arm, and a loss on
  `pricewar19:default` in both (-5.2% 0/4, -3.6% 1/3 at 4 games), whose mechanism is the zone
  following us down and dearer units (sec. 4.2).
* **The winners' schedules in our seat** (low until the top, then hold; the game-20 investor): best
  against fields that keep their prices (+3 to +46%), 9 to 32% worse than v3 against fields that
  answer (sec. 4.5). Not built into the bot.
* **A back-of-the-envelope answer to the dumper** ("let go of the zone pays") was wrong; the best
  path is "build early, harvest late" (sec. 4.3).

* **Next to dumpers, the plan** (PXT7): -3.9% +/- 3.0% at 500 ticks (3/15 games better); in the
  laboratory it was the defence, in the arena the zone follows it down.
* **Letting a bleeding rating go** (`pricing_defend_weight` 0): -34% in `real20` and `investors19`.
* **Holding it at twice the product** (weight 2.0): -7.6% +/- 5.6%.
* **The first defence, which also enlarged the supply plan**: one cash-poor game lost 44%.

## 6. Risks, and when to keep the module off

* The plan's model assumes the drift each rival shows continues and that rivals follow our price
  only as far as the measured slope says. Fields that follow with a lag (the simulator's
  `openai_plans` rule; any bot that prices off the zone average) make its cuts drag the zone down:
  keep it off against such a field (the response estimate catches only fast, strong following,
  `pricing_follow_limit` 0.8).
* The plan sizes supply from its own free plan; larger volumes cost more per unit when the cheap
  suppliers are full (+0.35 to +1.08 a unit in the probe). With the supply module on, check the
  integrated number (sec. 4.6) before switching it on.
* The exact reading assumes the announced rule constants: a hidden rating scale or fulfilment target
  makes it solve the wrong equation. There is no check that the readings fit; the scenarios
  `@ratefast` and `@rateslow` (sec. 4.7) are the test, with two games each.
* A rival short of stock reads dearer than it is (+4 credits in the unit-test world): the belief is
  biased up where rivals run out, which makes the plan cut less, not more.
* Decision time: the module adds about 2 to 4 ms a tick on average (sec. 4.7); the worst tick is the
  first one of a store with no plan yet (a full set of sweeps).

* `pricing_defend` raises the value of a point only while the store's own rating falls; it then
  lowers the shelf price. Where the zone follows (the arena) that buys little; with the supply plan
  left out it has cost nothing measurable without an attacker (sec. 4.8). Its first version, which
  also enlarged the supply plan, lost 44% in one cash-poor game: never let it touch supply sizing.

## 7. Open questions

* Whether the competition's field answers a price cut. The exports say the leaders do not follow
  their zones; the simulator's fields do. A live match with the plan on would settle it for the
  real field (measure the slope of the zone on our price, `_pricing_response`, in the journal).
* A marginal unit cost in the plan (the price of the next supplier with room, times the overhead)
  instead of the average of current contracts.
* Carrying `PricingKnowledge` (rivals' drift, measured response, last plan, game length) to the next
  round on the same map: kept apart, not carried.
