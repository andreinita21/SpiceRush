# apex_predator, module `supply`

## STATUS (6 December 2026, 06:30, second round; updated at every commit)

### Cash after the auction: what a credit is worth to the shop (priority 1)

Same stores (the auction is played normally, then the focus team's cash is set to the level),
500 ticks, **confirm seed `supply-confirm-cash1`**, games 0-3 of each of `arena20:sunday40:seq`,
`strong19:generated:seq`, `openai2:sunday40:seq` (12 paired games per arm, pooled over the three
cells; per-cell tables in part P). "natural" = the cash the auction left (6,000 to 40,190, mean
22,542). **module** = `{"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}` with
this round's defaults (commit `532526b`); "module at the pause" = the same spec at `09de4e5`,
before the redesign switches existed. Intervals are 95%.

**Final score against the natural cash** (paired, same game, same stores):

| cash after the auction | 5,000 | 8,000 | 15,000 | 25,000 | 40,000 | 60,000 |
|---|---|---|---|---|---|---|
| **module** | **-1.9% ± 1.6** | **-0.6% ± 2.3** | +0.6% ± 2.4 | +1.7% ± 2.6 | +1.2% ± 1.6 | +1.6% ± 2.6 |
| module at the pause | -2.4% ± 1.9 | -0.7% ± 2.6 | -0.7% ± 2.4 | +2.6% ± 2.8 | +0.9% ± 2.0 | +2.1% ± 2.0 |
| `enhanced_v3` | -6.3% ± 2.5 | -6.4% ± 1.9 | -2.4% ± 1.9 | +1.0% ± 2.3 | +1.8% ± 1.8 | +3.1% ± 1.7 |
| module against `enhanced_v3`, same cash | +13.0% ± 3.2 | +14.5% ± 1.9 | +11.2% ± 2.0 | +8.6% ± 1.5 | +7.2% ± 2.2 | +6.2% ± 2.3 |

At the natural cash the module is +7.9% ± 2.6 over `enhanced_v3` (the module at the pause +4.8% ± 1.9;
the new defaults over the old +2.0% to +4.4% at every level). The module at 5,000 scores more than
`enhanced_v3` at its natural cash in all three cells.

**Worth of one credit of cash after the auction** (score per credit; 1.00 = face value only).
The final score of one game moves by a few percent whenever anything changes, so segment slopes
at the end are wide; the score at tick 200 carries the same start-up effect with less noise.
Wide segments are the most precise.

| segment | 5k-8k | 8k-15k | 15k-25k | 25k-40k | 40k-60k | 5-15k | 15-40k | 25-60k |
|---|---|---|---|---|---|---|---|---|
| **module, final score** | 8.8 ± 10.6 | 4.4 ± 4.8 | 2.4 ± 4.6 | -0.4 ± 3.7 | -0.3 ± 2.2 | **5.7 ± 3.2** | **0.7 ± 1.5** | **-0.3 ± 1.6** |
| module, score at tick 200 | 6.6 ± 6.9 | 3.5 ± 2.7 | 2.0 ± 1.6 | 0.6 ± 1.2 | 0.2 ± 1.0 | 4.4 ± 1.6 | 1.1 ± 0.7 | 0.4 ± 0.6 |
| `enhanced_v3`, final score | 0.2 ± 14.4 | 11.6 ± 3.1 | 7.3 ± 5.1 | 1.2 ± 3.3 | 1.3 ± 2.5 | 8.2 ± 4.7 | 3.6 ± 2.0 | 1.2 ± 1.3 |
| `enhanced_v3`, score at tick 200 | 5.3 ± 6.0 | 9.0 ± 1.8 | 3.7 ± 1.7 | 1.7 ± 1.4 | 1.0 ± 0.8 | 7.9 ± 2.3 | 2.5 ± 0.4 | 1.3 ± 0.5 |

**For the auction agents** (marginal worth of a credit kept, module defaults): at 5,000 about 6-9,
at 8,000 about 4, at 15,000 about 2, at 25,000 and at 40,000 about 1 (face value; the measured
slopes there are 0.6 ± 1.2 and 0.2 ± 1.0 at tick 200). Above about 15,000 a credit kept is worth
no more than itself; between 5,000 and 15,000 about 4-6. Going from the natural cash (about 22,500)
down to 5,000 costs the module 1.9% of score (about 45,000 credits in these cells, of which
17,500 is the cash itself), `enhanced_v3` 6.3%. Lower than 5,000 was not measured.

**Start-up speed** (score gained per tick; the real leaders made 1,350-2,040 in ticks 1-30 and
2,500-3,000 in ticks 31-60 from 5,000-11,000 with 430-520 customers): module 2,644 / 3,388 at
5,000, 2,876 / 3,380 at 8,000, 3,048 / 3,494 at 15,000 (407 customers); module at the pause
1,881 / 3,062 at 5,000; `enhanced_v3` 1,358 / 2,740, 1,519 / 2,701, 1,919 / 3,104. No tick ended
with under 500 in cash in any of the 84 module games. In an ideal one-store model
(`experiments/apex_supply/startup.py`: no rivals, no queues, 420 customers) the best policy loses
about 1.5% of a 2M score going from 60,000 to 5,000: the module's 1.9% from about 22,500 is near
what the rules allow.

`enhanced_v4` (coordinator's request; same seed, games and levels, `{"kind":"spicebot","strategy":"enhanced_v4"}`).
Its auction differs, so its stores are not ours: 439 customers and a natural cash of 32,436 on
average, against 407 and 22,542 for `enhanced_v3` and the module. Its curve against its own
natural cash: 5,000 **-8.0% ± 2.0**, 8,000 -9.1% ± 3.2, 15,000 -4.6% ± 2.4, 25,000 -2.1% ± 2.0,
40,000 -0.6% ± 2.6, 60,000 +3.2% ± 1.6. Worth of a credit (wide segments, final / tick 200):
5-15k 8.2 ± 4.2 / 6.4 ± 1.9, 15-40k 3.4 ± 2.2 / 3.0 ± 1.2, 25-60k 3.5 ± 1.2 / 2.4 ± 0.8.
Start-up at 5,000, score gained per tick in ticks 1-30 / 31-60: `enhanced_v4` 1,708 / 2,849
(3.9 per customer in ticks 1-30), the module 2,644 / 3,388 (6.5; at the pause 1,881 / 3,062, 4.6),
`enhanced_v3` 1,358 / 2,740 (3.3); at 8,000: `enhanced_v4` 1,738 / 2,648, the module 2,876 / 3,380,
`enhanced_v3` 1,519 / 2,701. So in the simulator the module's start-up from little cash is faster
than `growth_start`'s, and cash beyond 25,000 is worth its face value to the module but still 2-3.5
a credit to `enhanced_v4`. (Scores of different arms at the same cash are not compared: different
stores.)

How to reproduce:
`cd spicebot; PYTHONPATH=src python experiments/apex_supply/cashcurve.py --arm v3='{"kind":"spicebot","strategy":"enhanced_v3"}' --arm supply='{"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}' --cells arena20:sunday40:seq,strong19:generated:seq,openai2:sunday40:seq --levels natural,5000,8000,15000,25000,40000,60000 --games 4 --seed supply-confirm-cash1 --workers 3 --cache DIR`
(the new defaults with `CASH_TAG=n2` in the environment so that their cache entries differ from the
module at the pause; `--arm v4='{"kind":"spicebot","strategy":"enhanced_v4"}'` for `enhanced_v4`),
then `experiments/apex_supply/cashpool.py cache=DIR arms=...` for the pooled lines. The fixture is
`--cash-after X` of `arena/supply_probe.py` (also usable alone: `python -m arena.supply_probe --spec ... --cash-after 5000`).

### Defaults chosen (all in `[strategy.apex_predator]`)

All behaviour switches on: `supply_learned_premium`, `supply_saving_offer`, `supply_hazard_wait`,
`supply_tier_prior`, `supply_split_orders`, `supply_fair_split`, `supply_swap_roll`,
`supply_queue_wait`, `supply_growth_duration`, `supply_standing_orders`. Variant off:
`supply_growth_irr` (the port of `enhanced_v4`'s length rule, not played). Numbers unchanged from
their first values (priors from the real matches: `supply_prior_miss` 0.5, `supply_prior_miss_decay`
0.4, `supply_prior_hazard` 0.5, `supply_prior_weight` 4, `supply_memory` 0.9; `supply_premium_max`
3, `supply_value_margin` 1, `supply_piece_units` 12, `supply_max_pieces` 4, `supply_share_factor`
1.0); none of them was tuned.

### Done in this round

* `arena/supply_probe.py --cash-after X` (fixture: same stores, another purse), lowest cash and
  dry ticks per team; `experiments/apex_supply/cashcurve.py` (the curve, cached per game),
  `cashpool.py` (pooled), `trace.py` (tick-by-tick start of one game).
* Redesign from the real queues (part E of the record below), each behind its own switch, in
  `supply.py` with unit tests (29 in `tests/unit/test_apex_supply.py`): `supply_saving_offer`
  (offer of largest expected saving from learned queue odds, a `QueueBook` per supplier; no order
  where no offer saves), `supply_hazard_wait` (wait by the learned hazard per supplier and offer),
  `supply_tier_prior`, `supply_split_orders` (pieces), `supply_fair_split` (cash shared between
  stores), `supply_share_factor`, and the option `supply_growth_irr` (`enhanced_v4`'s length rule).
* `enhanced_v4` read and compared: the cash curve arm, the one-store model
  (`experiments/apex_supply/v4rule.py`). Game 20 added to the real-match scripts (`real/load.py`).
* Validation on confirm seeds: the module alone on 12 cells and on the 5 real-field cells, inside the
  whole bot on 6 cells, 8 scenarios, series, timing (below).

### The redesign from the real queues (priority 2), exploration seed `supply-dev10`

What was built (each a switch in `[strategy.apex_predator]`, all on by default; the derivations
are part E of the record below):

* `supply_saving_offer`: at every supplier the offer `l + d`, `d` in `0 .. min(supply_premium_max,
  f - supply_value_margin - l)`, with the largest expected saving over the alternative `f` (the
  cheapest dearer supplier with room, or the retail value `R/2` if none has room):
  `(1 - miss_d)(f - o) n + miss_d [(1 - never)((f - o)(n - w) - w (pen o + (R/2 - o))) - never pen D o]`.
  `miss_d` is learned per supplier (and apart for renewals in place) in a `QueueBook` of fading
  counts (`supply_memory` 0.9): a miss at `d` counts at every lower offer, a request served at
  `d` at every higher one, and at every offer if room was left behind it. Prior: `supply_prior_miss`
  0.5 x `supply_prior_miss_decay` 0.4 per credit at suppliers of a contested tier, 0 elsewhere,
  worth `supply_prior_weight` 4 requests (real: 24-77% / 2-24% / 3-10% at +0 / +1 / +2).
  `h` (and from it `w = min(1/h, D - 3)`, `never = (1 - h)^(D - 4)`) is the learned chance per
  later queue step that a request of ours that missed its first one is served, **per supplier and
  offer level** (pooled over offers it lost on contested fields: a list-price request behind rivals
  at +2 to +7 looked as likely to get in as one at +2, and long contracts kept choosing list price
  and waiting). No offer with a positive saving: nothing is ordered there.
* `supply_hazard_wait`: a request that missed its first step waits one more tick while
  `h (L - 2) (pen + (f - o) / o) > (1 - h) (R/2 / o - 1)` (replaces `supply_wait_ticks`).
* `supply_tier_prior`: contested = all capacity at its price or less is at most
  `supply_prior_factor` x market demand (by tier, not supplier by supplier).
* `supply_split_orders`: at a contested tier an order of at least 24 units is split into pieces of
  about `supply_piece_units` 12 (at most 4; never with 120 live contracts or a third of the game's
  contract allowance signed).
* `supply_fair_split` (priority 1, found in the trace of our own 5,000 start, part P): when cash
  cannot buy every store's shortfall at the chosen length, each store's new orders get the share of
  the budget that its shortfall is of the total, so all stores clear at about the same price. The
  base gave the whole budget to the stores in turn: at 5,000 the second store stayed closed for 30
  ticks while the first sold at 31; even at 20,000 it sold 8-15 units at 53-58 while the first
  sold 200 at 31-34. `enhanced_v4`'s `growth_start` shares the cash between stores the same way
  (`EnhancedV4Agent._order`: each shortfall times the share the cash buys); credited.
* `supply_share_factor` (1.0 = the base's fair-share cap): not varied yet.

Measured (`experiments/apex_auction/bench.py`, 4 games a cell, 500 ticks, seed `supply-dev10`,
A = the module as at the pause = `{"modules":["supply"],"set":{"supply_saving_offer":false,
"supply_hazard_wait":false,"supply_tier_prior":false,"supply_split_orders":false}}`):

| B | pricewar19:sunday40 | openai2:sunday40 | strong19:sunday40 | all 12 |
|---|---|---|---|---|
| first cut (hazard pooled over offers, no fair split) | -3.5% ± 3.0 (0/4) | -3.0% ± 2.4 (0/4) | +3.0% ± 0.6 (4/0) | (with strong19:generated +0.8%: -0.7% ± 1.6 over 16) |
| **defaults** (hazard per offer, fair split) | **+3.4% ± 2.1 (4/0)** | **+3.7% ± 2.9 (4/0)** | **+3.8% ± 3.0 (4/0)** | **+3.6% ± 1.4** |
| defaults, `supply_split_orders` off | -0.5% ± 3.7 | +1.9% ± 3.0 | +5.8% ± 1.7 | +2.4% ± 2.2 |
| defaults, `supply_saving_offer` off (+1/-1 rule) | -1.0% ± 3.7 | +0.7% ± 1.6 | +1.8% ± 1.0 | +0.5% ± 1.4 |
| defaults, `supply_hazard_wait` off | -1.8% ± 4.6 | +1.1% ± 3.9 | +4.0% ± 2.5 | +1.1% ± 2.4 |
| defaults, `supply_fair_split` off | -2.0% ± 3.6 | +2.7% ± 2.0 | +2.6% ± 2.2 | +1.1% ± 1.9 |

On the same games the module as at the pause was, against `enhanced_v3`: +8.9% ± 7.6,
+4.5% ± 2.1, +10.5% ± 6.1 (and strong19:generated +7.1% ± 1.8). The field dependence of the
premium (V1 of the record: no premium -13.2% on pricewar19, the premium -3.4% on strong19) is gone
on these seeds: the defaults gain on both. Each switch alone is inside its interval; together
they are 12 of 12 games better. Confirm-seed numbers: below, when the validation run ends.

### `enhanced_v4`'s `growth_start` against this module's start-up

Two parts. (1) Cash shared between the stores in proportion to what each lacks: the same rule as
`supply_fair_split` above, now in the module. (2) The length: the one with the highest internal
rate of return of a single contract, each unit earning the marginal revenue on a demand line from
the reservation price (no units) to the free-supply price (all wanted units), given what is already
coming; then at least the longest length the cash pays for whole. This module picks the length
whose steady regime earns most per tick with the capital (cash plus prepaid value) it has
(section 1.4). In the one-store model (`python experiments/apex_supply/v4rule.py`, ideal supply,
wealth at ticks 10 / 30 / 60 / 100; 300 and 420 customers; 5,000 to 25,000 start) the two rules are
close: v4's rule is ahead at tick 30 in all 8 cases (by 0-6%, mean about 4%), at tick 100 in 5 of 8
(the two within -1.3% to +3.3%); both beat `enhanced_v3`'s rule below 15,000. Not ported in this
round: at tick 100 the difference is about 1% of wealth, under 0.5% of a final score, and the
simulator comparison of the two whole start-ups is the cash curve (`enhanced_v4` arm, below; its
auction differs, so its stores differ from ours). Worth trying next as a switch: its tick-30 lead
is consistent.

### Game 20, the fifth real match (`battles/exports/20261206-030035-game20-practice-base/`)

`python3 -I experiments/apex_supply/real/{ladders,premium,teams}.py g20`. A fourth ladder: one
supplier at 18 (capacity 1,502), two at 19 (1,597 and 1,786), three at 20, one at 21; the market
bought 4,700-5,100 units a tick from tick 31. The 18 was full from tick 1 (99-100% to the end), the
19s 77-98%, the 20s at most 17%, the 21 never used. Fresh requests at the 18 served at their first
queue step at list price: 35% (ticks 0-10), 9% (11-30), 22% (31-60), 51-63% later; at +1: 100%,
84%, 90%, 73-90%; of the list-price requests that missed, 22-35% were served later (after 1.3-1.8
steps) and 12-62% never. At the 19s list price was served at once 55-100% of the time, +1 85-100%.
Same picture as the four other matches: the price of priority at the one tier everybody needs is
one credit, nothing is needed elsewhere, and a list-price request at the contested tier is a
gamble early in the game. Leaders' net cost per delivered unit 19.0-19.3 (premium 0.00-0.02;
Stefan 1 always +1 at 19.93, 4th); Diana 3 won while losing 62,925 on 139 requests that never got
capacity.

### Validation on confirm seeds (priority 3)

**The module alone against `enhanced_v3`** (seed `supply-confirm2`, 6 games a cell, 500 ticks,
`experiments/apex_auction/bench.py --a '{"kind":"spicebot","strategy":"enhanced_v3"}' --b '{"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}'`,
commit `532526b`; columns: games, mean rank A / B, paired rank difference, paired score ratio,
games B better / A better, wins, top 3, customers, share of budget paid at the auction, stores):

```
A = {"kind": "spicebot", "strategy": "enhanced_v3"}
B = {"kind": "spicebot", "strategy": "apex_predator", "modules": ["supply"]}
seed supply-confirm2 ticks 500 
cell                           n    rkA   rkB      rank B-A        score B/A  B/A better   win A/B   top3 A/B   cust A/B   paid A/B  stores
arena20:sunday40:seq           6   3.17  2.50  -0.67 ± 0.41    +9.5% ±  5.2%    6/0     0%/  0%   67%/100%   390/ 390   78%/ 78%  2.00/2.00
pricewar19:sunday40:seq        6   2.00  1.17  -0.83 ± 0.60   +10.1% ±  4.0%    6/0    33%/ 83%   83%/100%   483/ 483   71%/ 71%  2.00/2.00
openai2:sunday40:seq           6   1.67  1.17  -0.50 ± 0.67   +10.2% ±  2.9%    6/0    67%/ 83%   83%/100%   431/ 431   83%/ 83%  2.00/2.00
strong19:sunday40:seq          6   2.00  1.33  -0.67 ± 0.97   +15.7% ±  2.6%    6/0    67%/ 83%   83%/100%   512/ 512   81%/ 81%  2.00/2.00
strong19:generated:seq         6   1.83  1.33  -0.50 ± 0.67    +9.0% ±  4.0%    6/0    50%/ 83%  100%/100%   514/ 514   76%/ 76%  2.00/2.00
arena20:default:seq            6   5.83  5.67  -0.17 ± 0.60    +6.4% ±  6.6%    5/1    50%/ 33%   50%/ 50%   157/ 157   69%/ 69%  1.33/1.33
arena20:practice13:seq         6   7.33  5.17  -2.17 ± 1.99   +15.6% ±  8.4%    6/0    17%/ 50%   17%/ 50%   408/ 408   85%/ 85%  2.00/2.00
arena20:practice17:seq         6   8.50  6.33  -2.17 ± 1.55   +11.8% ±  5.3%    6/0     0%/ 17%   17%/ 17%   334/ 334   71%/ 71%  1.83/1.83
real20:sunday40:seq            6   3.50  2.17  -1.33 ± 1.20    +9.4% ±  2.8%    6/0    17%/ 33%   33%/ 83%   433/ 433   73%/ 73%  2.00/2.00
arena20:generated:par          6  11.33  9.17  -2.17 ± 0.94   +11.7% ±  4.4%    6/0     0%/  0%    0%/ 17%   292/ 292   79%/ 79%  2.00/2.00
arena20:sunday40:par           6   3.50  2.33  -1.17 ± 1.06   +12.0% ±  3.1%    6/0    33%/ 33%   50%/ 67%   476/ 476   87%/ 87%  2.00/2.00
strong19:default:par           6   4.17  3.00  -1.17 ± 1.38    +9.0% ±  5.5%    5/1    17%/ 17%   17%/ 50%   206/ 206   82%/ 82%  1.17/1.17
all cells, 72 paired games: rank B-A -1.125 ± 0.331; score B/A-1 +10.87% ± 1.42%  (1337 s)
```

**+10.9% ± 1.4 of score, rank -1.13 ± 0.33, 70 of 72 games better**; every cell positive, 10 of 12
cells 6/0; Sunday40, generated, Default, practice13 and practice17 maps, both auction types, and
the clones of the real field (`real20`: +9.4% ± 2.8, rank -1.33). No rejected action, no agent
error (the bench flags them; none).

**The five real-field cells** (coordinator's request after merge 5352791: clones whose shop buys
like the real teams, 18.97-20.63 a unit, 67-100% from the cheapest suppliers, rolled contracts;
the module alone against `enhanced_v3`, `--cells real`, 6 games, seed `supply-confirm4`, merged
tree `d8372c0` with the module of `532526b`):

```
A = {"kind": "spicebot", "strategy": "enhanced_v3"}
B = {"kind": "spicebot", "strategy": "apex_predator", "modules": ["supply"]}
seed supply-confirm4 ticks 500 
cell                           n    rkA   rkB      rank B-A        score B/A  B/A better   win A/B   top3 A/B   cust A/B   paid A/B  stores
real20:sunday40:seq            6   5.17  2.67  -2.50 ± 0.98   +16.1% ±  3.4%    6/0     0%/ 50%   33%/ 67%   468/ 468   78%/ 78%  2.00/2.00
real13:practice13:seq          6   3.17  1.67  -1.50 ± 0.98   +19.6% ±  7.5%    6/0    33%/ 67%   50%/100%   535/ 535   85%/ 85%  2.00/2.00
real17:practice17:seq          6   6.17  3.17  -3.00 ± 1.34   +13.7% ±  2.2%    6/0     0%/ 17%    0%/ 67%   514/ 514   76%/ 76%  2.00/2.00
real20b:sunday40:seq           6   5.50  3.67  -1.83 ± 1.28   +18.1% ±  3.7%    6/0     0%/ 33%   33%/ 67%   481/ 481   80%/ 80%  2.00/2.00
realg20:practice20:seq         6   6.67  4.17  -2.50 ± 0.98   +15.8% ±  3.5%    6/0     0%/ 17%   17%/ 50%   424/ 424   81%/ 81%  2.00/2.00
all cells, 30 paired games: rank B-A -2.267 ± 0.505; score B/A-1 +16.65% ± 1.99%  (209 s)
```

**+16.7% ± 2.0, rank -2.27 ± 0.51, 30 of 30 games better**: the largest gains of all the cells,
where the competition for the cheap suppliers is the real field's.

**What supply adds inside the whole bot** (same seed, A = `{"kind":"spicebot","strategy":"apex_predator","modules":["pricing","auction","parallel"]}`,
B = `{"kind":"spicebot","strategy":"apex_predator"}` with the defaults of this branch at `532526b`):

```
A = {"kind": "spicebot", "strategy": "apex_predator", "modules": ["pricing", "auction", "parallel"]}
B = {"kind": "spicebot", "strategy": "apex_predator"}
seed supply-confirm2 ticks 500 
cell                           n    rkA   rkB      rank B-A        score B/A  B/A better   win A/B   top3 A/B   cust A/B   paid A/B  stores
arena20:sunday40:seq           6   3.17  2.50  -0.67 ± 0.41    +9.5% ±  5.2%    6/0     0%/  0%   67%/100%   390/ 390   78%/ 78%  2.00/2.00
pricewar19:sunday40:seq        6   2.00  1.17  -0.83 ± 0.60   +10.1% ±  4.0%    6/0    33%/ 83%   83%/100%   483/ 483   71%/ 71%  2.00/2.00
strong19:generated:seq         6   1.83  1.33  -0.50 ± 0.67    +9.0% ±  4.0%    6/0    50%/ 83%  100%/100%   514/ 514   76%/ 76%  2.00/2.00
real20:sunday40:seq            6   3.50  2.17  -1.33 ± 1.20    +9.4% ±  2.8%    6/0    17%/ 33%   33%/ 83%   433/ 433   73%/ 73%  2.00/2.00
arena20:practice13:seq         6   7.33  5.17  -2.17 ± 1.99   +15.6% ±  8.4%    6/0    17%/ 50%   17%/ 50%   408/ 408   85%/ 85%  2.00/2.00
arena20:generated:par          6   6.17  3.83  -2.33 ± 1.20   +12.3% ±  3.7%    6/0     0%/  0%   17%/ 50%   397/ 397   90%/ 90%  2.00/2.00
all cells, 36 paired games: rank B-A -1.306 ± 0.493; score B/A-1 +10.98% ± 2.05%  (669 s)
```

**+11.0% ± 2.1, rank -1.31 ± 0.49, 36 of 36 games better.** On SEQUENTIAL cells the numbers are
identical to the module alone: with this branch's defaults the other modules do nothing there
(pricing all off, `auction_lookahead` off, `auction_playing_teams` changed no bid in these games,
the parallel planner acts only in ZONE_PARALLEL), so A plays exactly like `enhanced_v3`. The
informative cell is `arena20:generated:par`, where the parallel planner spends 90% of the budget
for 397 customers: supply adds +12.3% ± 3.7 there (6/0), the case priority 1 is about.

**Scenarios** (hidden settings; the module alone against `enhanced_v3`, 3 games each, seed
`supply-confirm3`):

```
A = {"kind": "spicebot", "strategy": "enhanced_v3"}
B = {"kind": "spicebot", "strategy": "apex_predator", "modules": ["supply"]}
seed supply-confirm3 ticks 500 
cell                           n    rkA   rkB      rank B-A        score B/A  B/A better   win A/B   top3 A/B   cust A/B   paid A/B  stores
arena20:sunday40:seq@pen50     3   7.33  3.67  -3.67 ± 6.23   +32.5% ± 42.6%    3/0     0%/  0%   33%/ 67%   334/ 334   70%/ 70%  2.00/2.00
arena20:sunday40:seq@pen0      3   4.33  3.67  -0.67 ± 0.65   +10.3% ±  0.8%    3/0    33%/ 33%   33%/ 33%   415/ 415   77%/ 77%  2.00/2.00
arena20:sunday40:seq@dur05     3   2.67  2.33  -0.33 ± 0.65    +4.3% ±  6.7%    2/1    33%/ 33%   67%/ 67%   333/ 333   80%/ 80%  2.00/2.00
arena20:sunday40:seq@dur25     3  11.33  4.67  -6.67 ± 3.97   +45.9% ± 34.0%    3/0     0%/  0%    0%/ 67%   370/ 370   85%/ 85%  2.00/2.00
arena20:sunday40:seq@short     3   3.33  2.33  -1.00 ± 1.96    +9.6% ±  3.4%    3/0    33%/ 33%   67%/100%   434/ 434   82%/ 82%  2.00/2.00
arena20:sunday40:seq@long      3   2.00  1.33  -0.67 ± 0.65    +7.4% ±  9.5%    2/1    33%/ 67%  100%/100%   434/ 434   83%/ 83%  2.00/2.00
arena20:sunday40:seq@cash50    3   1.67  1.00  -0.67 ± 0.65   +11.5% ±  1.4%    3/0    33%/100%  100%/100%   413/ 413   87%/ 87%  2.00/2.00
arena20:generated:seq@suppliers4   3   7.33  7.00  -0.33 ± 0.65   +10.2% ±  2.2%    3/0     0%/  0%   67%/ 67%   359/ 359   70%/ 70%  1.67/1.67
all cells, 24 paired games: rank B-A -1.750 ± 1.187; score B/A-1 +16.47% ± 8.08%  (649 s)
```

No error and no rejected action in any scenario; every scenario positive on average, 22 of 24
games better. The two games lost are one at `@dur05` (contracts at most 5% of the game) and one
at `@long` (1,000 ticks). With 3 games the intervals are wide; `@pen50` and `@dur25` are large
because `enhanced_v3` collapsed in some of those games (ranks 7.3 and 11.3).

**Same agent object over rounds** (`python -m arena.apex_series --a '{"kind":"spicebot","strategy":"apex_predator"}' --b <same> --keep b --cells arena20:sunday40:seq --series 2 --seed supply-confirm-series`):
a kept object against fresh ones, 2 series of 3 rounds: all 6 games identical. What the module
learns sits in `SupplyKnowledge` (queue books, hazards per supplier and offer, `full_since`) and is
reset when a new game starts; it is the part worth carrying to the next round on the same map.

**Decision time of the whole bot** (`python -m arena.apex_timing --spec '{"kind":"spicebot","strategy":"apex_predator"}' --games 2 --seed supply-confirm-timing`):
tick decisions mean 3.89 ms, p95 7.28, p99 8.12, worst 9.12 ms (arena20:sunday40:seq, 1,080
decisions); 3.91 / 7.00 / 7.87 / 8.67 ms on arena20:generated:par. Budget: p99 under 40 ms, worst
under 150 ms.

### What failed or is unsure, risks, when to switch off

* Failed: the first cut of `supply_saving_offer` with the queue hazard pooled over offers lost
  3.0-3.5% on the contested fields (`pricewar19`, `openai2`, 0 of 8 games better) against the
  module as at the pause; fixed by learning the hazard per offer level. The +1/-1 premium rule of
  the first round stays in the code behind `supply_saving_offer = false`.
* `supply_share_factor` was not varied (1.0 = the base); `supply_growth_irr` (the port of
  `enhanced_v4`'s length rule) is off and was never played in the simulator; copies of the bot in
  one game (`apexcopies5`) were not run in this round: by construction the offer never exceeds
  `f - supply_value_margin` and nothing is ordered where no offer saves, so copies cannot bid each
  other above the value, but that is not measured.
* The cash curve has 4 games a cell (12 pooled): the end-of-game slopes are wide; the tick-200
  slopes and the wide segments are the reliable part. Levels under 5,000 were not measured. It is
  measured with the simulator's opponents and with `enhanced_v3`'s pricing; the real leaders sell
  higher while goods are scarce, which would make a credit of early cash worth more, not less.
* What depends on the simulator: the queue odds the module learns are learned in each game from
  its own requests, so they hold for any field; the priors (50% miss at list price at a contested
  tier, 0.4 decay per credit, hazard 0.5) come from the five real matches. The simulated rivals
  cancel a queued request after two ticks; the real ones wait and roll in place, which makes the
  real queue move more (hazard 25-60% at list price): the hazard rule then waits longer, as it should.
* Pieces raise the number of contracts (live cap 120 of the server's 256, and no pieces once a
  third of the 5,000-contract allowance is used). Switch `supply_split_orders` off if a server
  enforces a lower contract limit.
* `supply_fair_split` holds cash back from the first store when capital binds. If one store's
  demand estimate is badly wrong its share is mis-spent for a few ticks; with plenty of cash it
  changes nothing (unit-tested: identical orders).
* Every behaviour falls back to the `enhanced_v3` decision on any exception (`_supply_errors`; 0 in
  the 336 games of the cash curves, with no rejected action and no agent error).

### In progress / next (06:30)

Nothing of mine is running. Unit suite on the merged tree (`d8372c0`): about 1,880 passed, 3
xfail, 4 failed, none of them in this module's files: `test_opponents_opus.py::...[11-blind-parallel]`
(known); `test_apex_parallel.py::test_a_new_first_lot_is_a_new_auction_even_if_nothing_closed_before`
and `::test_it_bids_once_per_lot_at_the_final_call_and_within_its_means` (auction phase, where this
module does nothing; they fail before this round's second merge too); and
`test_apex_pricing.py::test_with_the_plan_off_every_decision_is_the_one_of_enhanced_v3`, which
compares `apex_predator` with every other module's defaults on against `enhanced_v3` (the supply
defaults change the decisions; brief 2b asks such tests to switch the other modules off, e.g.
`switched_off()`). `tests/unit/test_apex_supply.py`, `test_apex_predator.py` and
`test_hardcoding_audit.py` pass. `ruff check src arena`: the 6 old findings in `arena/campaign.py`,
`arena/live.py`, `arena/server.py`, `sim/opponents/challengers.py` (not mine); none in my files.

Next, in order of worth:
1. More games on the cash curve (8 a cell) and a level under 5,000 (2,500), so the auction can see
   where the shop starts to fail.
2. Measure `supply_growth_irr` (the port of `enhanced_v4`'s length rule; it is ahead by about 4% at
   tick 30 in the one-store model).
3. `supply_share_factor` 1 / 2 / 4 with pieces and waiting (the leaders hold 85-100% of their units
   at the cheapest tier; we hold 73-78%).
4. Copies of the bot in one game (`apexcopies5`), to measure that copies do not bid each other up.
5. Carrying `SupplyKnowledge` to the next round on the same map (kept apart for that; not built).

### P. Cash curve per cell, and the trace behind `supply_fair_split`

Per-cell output of `cashcurve.py` (module as at the pause, `enhanced_v3`; seed
`supply-confirm-cash1`, games 0-3; columns: score, paired ratio to the natural cash, score gained
per tick in ticks 1-30 / 31-60 / 61-100, lowest cash, ticks ending under 500, net cost per
delivered unit):

```

arena20:sunday40:seq  v3  games 4  natural cash after the auction 27,082 (min 13,316, max 40,190)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  1,724,589                      1,744   2,335   2,930    7,016       0.0    0/4       21.42
     5,000  1,603,749    -7.2% ±  6.3        938   1,978   2,315    1,523       0.0    0/4       21.61
     8,000  1,608,474    -7.2% ±  3.1      1,118   2,053   2,410    2,418       0.0    0/4       21.69
    15,000  1,683,796    -2.5% ±  0.9      1,563   2,501   2,671    4,844       0.0    0/4       21.55
    25,000  1,746,795    +1.0% ±  6.9      1,698   2,460   2,913    7,404       0.0    0/4       21.34
    40,000  1,769,709    +2.3% ±  2.6      1,968   2,547   2,971    9,450       0.0    0/4       21.15
    60,000  1,783,446    +3.2% ±  2.1      1,831   2,680   3,034   12,534       0.0    0/4       21.21
  worth of a credit (final score per credit of starting cash): 5k-8k  1.57 ± 30.42; 8k-15k 10.76 ± 4.90; 15k-25k  6.30 ± 12.96; 25k-40k  1.53 ± 8.93; 40k-60k  0.69 ± 2.04
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  4.81 ± 6.93; 8k-15k  6.32 ± 2.05; 15k-25k  2.25 ± 1.46; 25k-40k  1.87 ± 1.12; 40k-60k  1.12 ± 0.36
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  7.36 ± 11.99; 8k-15k  9.52 ± 4.29; 15k-25k  2.17 ± 4.84; 25k-40k  2.36 ± 4.18; 40k-60k  0.88 ± 1.12

arena20:sunday40:seq  supply  games 4  natural cash after the auction 27,082 (min 13,316, max 40,190)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  1,784,255                      2,102   2,805   3,049    4,152       0.0    0/4       20.12
     5,000  1,741,553    -2.8% ±  2.7      1,693   2,548   3,139    1,580       0.0    0/4       20.11
     8,000  1,803,790    +0.6% ±  3.9      2,062   2,705   3,116    2,471       0.0    0/4       20.18
    15,000  1,808,434    +1.1% ±  3.3      2,323   2,749   3,217    4,190       0.0    0/4       20.30
    25,000  1,908,149    +6.5% ±  7.0      2,213   2,902   3,278    4,503       0.0    0/4       20.08
    40,000  1,795,768    +0.1% ±  5.3      1,905   2,704   3,165    4,152       0.0    0/4       20.13
    60,000  1,831,708    +2.9% ±  4.1      1,742   2,721   3,172    4,900       0.0    0/4       20.01
  worth of a credit (final score per credit of starting cash): 5k-8k 20.75 ± 18.42; 8k-15k  0.66 ± 3.70; 15k-25k  9.97 ± 7.69; 25k-40k -7.49 ± 7.14; 40k-60k  1.80 ± 3.05
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  5.95 ± 4.54; 8k-15k  2.89 ± 0.72; 15k-25k  1.37 ± 1.60; 25k-40k -0.31 ± 1.09; 40k-60k  0.80 ± 1.57
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k 12.53 ± 9.76; 8k-15k  2.58 ± 1.35; 15k-25k  2.72 ± 2.92; 25k-40k -2.23 ± 3.74; 40k-60k  0.99 ± 2.11
  supply against v3, same cash: natural +3.6% ± 1.9; 5k +8.9% ± 9.3; 8k +12.3% ± 1.6; 15k +7.4% ± 1.5; 25k +9.3% ± 6.7; 40k +1.4% ± 4.3; 60k +3.4% ± 4.1

strong19:generated:seq  v3  games 4  natural cash after the auction 24,064 (min 15,000, max 33,001)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,513,888                      3,016   4,066   4,844    8,019       0.0    0/4       21.28
     5,000  2,332,497    -7.3% ±  0.8      1,935   3,791   4,017    1,526       0.0    0/4       21.76
     8,000  2,377,483    -5.5% ±  2.4      2,157   3,570   4,194    2,431       0.0    0/4       21.69
    15,000  2,446,531    -2.7% ±  2.7      2,588   3,951   4,479    5,148       0.0    0/4       21.61
    25,000  2,512,635    -0.1% ±  0.9      3,137   3,955   4,781    8,038       0.0    0/4       21.35
    40,000  2,513,185    -0.1% ±  2.9      3,390   3,950   4,772   12,984       0.0    0/4       21.52
    60,000  2,563,567    +2.0% ±  1.4      3,456   4,294   4,632   15,610       0.0    0/4       21.15
  worth of a credit (final score per credit of starting cash): 5k-8k 15.00 ± 21.37; 8k-15k  9.86 ± 3.70; 15k-25k  6.61 ± 5.46; 25k-40k  0.04 ± 3.95; 40k-60k  2.52 ± 2.96
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  3.38 ± 8.23; 8k-15k  6.10 ± 2.01; 15k-25k  3.87 ± 1.88; 25k-40k  1.47 ± 1.23; 40k-60k  1.33 ± 0.63
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  5.11 ± 4.32; 8k-15k  7.73 ± 1.55; 15k-25k  4.51 ± 1.14; 25k-40k  1.59 ± 0.97; 40k-60k  1.16 ± 1.28

strong19:generated:seq  supply  games 4  natural cash after the auction 24,064 (min 15,000, max 33,001)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,691,299                      3,406   4,473   5,044    4,702       0.0    0/4       19.90
     5,000  2,568,141    -4.6% ±  2.5      2,255   3,982   4,451    1,030       0.2    1/4       19.93
     8,000  2,578,728    -4.3% ±  2.1      2,566   3,890   4,731    1,584       0.0    0/4       19.95
    15,000  2,653,242    -1.5% ±  1.5      3,223   4,261   4,848    3,254       0.0    0/4       19.91
    25,000  2,691,969    -0.0% ±  1.1      3,481   4,274   4,840    4,877       0.0    0/4       20.02
    40,000  2,714,145    +0.7% ±  2.1      3,260   4,480   5,021    4,185       0.0    0/4       19.86
    60,000  2,743,640    +1.9% ±  1.0      3,069   4,687   4,864    4,166       0.0    0/4       19.79
  worth of a credit (final score per credit of starting cash): 5k-8k  3.53 ± 14.70; 8k-15k 10.64 ± 3.54; 15k-25k  3.87 ± 4.83; 25k-40k  1.48 ± 2.48; 40k-60k  1.47 ± 2.06
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  6.92 ± 7.69; 8k-15k  6.08 ± 4.19; 15k-25k  1.78 ± 2.71; 25k-40k  1.45 ± 0.70; 40k-60k  0.71 ± 0.56
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  4.16 ± 7.09; 8k-15k  9.43 ± 2.40; 15k-25k  1.28 ± 4.11; 25k-40k  2.34 ± 1.25; 40k-60k  0.71 ± 0.84
  supply against v3, same cash: natural +7.1% ± 1.8; 5k +10.2% ± 2.2; 8k +8.5% ± 2.8; 15k +8.5% ± 2.1; 25k +7.2% ± 0.9; 40k +8.0% ± 1.2; 60k +7.0% ± 0.6

openai2:sunday40:seq  v3  games 4  natural cash after the auction 16,480 (min 6,000, max 27,248)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,197,970                      1,597   2,554   3,528    5,573       0.0    0/4       21.53
     5,000  2,103,975    -4.4% ±  4.9      1,202   2,450   3,161    1,523       0.0    0/4       21.66
     8,000  2,055,875    -6.6% ±  4.8      1,284   2,478   3,224    2,414       0.0    0/4       21.62
    15,000  2,154,773    -2.0% ±  5.7      1,607   2,859   3,565    4,806       0.0    0/4       21.70
    25,000  2,245,146    +2.0% ±  2.4      2,009   3,084   3,497    7,744       0.0    0/4       21.51
    40,000  2,274,162    +3.3% ±  3.3      2,316   2,722   3,928   10,740       0.0    0/4       21.38
    60,000  2,286,834    +4.2% ±  4.6      2,123   3,004   3,762   12,124       0.0    0/4       21.29
  worth of a credit (final score per credit of starting cash): 5k-8k -16.03 ± 16.81; 8k-15k 14.13 ± 7.48; 15k-25k  9.04 ± 9.14; 25k-40k  1.93 ± 4.25; 40k-60k  0.63 ± 7.41
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  2.93 ± 5.04; 8k-15k  5.97 ± 2.38; 15k-25k  2.61 ± 1.68; 25k-40k  2.04 ± 0.66; 40k-60k  0.80 ± 0.34
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  3.57 ± 15.11; 8k-15k  9.63 ± 3.47; 15k-25k  4.40 ± 1.90; 25k-40k  1.18 ± 0.84; 40k-60k  0.97 ± 1.86

openai2:sunday40:seq  supply  games 4  natural cash after the auction 16,480 (min 6,000, max 27,248)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,282,522                      2,089   3,091   3,356    3,774       0.0    0/4       20.45
     5,000  2,282,423    +0.1% ±  3.6      1,695   2,655   3,821    1,540       0.0    0/4       20.15
     8,000  2,312,714    +1.5% ±  5.6      1,906   2,766   3,711    2,538       0.0    0/4       20.28
    15,000  2,239,212    -1.8% ±  6.7      2,219   2,876   3,801    4,512       0.0    0/4       20.49
    25,000  2,314,442    +1.5% ±  2.9      2,043   2,883   3,975    4,618       0.0    0/4       20.23
    40,000  2,324,051    +1.8% ±  2.8      2,094   3,382   3,892    4,172       0.0    0/4       20.31
    60,000  2,313,862    +1.6% ±  4.8      1,746   3,030   3,995    4,421       0.0    0/4       20.16
  worth of a credit (final score per credit of starting cash): 5k-8k 10.10 ± 14.53; 8k-15k -10.50 ± 5.69; 15k-25k  7.52 ± 8.77; 25k-40k  0.64 ± 3.98; 40k-60k -0.51 ± 4.31
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  2.76 ± 8.38; 8k-15k  3.32 ± 3.50; 15k-25k  1.19 ± 0.61; 25k-40k  1.88 ± 0.89; 40k-60k  0.15 ± 0.69
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  6.65 ± 10.92; 8k-15k  1.67 ± 2.34; 15k-25k  1.53 ± 1.69; 25k-40k  1.56 ± 1.77; 40k-60k  0.73 ± 0.99
  supply against v3, same cash: natural +3.7% ± 4.6; 5k +8.6% ± 2.8; 8k +12.7% ± 3.1; 15k +3.9% ± 0.9; 25k +3.1% ± 1.7; 40k +2.1% ± 4.4; 60k +1.0% ± 3.0
```

The module with this round's defaults (`CASH_TAG=n2`, same seed and games):

```

arena20:sunday40:seq  supply  games 4  natural cash after the auction 27,082 (min 13,316, max 40,190)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  1,876,398                      2,366   2,813   3,049    3,572       0.0    0/4       19.75
     5,000  1,835,244    -1.8% ±  2.7      2,326   2,850   3,084    1,600       0.0    0/4       19.64
     8,000  1,877,008    +0.1% ±  2.5      2,434   2,870   3,148    2,495       0.0    0/4       19.79
    15,000  1,865,692    -0.2% ±  2.3      2,479   2,807   3,344    4,186       0.0    0/4       19.67
    25,000  1,911,198    +2.2% ±  6.1      2,483   2,914   3,267    3,921       0.0    0/4       19.57
    40,000  1,905,672    +1.4% ±  3.1      2,257   2,991   3,255    3,591       0.0    0/4       19.68
    60,000  1,940,962    +4.1% ±  4.4      2,140   2,929   3,268    5,119       0.0    0/4       19.70
  worth of a credit (final score per credit of starting cash): 5k-8k 13.92 ± 21.59; 8k-15k -1.62 ± 9.30; 15k-25k  4.55 ± 13.85; 25k-40k -0.37 ± 10.43; 40k-60k  1.76 ± 3.57
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  3.13 ± 3.97; 8k-15k  2.04 ± 0.61; 15k-25k  1.03 ± 1.12; 25k-40k  0.67 ± 1.33; 40k-60k  0.76 ± 1.38
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  9.57 ± 3.01; 8k-15k  0.30 ± 1.62; 15k-25k  2.53 ± 4.88; 25k-40k  0.40 ± 3.29; 40k-60k  1.16 ± 1.45

strong19:generated:seq  supply  games 4  natural cash after the auction 24,064 (min 15,000, max 33,001)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,768,542                      3,806   4,595   5,151    5,541       0.0    0/4       19.75
     5,000  2,677,165    -3.4% ±  1.2      3,289   4,463   4,850    1,541       0.0    0/4       19.78
     8,000  2,684,795    -3.1% ±  1.6      3,521   4,437   5,000    2,495       0.0    0/4       19.87
    15,000  2,741,847    -0.9% ±  0.9      3,779   4,473   5,023    4,694       0.0    0/4       19.80
    25,000  2,767,055    -0.1% ±  0.8      3,833   4,872   4,874    6,491       0.0    0/4       19.80
    40,000  2,762,535    -0.3% ±  1.3      3,781   4,965   4,931    6,384       0.0    0/4       19.76
    60,000  2,698,921    -2.4% ±  3.3      3,517   4,706   4,878    4,964       0.0    0/4       20.17
  worth of a credit (final score per credit of starting cash): 5k-8k  2.54 ± 6.81; 8k-15k  8.15 ± 6.92; 15k-25k  2.52 ± 2.43; 25k-40k -0.30 ± 0.98; 40k-60k -3.18 ± 4.19
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  5.05 ± 4.49; 8k-15k  2.40 ± 1.86; 15k-25k  1.76 ± 1.59; 25k-40k  1.24 ± 1.35; 40k-60k  0.11 ± 1.56
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  0.87 ± 11.65; 8k-15k  4.42 ± 3.76; 15k-25k  2.13 ± 1.68; 25k-40k  1.05 ± 1.16; 40k-60k -0.89 ± 2.02

openai2:sunday40:seq  supply  games 4  natural cash after the auction 16,480 (min 6,000, max 27,248)
      cash      score      vs natural t1-30/tick  t31-60 t61-100 low cash dry ticks dry games net/unit
   natural  2,314,959                      2,670   3,013   3,385    3,910       0.0    0/4       20.31
     5,000  2,303,575    -0.4% ±  3.5      2,318   2,850   3,064    1,541       0.0    0/4       20.31
     8,000  2,333,374    +1.1% ±  6.2      2,673   2,833   3,332    2,500       0.0    0/4       20.28
    15,000  2,379,746    +3.1% ±  6.7      2,884   3,200   3,414    4,590       0.0    0/4       20.31
    25,000  2,380,357    +3.2% ±  5.6      2,775   2,878   3,540    4,859       0.0    0/4       20.10
    40,000  2,374,449    +2.6% ±  3.6      2,675   3,031   3,621    4,636       0.0    0/4       20.16
    60,000  2,384,404    +3.0% ±  3.9      2,486   3,087   3,324    5,364       0.0    0/4       20.01
  worth of a credit (final score per credit of starting cash): 5k-8k  9.93 ± 25.35; 8k-15k  6.62 ± 6.66; 15k-25k  0.06 ± 4.63; 25k-40k -0.39 ± 6.55; 40k-60k  0.50 ± 1.92
  worth of a credit (score at tick 100 per credit of starting cash): 5k-8k  7.94 ± 11.47; 8k-15k  3.96 ± 4.45; 15k-25k  0.21 ± 2.05; 25k-40k  1.32 ± 0.68; 40k-60k  0.21 ± 1.36
  worth of a credit (score at tick 200 per credit of starting cash): 5k-8k  9.46 ± 17.82; 8k-15k  5.79 ± 6.71; 15k-25k  1.26 ± 1.10; 25k-40k  0.26 ± 1.78; 40k-60k  0.32 ± 1.10
```

Trace (`experiments/apex_supply/trace.py`, arena20:sunday40:seq, seed supply-dev9, game 0, two
stores, 25 large and 37 small): with 5,000 the module signed 36 units x 19 x 5 at tick 0 for store
25 and sold them at 56-60; store 37 got nothing until after tick 30 (closed price 124) while store
25's price fell to 31 by tick 20. `enhanced_v3` at 5,000 did the same on 3-tick contracts and
opened store 37 at tick 19. At the natural 20,176 the module supplied store 37 from tick 3 but with
8-36 units, priced 47-60, while store 25 sold 200-236 at 30-34: the base hands the round's budget
to the stores in turn. Hence `supply_fair_split`.

## Record at the pause of the first round (6 December 2026, 04:40)

Paused on the coordinator's instruction. No process of mine is running. Everything needed to go on
is in this file and on branch `apex-supply` (worktree `/home/razvan/SpiceRush-wt/apex-supply`):
`2b3c868` first cut and probe, `eeedec5` standing requests, queue outcomes read at T+2, unit tests,
`4c719bf` renewals feed only waiting requests that fit, this report's section 1, `2fcd37b` merge of
`apex-predator` (949e05c: match exports, baseline queue reset, new bench tools), then the
`WIP (paused)` commit that adds this section and `experiments/apex_supply/`.

Sections 2 to 7 of this report (algorithm, measurements, failures, risks, open questions) are NOT
written yet: until they are, this status section is the record.

### A. What is finished

* **Mathematics** of the contract rules: section 1 below. The derivations made after it was written
  (offer by expected value, waiting by hazard, pieces) are in part E here and not yet in section 1.
* **Code as committed** (`src/spicebot/strategy/apex/supply.py`, about 590 lines, all behaviours on by
  default, each with a switch):
  * `supply_learned_premium`: own supplier ladder; premium per supplier learned from our own queue
    outcomes (start `supply_premium_start` at the suppliers the market needs, +1 per order that
    missed its first queue step, up to `supply_premium_max`, -1 after `supply_premium_patience`
    wins with room to spare), never above the cheapest dearer list price with room minus
    `supply_value_margin`.
  * `supply_swap_roll`: a contract at a supplier with no room is cancelled one tick before its end
    and its successor signed at the same supplier in the same decision (successor reduced by what a
    request of ours already queued there at no lower an offer will take).
  * `supply_queue_wait`: a queued contract waits `supply_wait_ticks` (4) before the base's patience
    (2) starts, while it has `supply_wait_min_left` ticks left and waiting contracts lock at most
    `supply_wait_cash_share` of the cash; a contract that activated late is always ended a tick early.
  * `supply_standing_orders`: one small request per store waits in the queue of the cheapest full
    supplier for units now bought dear and short (`supply_dear_duration`); it is not counted as supply.
  * `supply_growth_duration`: short of capital, the length whose steady regime earns most (1.4 below).
  * Fail-safe: any exception in the module -> the `enhanced_v3` decision for that tick
    (`_supply_errors` counts them; 0 in every run so far). State reset when a new game starts with
    the same object (coordinator point 1: done, unit-tested; what is learned sits in
    `SupplyKnowledge`, kept apart so that a later stage can carry it to the next round).
* **Tests**: 19 in `tests/unit/test_apex_supply.py`, all passing at `4c719bf`. Hook outside my
  files: `MEANT[SupplyMixin]` in `tests/unit/test_apex_predator.py` (the methods the mixin overrides).
* **Probe** `arena/supply_probe.py` (same games as `apex_bench`; mechanism numbers; `--ledger`).
* **Tools kept in the repo because the scratch folder is not durable**: `experiments/apex_supply/`
  (`snap.sh`, `variants.sh`, `summ.py`, `ledger.py`, `NOTES.txt` = raw log of every run with its
  command, `startup.py` and `irr.py` = the start-up model of 1.4, `real/*.py` = the analysis of the
  match exports, part D). The shell scripts take the scratch folder from `$S`.

### B. NOT done, NOT verified (plainly)

* No run on `supply-confirm*` seeds: every number below is from exploration seeds.
* Not run: the coordinator's scenarios (`@pen50 @pen0 @dur05 @dur25 @short @long @cash50`,
  `@suppliers4`), the copies fields (`apexcopies5`), `arena.apex_timing`, a `par` cell, the
  `default` map (three cells of run M6 failed for a harness reason, see C), `observed19`, the two
  new maps.
* `apex_bench` with all switches off printed +0.00 only before the code existed (M0); since then
  the identity is covered by the unit test alone. Whole unit suite and `ruff check` were last run
  before the merge `2fcd37b`, not after it.
* Defaults are the first guesses, not tuned: V1 below says what to change.
* The module docstring is out of date in two places (it says a waiting contract's units are bought
  elsewhere: that idea was removed; it does not describe standing requests).
* The redesign of part E is designed, not started: not a line of it is in `supply.py`.

### C. Measured so far in the simulator (exploration seeds; 500 ticks; 4 workers)

Common: `cd spicebot; PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python`. Long runs were started
from a private copy of the tree (`experiments/apex_supply/snap.sh NAME`, then `cd $S/snap_NAME`)
because a run re-reads `config/defaults.toml` and the sources for every game: editing the tree
during a run killed one benchmark (`ConfigError: unknown setting`). The copy needs
`ln -sfn /home/razvan/SpiceRush-wt/apex-supply/game-server $S/game-server` or the `generated` and
`default` maps fail (`cannot read the organizers' generator settings`).

* **M0** identity before any code: `PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells pricewar19:sunday40:seq --games 4 --workers 4 --seed supply-dev0`: +0.00, +0.0%.
* **M1** what `enhanced_v3` pays (`PYTHONPATH=src $PY -m arena.supply_probe --spec '{"kind":"spicebot","strategy":"enhanced_v3"}' --field F --map M --games 8 --seed supply-dev`):

  | cell | score | net/unit | list | offer | overhead | cheapest tier | premium paid | of which bought nothing | lost cancelling queued |
  |---|---|---|---|---|---|---|---|---|---|
  | pricewar19:sunday40 | 2,111,069 | 21.85 | 19.14 | 21.05 | 3.8% | 62% | 257,945 | 95,631 | 41,879 |
  | openai2:sunday40 | 2,310,569 | 21.59 | | | | 67% | 247,574 | 93,712 | 35,707 |
  | arena20:sunday40 | 2,030,070 | 21.40 | | | | 65% | 209,790 | 83,691 | 21,774 |
  | strong19:sunday40 | 2,706,964 | 21.35 | | | | 62% | 251,900 | 152,646 | 14,012 |
  | strong19:generated | 2,658,867 | 22.21 | | | | 16% | 175,652 | 119,655 | 11,163 |

  `enhanced_v3` pays a premium on 100% of its units in every cell. Median length by signing tick
  (pricewar19): 4 in ticks 0-10 (59% of the paid ticks delivered), 9 in 11-30, 22 in 31-60, then
  50; on strong19:sunday40 3 until tick 30.
* **M5** hypothesis 2, same cell, 4 games, `--ledger`: `enhanced_v3` offers 18+1 on 13.7% of its
  units, **18+3 = 21 (the next tier's list price) on 50.2%** (25% of those contracts still missed
  the first queue step), and 21+1 on 36.1% **where no order ever missed its queue step**.
* **M2** lifting `fair_share_factor` alone (`--b '{...,"set":{"fair_share_factor":F}}'`, cells
  pricewar19, openai2, strong19 on sunday40:seq, 12 games, seed supply-dev): F=2: -1.2% ± 2.6,
  +0.5% ± 1.8, **+2.8% ± 1.4** (11/1); F=10: -1.8% ± 2.4, -2.6% ± 2.9, +1.2% ± 1.8. Not pursued then;
  see E6: to be retried together with pieces.
* **M3** start-up model (`python experiments/apex_supply/startup.py`; one store, 390 customers,
  wealth at tick 100): start 5,000: base rule 372,982, fixed 3 rolled 271,261, growth regime
  393,726; start 12,700: 398,794 / 285,110 / 414,118; with a price floor of 31: 5,000: 282,516 /
  144,341 / 332,586; 12,700: 299,226 / 150,704 / 348,577.
* **M4** ablation, probe, pricewar19:sunday40, 4 games, seed supply-dev (version `2b3c868` + bounded
  wait): all off 2,085,984 (net 21.89, cheap 64%); learned premium only 2,106,164 (net 22.12, cheap
  59%, **196.6k lost cancelling queued contracts**: without waiting a lower offer is a loss);
  renewal in place only 2,125,507 (21.64, 67%); wait only 2,126,977 (21.64, loss 22.1k); growth
  length only 2,168,810 (21.39, 71%; score at tick 100 372k against 359k); all four 2,269,663
  (**+8.8%**, net 20.51, cheap 74%, premium 158.5k of which 38k bought nothing).
* Standing requests added to that (same games): 2,285,232, net 20.74, cheap 73%; 3-20 requests per
  game got capacity, 0-2 were given up: no gain in cheap share in this field (rivals pay 21-22, our
  offer is capped at 20).
* **M6** first paired duel, all on, commit `eeedec5`, from a copy:
  `PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells pricewar19:sunday40:seq,openai2:sunday40:seq,arena20:sunday40:seq,strong19:sunday40:seq,strong19:generated:seq,arena20:generated:par,arena20:default:seq --games 6 --workers 4 --seed supply-dev1`

  | cell | n | rank B-A | score B/A | B better |
  |---|---|---|---|---|
  | pricewar19:sunday40:seq | 6 | -0.17 ± 0.33 | +5.1% ± 3.0% | 6/0 |
  | openai2:sunday40:seq | 6 | +0.00 ± 0.51 | +6.5% ± 4.8% | 5/1 |
  | arena20:sunday40:seq | 6 | -1.00 ± 0.72 | +6.3% ± 3.2% | 6/0 |
  | strong19:sunday40:seq | 6 | -0.17 ± 0.33 | +6.4% ± 2.5% | 6/0 |
  | all 24 | | -0.333 ± 0.281 | +6.0% ± 1.6% | |

  `strong19:generated:seq`, `arena20:generated:par`, `arena20:default:seq`: no data (the copy lacked
  `game-server/`; fixed with the symlink above, not re-run).
* **V1** seven settings on the same games, code `4c719bf`, 4 games per cell, seed supply-dev2
  (`experiments/apex_supply/variants.sh b v1 4 supply-dev2 pricewar19:sunday40:seq strong19:sunday40:seq strong19:generated:seq`
  with the seven `set` objects in `$S/variants.list`; table by `summ.py $S/v1_*.json`). Score against
  the defaults, and the defaults' own mechanism numbers:

  | setting | pricewar19:sunday40 | strong19:sunday40 | strong19:generated |
  |---|---|---|---|
  | defaults: score, net/unit, cheap, lost cancelling queued | 2,512,395, 20.99, 69%, 71k | 2,712,216, 20.11, 78%, 16k | 2,980,047, 21.01, 48%, 14k |
  | `supply_premium_max=1` | -4.4% | +2.6% | +0.1% |
  | `supply_premium_max=0, supply_premium_start=0` | **-13.2%** (107 contracts never activated, 333k lost) | **+3.4%** (net 19.41) | -0.6% |
  | `supply_standing_orders=false` | +0.2% | +0.8% | -0.1% |
  | `supply_wait_min_left=12` | +1.1% | +0.9% | +0.0% |
  | `supply_value_margin=0` | -0.2% | -0.1% | -1.7% |
  | `supply_swap_roll=false` | +0.0% | +0.3% | -1.6% |

  Four games per cell: differences under about 3% are noise. What it says: (1) the premium is worth
  13% where rivals bid (pricewar19) and costs 3% where nobody does (strong19:sunday40), so the
  rule that lowers it (only "won with room to spare") is too weak: it never fires at a supplier that
  is full; (2) standing requests, the longer `wait_min_left` and the value margin are not measurable
  here; (3) the losses are queue losses (71k per game on pricewar19), not unit prices.

### D. The four real matches (coordinator's note, items 1 to 4)

Data: `battles/exports/<match>/` (games 7 and 12 on Sunday40, 13 and 17 on two new maps). Scripts:
`python3 -I experiments/apex_supply/real/<script>.py`, keys `g7 g12 g13 g17`. Contract timing in the
export agrees with the rules engine: `END = SUBMITTED + DURATION`, `START = SUBMITTED + 1` when the
first queue step served it, `CANCELLED_TICK` = the tick after which the cancel was sent.

**D1. Ladders and how full they ran** (`ladders.py`). The module assumes nothing map-specific; it
reads prices, capacities and room from the observation. What the three maps look like:

| map | cheapest tiers (list: capacity) | then | units sold per tick, ticks 61-300 | how full |
|---|---|---|---|---|
| Sunday40 (g7, g12) | 18: 1,490 + 1,589 = 3,079 | 21: 1,881, 1,896, 2,127, 1,873; 24: 1,710 | 4,340-5,070 | both 18s 96-100% from tick 2-5; the 21s 3-42%, never full; 24 unused |
| practice13 (g13) | 18: 1,684; 19: 1,824 (3,508) | 22: 1,911, 1,799, 1,498; 23; 24 | 5,160 | 18: 100% from tick 1; 19: 95-98% from tick 5; 22s 61-72%, 25-33%, 9-20% |
| practice17 (g17) | 18: 2,241; 19: 1,796 + 1,650 (5,687) | 20: 1,863; 21; 24; 24 | 5,100-5,290 | 18: 99-100% from tick 2; 19s 83-93% (somebody left waiting at 2-5% of the queue steps); 20: 5-16% |

The maps `practice13.json` and `practice17.json` exist only as untracked files in the real-field
agent's worktree (`/home/razvan/SpiceRush-wt/apex-realfield/spicebot/arena/maps/`); my probe has not
been run on them yet (step 9 of F).

**D2. The premium that was needed** (`premium.py`, `queue.py`; requests signed in ticks 3-450).

* At suppliers that never filled (all the 20, 21, 22 tiers), every request at list price was served
  at its first queue step: 100% of several thousand requests in four games. A premium there buys
  nothing (`enhanced_v3` pays one on 36% of its units there, M5).
* At the suppliers that ran full, share of requests served at their first queue step, by credits
  over list:

  | supplier | +0 | +1 | +2 | +3 |
  |---|---|---|---|---|
  | g7 Drill 02 / 03 (18) | 77% / 76% | 80% / 87% | 97% / 96% | 100% |
  | g12 Drill 02 / 03 (18) | 53% / 75% | 76% / 76% | 94% / 90% | 100% |
  | g13 Drill 5 (18) | 24% | 77% | 90% | 99% |
  | g13 Drill 8 (19) | 59% | 76% | 91% | 100% |
  | g17 Drill 34 (18) | 62% | 98% | (7 requests) | |
  | g17 Drill 32 / 35 (19) | 97% / 97% | | | |

  In the first 60 ticks list price does worse (g7 ticks 11-30: +0 14-20%, +1 43-76%, +2 100%; g13
  Drill 5 ticks 11-300: +0 1-19%, +1 45-82%, +2 80-98%, +3 94-100%).
* Per queue step: somebody was left waiting at 34-47% of the steps at Sunday40's 18s, 86% at g13's
  18, 54% at g13's 19, 49% at g17's 18. The offer that would have been ahead of everybody left
  waiting was +1 at 39-100% of those steps, +2 at nearly all the others, +3 at 4-18 steps per
  supplier per game, +4 twice. Never more: the price of queue priority in four real games was 1 to
  2 credits, where `enhanced_v3` pays 3 on half of its units.
* **The queue moves.** Of the requests that missed their first step and were still waiting, the
  share served at the next step: at +0 53-59% (g7), 34-47% (g12), 25% and 46% (g13), 60% (g17); at
  +1 71-74%, 61-80%, 63% and 84%; much the same at the steps after. A miss is usually a wait of one
  or two ticks, not a loss, unless the owner cancels (the base cancels after two).
* **Small pieces fit.** Served at the first step at +0, by units per tick of the request: 1-5:
  87-97% (g13: 53%); 6-12: 49-86% (23%); 13-20: 50-66% (17%); 21-40: 26-64%; 41 and more: 5-68%.
  At +1: 1-5 80-100%, 13-20 71-86%, 81 and more 24-84%. The rule behind it: a request activates
  only if all of it fits, and the queue skips what does not fit. The leaders sign 4 to 6 pieces of
  13-20 units per decision.

**D3. Rolling as the leaders do it** (`rolling.py`, `teams.py`).

* 81-95% of the leaders' activated contracts are cancelled exactly one tick before their end. About
  a third of the successors are signed in the same decision at the same supplier (renewal in place,
  what `supply_swap_roll` does), a third were ordered 1-2 ticks earlier, the rest elsewhere.
* Fate of the successors signed in place at the full suppliers: at +0 served at once 67-77% (House
  bots, g7), 98% and 63% (Andrei, g12), 51-86% (g17), but only 19-40% in g13 (18-28% never); at +1
  70-76% at once and nearly all the rest one tick late (Diana, g12 and g13; Stefan 90%); at +2 100%
  (Ioan). So a renewal in place at list price loses its slot to requests already queued a quarter
  to a third of the time on Sunday40 and most of the time on a map with one cheapest supplier.
* What it costs them, against the derivation (1.3: one delivery missed per cycle, 2.0% at D = 50;
  overhead 0.83% at 50, 1.7% at 25, 5% at 10, 13% at 5): units missing against the store's median
  delivery in ticks 60-450: 1.3-3.9% (g7, g12), 3.8-8.3% (g13), 3.0-10% (g17). Overhead over the
  offer for the whole game: 1.6-2.2% (g7), 1.7-2.0% (g12), 2.6-6.3% (g13), 1.8-3.0% (g17). Lost on
  requests that never got capacity: 0.4k to 22k per game, except the three Diana bots in g13
  (133-141k each, 98-107 requests) that still finished 1st, 2nd and 4th.
* Net cost per delivered unit of the leaders: 18.83-18.93 in g7 (premium 0.06-0.10, 85-86% of their
  units from the 18s), 19.0-19.8 in g12 (Diana 2: always +1, 99% from the 18s, 19.34; but Ioan 1
  finished 3rd buying 96% of its units at the 21s for 21.38: supply cost is not the whole score), 19.9-20.4 in
  g13, 18.7-18.9 in g17 (no premium at all). Ours: 21.35 in g7 (66% cheap, median length 3 for 60
  ticks), 20.68 in g12, 21.64 and 22.71 in g13.
* A suspect for our 62-66% cheap share: the base's `fair_share_factor = 1.0` caps what we hold at a
  supplier at our share of market demand times its capacity; with 7% of the market that is about
  104 + 111 units at Sunday40's 18s, 63% of a 330-unit flow. The leaders hold 85-100%. Not verified.

**D4. Start-up from the leaders' cash** (`seat.py`, `replay.py MATCH TEAM`).

* The demand model holds on real data: with `R = 3 x mean list price` (61.71 on Sunday40) the pool
  computed from (price, demanded) of Clove House's stores is constant within 1% over prices from 31
  to 56. The leaders settle at 27-32, about `R / 2` (the price that maximises revenue), not at the
  one-tick profit price (about 40).
* Replay: the leader's seat (its stores' pool tick by tick, its starting cash), ideal supply for
  every rule (each order served at once at the cheapest list price), price that clears the shelf
  but never below the leader's settled price. Wealth = cash + stock + refund value (the score).

  | seat (start cash) | | t10 | t30 | t100 | lengths signed t0-10 / 11-30 / 31-60 |
  |---|---|---|---|---|---|
  | g7 Clove House (7,310) | as really played | 31.7k | 90.3k | 318k | 5 / 10 / 28 |
  | | `enhanced_v3` length rule | 27.0k | 65.1k | 321k | 3 / 3 / 5 |
  | | this module's rule | 31.4k | 98.8k | 369k | 6 / 29 / 50 |
  | | leaders' schedule 5/10/25/50 | 32.5k | 96.0k | 342k | 5 / 10 / 25 |
  | g7 Stefan 1 (5,116) | as really played | 23.1k | 76.0k | 268k | 5 / 11 / 20 |
  | | `enhanced_v3` / this module / schedule | 23.3k / 27.6k / 29.6k | 56.7k / 99.3k / 93.3k | 266k / 347k / 317k | |
  | g12 Diana 2 (9,839) | as really played | 28.9k | 88.7k | 277k | 6 / 10 / 25 |
  | | `enhanced_v3` / this module / schedule | 33.7k / 39.1k / 38.3k | 55.2k / 113.0k / 93.5k | 233k / 340k / 293k | |
  | g13 Diana 1 (8,209) | as really played | 21.6k | 56.6k | 257k | 5 / 8 / 15 |
  | | `enhanced_v3` / this module / schedule | 36.5k / 42.5k / 43.6k | 83.3k / 133.9k / 117.0k | 336k / 412k / 364k | |
  | g13 Andrei (11,479) | as really played | 24.4k | 69.3k | 307k | 5 / 5 / 10 |
  | | `enhanced_v3` / this module / schedule | 39.0k / 45.1k / 45.4k | 108.0k / 124.1k / 121.1k | 392k / 422k / 391k | |

  (Nutmeg House and Andrei 5% give the same picture.) Inside the model this module's rule is ahead
  of the leaders' schedule by 2-21% at tick 30 and 8-16% at tick 100, and ahead of the
  `enhanced_v3` rule by 15-105% at tick 30. The model is trustworthy where the leader's supply was
  clean (Clove: model of its own schedule 32.5k / 96.0k against 31.7k / 90.3k played) and optimistic
  where it was not (Diana 1 in g13 delivered one unit per tick in ticks 14-15 and lost 133k on
  requests that never got capacity at the one 18 supplier).
* The same question asked decision by decision, in the leader's own state (its capital = cash +
  prepaid value of live contracts, its flow): length signed by the leader / by this module's rule /
  by the `enhanced_v3` rule: ticks 0-5: 5-6 / 5-7 / 3-5; 6-10: 5-8 / 6-15 / 3-6; 11-20: 5-13 / 9-22 /
  3-9; 21-30: 6-26 / 14-42 / 3-17; 31-45: 6-30 / 27-50 / 3-21; 46-60: 15-50 / 42-50 / 14-20; 61-100:
  38-50 / 38-50 / 31-50. The rule starts where the leaders start and lengthens about twice as
  fast; the `enhanced_v3` rule is the 3-tick start of our real games.
* What the leaders know that `enhanced_v3` does not: never the shortest contract (5-6 at tick 0);
  renewal in place; small pieces; waiting in the queue (they cancel a queued piece after about 3
  ticks, not 2, and most are served before); nearly all cash committed every tick (the replay says
  the share of cash matters little: 70%, 90% and 100% are within 1% for this module's rule); a
  clearing price of 50-59 on the first small deliveries (pricing, not this module).
* Not accounted for in the replay and a reason for the leaders' slower ladder: a long contract that
  never gets capacity loses a fifth of its whole price (ten ticks' worth at D = 50). With pieces
  and waiting (E) that risk is small; without them it argues for shorter lengths early.

### E. Findings not yet in the code: the redesign that was about to start

The real queues (D2) change the picture that M4 and V1 gave in the simulator. All of this is
derived from the rules; none of it is implemented or measured.

1. **Pieces.** Split every order into pieces of about 12 units (`supply_split_orders`,
   `supply_piece_units`, at most `supply_max_pieces` per supplier and store; no splitting once
   about 120 contracts are live or `_contracts_signed` passes a third of `contract_budget`: the
   server allows 256 live and 5,000 in all, and the base stops rolling at 60% of the budget). With
   leftover room `L` and an order of `X > L`, one contract gets nothing and pieces get `L` rounded
   down to whole pieces. Signatures of renewals and standing requests must then be registered per
   piece.
2. **The offer by expected saving**, replacing the +1/-1 rule. A premium is paid on every tick of
   the contract and buys only the wait it avoids, so it pays for short contracts and not for long
   ones when the queue moves. For a supplier with list price `l`, an alternative at `f` (cheapest
   dearer list price with room), length `D`, `n` deliveries (`D - 2` rolled), offer `o = l + d`:

   `saving(d) = (1 - miss_d)·(f - o)·n + miss_d·[(1 - never)·((f - o)·max(0, n - w) - w·(pen + m)·o) - never·pen·D·o]`

   with `miss_d` the learned chance that an offer of `l + d` misses its first queue step, `h` the
   learned chance per step that a waiting request is served, `w = min(1/h, D - 3)`,
   `never = (1 - h)^max(0, D - 4)`, `pen` the penalty share (0.2) and `m = retail / o - 1` the margin
   a missing unit loses. Take the `d` in `0 .. min(supply_premium_max, f - margin - l)` with the
   largest saving (ties: the lower); if no saving is positive, do not order there (this is the
   "stop bidding" that the copies test asks for, and the cure for the 71k of queue losses on
   pricewar19). Sort the ladder by expected unit cost `f - saving / n`. Worked with the real rates
   (miss 50% / 20% / 8% at +0 / +1 / +2, `h = 0.5`, gap 3): D = 50: 126 / 89 / 44 per unit, so list
   price and wait; D = 5 with the first ticks' margin: all three about zero or negative, so +2 or
   the sure supplier.
   Learning: per supplier and kind (fresh order, renewal in place) a `QueueBook` with fading counts
   `served[d]`, `missed[d]`; one record per decision and offer level; a miss at `d` is a miss at
   every lower level, a win at `d` a win at every higher one, a win with room left over a win at
   every level; `miss_d = (missed + prior_d·W) / (missed + served + W)`, prior
   `supply_prior_miss·supply_prior_miss_decay^d` (0.5 and 0.4 from D2) at suppliers of a contested
   tier and 0 elsewhere, `W = supply_prior_weight` (4), counts multiplied by `supply_memory` (0.9)
   at each record, which also brings a lower offer back into play after a while.
   `h = (served_late + h0·W) / (steps_waited + W)` with `h0 = supply_prior_hazard` (0.5), counted per
   supplier from every request of ours that missed its first step.
3. **Waiting by the same arithmetic.** For a queued request with `L` ticks left: one more tick in
   line pays when `h·(L - 2)·(pen + (f - o)/o) > (1 - h)·r`, where `r = m` while its units are
   counted as supply and `r = (f·overhead(short) - o)/o` (about 0.15-0.2) once they are bought
   elsewhere for a short time. So: wait `supply_wait_ticks` (1-2) steps in the pipeline if the
   first inequality holds, then turn the request into a standing one (out of the pipeline, covered
   by short dear contracts) while the second holds and the standing share allows, else let the base
   cancel it. This replaces `supply_wait_min_left`, the fixed `supply_wait_ticks = 4` and
   `supply_standing_failures`. With `h = 0.5` it waits for anything with 4 ticks left; with
   `h = 0.05` only for contracts with 35 left (11 as a standing request).
4. **Prior by price tier**: a supplier is contested when the capacity of all suppliers at its price
   or less is at most `market x supply_prior_factor` (the base's market estimate is at the one-tick
   profit price, about 20% under what the real field sells, so 1.25 is right: it flags the 18s on
   Sunday40, the 18 and the 19 of practice13, only the 18 of practice17, as in D1). Today the rule
   is per supplier in id order and wrongly flags the first 21 of Sunday40.
5. **Renewal in place only when it pays**: `(D - 1)·(f - o) > retail - o` (the delivery it misses
   each cycle against the dearer supplier the base's roll would use) and a positive saving at the
   renewal book's best offer; `supply_swap_min_duration` stays as a floor. When learning is off, a
   renewal offers what the old contract paid.
6. **Our share of a supplier**: an own `supply_share_factor` for the module's ladder instead of the
   base's `fair_share_factor = 1.0` (D3 last point; M2 measured 2.0 alone at +2.8% ± 1.4 on strong19
   and nothing elsewhere; to be measured again with pieces and waiting: try 1, 2, 4).
7. **Worth carrying to the next round on the same map** (not implemented, by instruction): the two
   `QueueBook`s and `h` per supplier, `full_since`, the game length, and the demand parameters
   (`k = 3` and the pool per store check out exactly on real data).
8. Still judged worth under 0.5% and skipped: end of game, shelf overflow, cancelling a dear
   contract in mid-life (1.5 below). The share of cash committed per tick joins them (D4).

What did not work so far: buying a waiting contract's units elsewhere at once with 10-tick
contracts (the base then cancelled about 65 contracts a game at 27 credits a unit; score 2,198,486
against 2,269,663 for a bounded wait); lifting the fair-share cap alone (M2); a learned premium
without waiting (M4); standing requests in fields where rivals pay more than our value cap (no
gain, no loss).

Conclusions that depend on the simulator's opponents: everything in C. The simulated rivals
pre-order a successor two ticks early and cancel a queued request after two ticks; the real ones
renew in place, split and wait (D2, D3), which makes the real queue cheaper to wait in and list
price more often enough. `observed19` is the nearest field in the repo; the real-field agent is
building closer clones (`real20`, in its worktree, not merged).

### F. Next steps, in order

```
cd /home/razvan/SpiceRush-wt/apex-supply/spicebot
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python; RUFF=/home/razvan/SpiceRush/spicebot/.venv/bin/ruff
export S=/tmp/claude-1000/s/884759033213/scratchpad/supply   # any scratch folder
mkdir -p $S; ln -sfn /home/razvan/SpiceRush-wt/apex-supply/game-server $S/game-server
ALL_OFF='{"kind":"spicebot","strategy":"apex_predator","set":{"supply_learned_premium":false,"supply_swap_roll":false,"supply_queue_wait":false,"supply_growth_duration":false,"supply_standing_orders":false}}'
APEX='{"kind":"spicebot","strategy":"apex_predator"}'
```

1. Check the tree after the merge: `PYTHONPATH=src $PY -m pytest tests/unit -q -x -p no:cacheprovider`
   (one known failure that is not mine: `test_opponents_opus.py::...[11-blind-parallel]`) and
   `$RUFF check src arena tests/unit/test_apex_supply.py` (5 old findings in `arena/campaign.py`,
   `arena/live.py`, `arena/server.py` are not mine).
2. Implement E1 to E6 in `supply.py` (keep the hooks: `actions`, `_order`, `_retiring`, `_retire`,
   `_pipeline`, `_duration`; keep every behaviour behind a boolean, `test_apex_predator.py` switches
   all booleans off and demands the `enhanced_v3` decisions), the keys in `ApexPredatorConfig` and
   `config/defaults.toml`, the `learned` sheet of `arena/supply_probe.py`, and rewrite the unit tests
   that name `premium`, `swap_premium`, `spare`, `supply_wait_min_left`, `supply_standing_failures`.
   If E2 proves worse than the committed +1/-1 rule in step 4, keep the committed rule and add only
   pieces, the tier prior, the waiting rule and the share factor.
3. Identity: `experiments/apex_supply/snap.sh c; cd $S/snap_c; PYTHONPATH=src $PY -m arena.apex_bench --b "$ALL_OFF" --cells pricewar19:sunday40:seq,arena20:generated:par,strong19:default:seq --games 2 --workers 4 --seed supply-dev3` must print +0.00 in every cell.
4. Explore on `supply-dev*`: one `set` per line in `$S/variants.list` (`{}` = defaults), then
   `experiments/apex_supply/variants.sh c v2 4 supply-dev4 pricewar19:sunday40:seq strong19:sunday40:seq strong19:generated:seq observed19:sunday40:seq openai2:sunday40:seq`
   and `$PY experiments/apex_supply/summ.py $S/v2_*.json`. Variants worth a line: pieces off,
   `supply_piece_units` 8 / 12 / 20, `supply_share_factor` 1 / 2 / 4, `supply_premium_max` 0 / 3,
   standing off, renewal in place off, `supply_wait_ticks` 0 / 1 / 2, growth length off.
5. Paired duel of the chosen defaults on dev seeds (`--b "$APEX"`, cells of M6 plus
   `observed19:sunday40:seq`, 6 games, seed supply-dev5), then fix the defaults.
6. Copies: `--cells apexcopies5:sunday40:seq,apexcopies5:generated:par,v3copies5:sunday40:seq --games 6 --seed supply-dev6`
   with the probe's `--all-teams` on one copies game to see whether copies bid each other up (their
   mean premium against a single copy's).
7. Scenarios the coordinator asked for: `--cells arena20:sunday40:seq@pen50,arena20:sunday40:seq@pen0,arena20:sunday40:seq@dur05,arena20:sunday40:seq@dur25,arena20:sunday40:seq@short,arena20:sunday40:seq@long,arena20:sunday40:seq@cash50,arena20:generated:seq@suppliers4 --games 4 --seed supply-dev7`:
   no errors, no rejected actions, no loss against `enhanced_v3`.
8. Decision time: `PYTHONPATH=src $PY -m arena.apex_timing --spec "$APEX" --games 3` (whole bot: p99
   under 40 ms, worst under 150 ms; `enhanced_v3` alone: 6 ms mean, 9 ms worst).
9. The two new maps: copy `practice13.json` and `practice17.json` from
   `/home/razvan/SpiceRush-wt/apex-realfield/spicebot/arena/maps/` into `$S/snap_c/arena/maps/` (ask
   the coordinator whether they are final), then
   `PYTHONPATH=src $PY -m arena.supply_probe --spec "$APEX" --spec '{"kind":"spicebot","strategy":"enhanced_v3"}' --field observed19 --map practice13 --games 4 --seed supply-dev8 --workers 4`
   and the same with `--map practice17`.
10. Confirm on fresh seeds, once: `--b "$APEX" --cells pricewar19:sunday40:seq,openai2:sunday40:seq,arena20:sunday40:seq,strong19:sunday40:seq,strong19:generated:seq,observed19:sunday40:seq,arena20:generated:par,arena20:default:seq --games 12 --workers 4 --seed supply-confirm1`.
11. Write sections 2 to 7 of this report from parts C to E and `experiments/apex_supply/NOTES.txt`,
    update the module docstring, run step 1 again, commit, and send the final message (headline
    numbers from step 10 only).

Code: `src/spicebot/strategy/apex/supply.py` (`SupplyMixin`), settings `supply_*` in
`[strategy.apex_predator]` (`config/defaults.toml`) and `ApexPredatorConfig`, tests
`tests/unit/test_apex_supply.py`, mechanism probe `arena/supply_probe.py`.

Everything below was measured in the simulator, against our own model opponents, with seeds
`supply-dev*` (exploring) and `supply-confirm*` (confirming). Section 7 says which conclusions
depend on those opponents.

## 1. The contract rules, as arithmetic

Notation: a contract of `q` units per tick, offer `o`, length `D`, signed in the decision after
tick `S`. `c = o·q` is the price of one tick, `ρ` the share of an unused tick that a cancellation
gives back (`ρ = 0.8` with the documented 20% penalty), `E = S + D` the end tick.

* It pays `D·c` at once. It goes through its first queue step at tick `S + 1`; if it activates at
  `A = S + 1 + k` (`k` = queue steps missed), it delivers at `A + 1 … E`.
* The refund clock starts at activation: cancelled in the decision after tick `t`, an ACTIVE
  contract gets back `ρ·(D − (t − A))·c`; a QUEUED one gets back `ρ·D·c` at any time before `E`
  and nothing at `E`.

From this, one identity: **a contract cancelled before its end costs `n·c + (1 − ρ)·(D − n)·c`,
where `n` is the number of deliveries it made.** Every prepaid tick that does not deliver costs
20% of its price if the contract is cancelled and all of it if the contract is left to run out.

| what happens to the contract | deliveries | net cost | wasted |
|---|---|---|---|
| activates at once, runs out | `D − 1` | `D·c` | `1.0·c` |
| activates at once, ended one tick before its end (the base's roll) | `D − 2` | `(D − 2ρ)·c` | `2(1 − ρ)·c = 0.4·c` |
| activates `k` ticks late, runs out | `D − 1 − k` | `D·c` | `(1 + k)·c` |
| activates `k` ticks late, ended one tick before its end | `D − 2 − k` | `(D − ρ(k + 2))·c` | `(1 − ρ)(k + 2)·c = 0.4·c + 0.2·c` per tick waited |
| cancelled while queued, whenever | 0 | `(1 − ρ)·D·c` | `0.2·D·c` |
| still queued at its end tick | 0 | `D·c` | `D·c` |

Cost per delivered unit, as a multiple of the offer: `D/(D − 1)` run out, `(D − 1.6)/(D − 2)`
rolled: 1.40 for `D = 3`, 1.13 for 5, 1.07 for 8, 1.05 for 10, 1.022 for 20, 1.0083 for 50.

Five consequences, each of which became a behaviour or a decision not to build one.

### 1.1 Waiting in a queue is cheap, leaving it is dear

Cancelling a queued contract loses `0.2·D·c` whenever it is done: ten ticks' worth for `D = 50`.
Waiting and then activating `k` ticks late loses `0.2·k·c` (provided the contract is then ended a
tick before its end, so that the waited ticks are refunded). The loss of leaving is therefore
sunk at signing: for the contract's own money, waiting weakly dominates cancelling at every tick
before `E − 1`, and it is strictly better as soon as the contract will deliver once.

What waiting costs lies outside the contract: the cash it locks (`ρ·D·c`, which matters only
while capital is short) and the units that do not arrive. One more tick of waiting is worth it
when `h · (1 − ρ) · (L − 2) > m`, with `h` the chance per tick that capacity comes, `L` the ticks
the contract still has, and `m` what a missed delivery costs in ticks of the contract's price
(0 while the shelf buffer covers it, about 0.7 when sales are lost). With the measured `h` (37%
of the contracts that miss their first queue step activate at the next one, about 20% per tick
after that) a long contract should wait many ticks and a contract with ten ticks left should not
wait at all. The base cancels every queued contract after `queue_patience_ticks = 2`.

A contract that did activate late must always be ended one tick before its end: the refund of
`k + 2` ticks at 80% is worth more than its last delivery as soon as `k ≥ 1`. The base ends it
only when the shelf covers the missing delivery.

### 1.2 A premium buys a place in one queue, once

At a queue step the requests at a supplier are served highest offer first, then oldest. With
room `R` and requests for `X ≤ R` everybody is served and a premium bought nothing. The most
capacity at supplier `s` is worth is what the alternative costs: the list price `f` of the
cheapest dearer supplier that has room. An offer of `f` at `s` gains nothing and adds queue risk,
so the offer has to stay strictly under `f`.

### 1.3 Capacity that is cancelled goes to the queue before anybody sees it

Cancelling an ACTIVE contract frees its capacity at once; the next queue step hands it to the
requests already queued at that supplier, and only what they leave is visible at the next
decision. An ACTIVE contract is never displaced. Hence:

* A contract at a full supplier can be renewed **at that supplier** by cancelling it one tick
  before its end and signing its successor in the same decision ("swap"). Nobody sees the
  capacity free; only requests already queued there (higher offer, or same offer and older) can
  take the slot. The price per delivered unit is the roll's. The slice misses one delivery per
  cycle (the successor delivers from `E + 1`, the old contract's last delivery was `E − 1`), so
  the cycle is `D − 1` ticks for `D − 2` deliveries: 2% fewer units per slot at `D = 50`, 14% at
  `D = 8`, 25% at `D = 5`. The missing tick comes from the shelf buffer.
* The base's roll orders the successor two ticks early, where there is room. At a full supplier
  that is a dearer one, and the cheap capacity it then cancels is shown to everybody. Letting the
  contract run out shows it too, and loses the roll's refund.
* A request that already waits in the queue of a full supplier is served before anybody who
  orders after seeing room. Being in line early beats predicting a release: priority among equal
  offers is by age, a rival's contract end cannot be read from `used`, and the price of being
  early is `0.2·c` per tick. It pays when `π·[(f − o)(D − 2 − k) − 0.2·o·k] > (1 − π)·0.2·o·D`
  (`π` the chance that it gets capacity, `k` the wait): with a gap of 3 credits, `o = 18`,
  `D = 25` and `k = 5` it needs `π > 71%` for one contract alone, and far less once the slot is
  kept through renewals.

### 1.4 Short of capital, the length that grows fastest is not the shortest

In a steady regime of contracts of length `D` renewed without a gap, one unit of flow keeps
`tied(D)` ticks of its price paid in advance: the whole price for the two ticks before the first
delivery, one tick less after each delivery, averaged over the ticks between two signings.
`tied(D) = (D² + 3D − 2) / (2(D − 2))` rolled (8.0, 6.5, 6.3, 6.5, 7.2, 8.0, 12.7, 27.6 for
`D` = 3, 4, 5, 6, 8, 10, 20, 50) and `(D² + 3D) / (2(D − 1))` run out (4.5, 4.7, 5.0 for 3, 4, 5).
Capital `K` carries `q = K / (p · tied(D))` units per tick; they sell at the price `P(q)` that
clears `q` and cost `p · overhead(D)` each, so the regime earns `q · (P(q) − p · overhead(D))` per
tick.

* With very little capital (`P` near the reservation price) the best rolled length is 5, not 3:
  a 3-tick contract ties as much capital per unit as a 10-tick one, because it pays three ticks
  for one delivery.
* As capital grows, `q` reaches what the stores can sell and the best length is the longest the
  capital carries. With 320 units per tick at 19 credits: `K` = 40,000 carries `D` ≈ 5-6, 60,000
  ≈ 14, 100,000 ≈ 27, 168,000 = 50. This is the ladder of the leaders of the practice games
  (median 5-6 in ticks 0-10, 6-10 in 11-30, 12-25 in 31-60, then 50).
* The base (`AdaptiveAgent._duration`) values every unit at the reservation price, so short of
  cash it maximises units and takes the shortest length. Internal rate of return per tick of one
  contract at retail/offer = 1.6 (retail 30 against 19): 3.3% for `D = 3` rolled, 8.0% for 5-6,
  7.4% for 8, 1.9% for 50.

### 1.5 What is worth less than 0.5% of the score

* **End of the game.** A contract that ends `j ≥ 1` ticks after the last tick wastes
  `0.2·(j + 1)·c`; one that ends exactly at the last tick wastes `1.0·c`. Ending one tick after
  the last tick is the optimum (`0.4·c`), which is what the base aims at. The length is known to
  within ten ticks; aiming at the upper bound instead of the lower one would save about
  `0.3%` of the score in the worst case (four to five extra ticks bought with 3-tick contracts
  at 1.4 times the price). Not built.
* **Shelf overflow.** 0.02% to 0.3% of the units in the simulator, 0.6% in the practice games:
  under 0.1% of the score. Not built.
* **Cancelling a dear contract in mid-life to take cheap capacity.** It loses 20% of the
  remaining value to save `(21 − 18)/21 = 14%` of it. Never worth it with the documented penalty;
  dear capacity is bought short instead (section 2.5).
