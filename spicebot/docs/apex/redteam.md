# Red team of `apex_predator`: opponents that play against us on purpose

## STATUS (2026-12-06 07:20, after the checkpoint; branch `apex-redteam`, merged `apex-predator` 3080a34)

Since the checkpoint (coordinator, 06:25): the acceptance suite (below, `arena/hostile_acceptance.py`); the
"not done" list, all on dev seeds:
- **`enhanced_v4` is destroyed by one supply trap**: -95.1% ± 2.8% (6/0), 212 queued cancels a game (V4b);
  `apex_predator` is not hurt by the same trap (+1.8% ± 12.6%).
- The real-field cells as background: three closers cost 61-130 customers in every cell (`real13`, `real17`,
  `real20b`, `realg20`), one store 4/16 in two of them; two dumpers -24.6% / -25.6% in `real17` / `real20b`;
  in ZONE_PARALLEL four deniers -184 ± 48 customers in `real13` (R).
- `strong19`: two dumpers -22.9% ± 4.0% (6/0); `openai2`: nothing measurable.
- Generated map, ZONE_PARALLEL: four deniers -167 ± 67 customers, one store 10/12; a DNQ with four flooders,
  24 stores left unsold (A5). Sequential: three closers give one store in 3/6 games.
- Default, whole games: sniper and deniers, no change of score measured (8 games).
- Line-ups `hostile_<attack>_<cell>` for `real13`, `real17`, `real20b`, `realg20`; `--map` accepts the practice maps.

- **The suite's reference run on the current `apex_predator`: DNQ in 4 of 16 Default ZONE_PARALLEL auctions
  with four deniers** (A3 at four times v3's rate); two dumpers -24.8% ± 9.3% in `real20`, -11.9% ± 7.9% in `arena20`.

- `enhanced_v3` against the same supply trap (dev11): +2.6% ± 10.8%: only v4 collapses.

Nothing in progress. Next: the suite on the integrated commit with the coordinator's seed prefix.

### The checkpoint STATUS (06:30), unchanged below

#### STATUS (2026-12-06 06:30, checkpoint; branch `apex-redteam`)

Targets: `enhanced_v3`; `apex_predator` with the merged defaults (supply module and `parallel_plan` on,
`auction_lookahead` off, so its sequential auction is `enhanced_v3`'s); `enhanced_v4` (asked at 04:45).

**Confirmed (confirm seeds, with intervals):**
- A2, `hostile_closer` (`redteam-confirm2`): we end with one store in 1/24 auctions without it, 5/24 with one
  closer, 8/24 with three; customers -72 ± 55 and -130 ± 55; whole games -16.2% ± 15.5% (rank +4.5 ± 3.8) and
  -24.9% ± 18.5% (rank +6.0 ± 3.1). The closers gain 400 thousand over the seat they take: an exploiter.
- A3, deniers on the Default map, sequential (`redteam-confirm3`, 32 auctions): one store 19/32 -> 30/32, customers
  -51 ± 19 (two deniers), -48 ± 21 (four); the members end with more customers than we hold without them.
- C1, the zone attack (`redteam-confirm1`): two dumpers -7.6% ± 6.7% at 300 ticks, **-15.7% ± 6.7% at 500**
  (and -24.8% ± 7.3% in the low-priced `investors19` field, dev9, 6/0; -19.7% ± 5.9% in `real20`, dev12, 6/0);
  predator -10.6% ± 8.2% at 300, -4.0% ± 10.2% at 500; one dumper -14.0% ± 12.9% at 300.

- **In the real field** (`real20` clones, 10 s rounds, `redteam-confirm4`, 8 whole games): two dumpers
  **-21.8% ± 4.3%** at 300 ticks (8/0) and **-31.5% ± 12.7%** at 500 (7/1, rank +6.5 ± 3.0: from 4th to 11th);
  three closers -11.8% ± 11.6% at 300 (7/1), -10.0% ± 25.1% at 500 (by worse stores: no one-store ending in 20
  auctions there, dev12).

**Explained / dev seeds:**
- A1, the one-store catastrophe: our last-slot rule (`EnhancedV2Agent._single_bid`), not the dumper. One store
  with no attacker in 7/74 sequential Sunday40 auctions (dev3, dev4, confirm2), and 3/6 whole games on `redteam-dev8`
  for `apex_predator`; a one-store game costs 54-73% of the score. Field-dependent: 0 of 72 auctions in `openai2`,
  `strong19`, `real20` and `arena20` on a generated map (dev6); it needs strong late bidders for the top stores. A late guard (last ~8 rounds: take a store
  that closes unbid) would remove most of it at no measurable cost (first-order estimate).
- DNQ paths exist: Default sequential 1/48 per coalition arm; Default ZONE_PARALLEL 1/12 with four deniers and 1/12
  with two closers (deniers meet our all-cash bid of 100,000 and win the tie).
- `enhanced_v4` ends with one store in 3/6 games with no attacker, 6/6 with three closers (`redteam-dev7`).
- Negative: walls in ZONE_PARALLEL (v3 and apex's planner), sniper, shill, raiders (`raid3` = its `copy3`
  control, identical games), blinker, four deniers on Sunday40.

**Tests** (after merging `apex-predator` 5352791): whole unit suite, 1,724 tests, two failures, neither in my
files: the known `test_opponents_opus.py::...[11-blind-parallel]`, and
`test_apex_pricing.py::test_with_the_plan_off_every_decision_is_the_one_of_enhanced_v3` (inherited from the
integration branch: my branch does not differ from it in `strategy/` or `config/`; with the supply module on by
default, `apex_predator` with the plan off is no longer `enhanced_v3`, so the test needs `switched_off()`).
My 62 tests pass; `ruff` is clean on my files (the six known findings elsewhere remain).

**Not done:** the base rates in other fields and maps (`resume3.sh`, never run); whole games on Default with the
sniper (dev10) and the supply trap against v4 (dev11), dropped at 06:05 for time; attacks on `openai2`, `strong19`,
the generated map; the other real-field cells (`real13`, `real17`, `real20b`, `realg20`, `realpar`) as background.

## Acceptance suite (for the integrated bot)

One command, a seed prefix, about 2,400 worker-seconds on this loaded machine (20 minutes with 2 workers):

    cd spicebot && PYTHONPATH=src:. /home/razvan/SpiceRush/spicebot/.venv/bin/python -m arena.hostile_acceptance \
        --seed <prefix> --focus '{"kind":"spicebot","strategy":"apex_predator"}' --workers 2

It sets the attackers' model (`REDTEAM_SHADOW`) to the focus's strategy and prints one line per attack, with
the games in which the focus ends with one store and with none (DNQ), and the paired change against the same
games without the attack (95% interval, worse / better), plus the attackers' own stores:

| cell | line-up, map, auction | what | games | measures |
|---|---|---|---|---|
| `second-slot` | `arena20`, Sunday40, sequential | no attacker (A1), one closer, three closers (A2) | 20 auctions | one store, DNQ, customers |
| `zone-arena` | `arena20`, Sunday40, sequential, 500 ticks | two dumpers, predator (C1) | 6 whole games | one store, DNQ, score |
| `zone-real` | `real20` (10 s rounds), Sunday40, sequential, 500 ticks | two dumpers, predator (R) | 8 whole games | one store, DNQ, score |
| `deniers-seq` | `arena20`, Default, sequential | two deniers (A3) | 24 auctions | one store, DNQ, customers |
| `deniers-par` | `arena20`, Default, ZONE_PARALLEL | four deniers (A3) | 16 auctions | one store, DNQ, customers |

`--scale` multiplies every cell's games, `--cells` picks cells, `--shadow` overrides the attackers' model
(the model is the strategy as shipped: a spec's `set` or `modules` are not modelled, and the header says so).
The same prefix gives the same games, so two bots run with one prefix compare line by line. Lines of cells
that play the auction alone report customers (a customer is worth about 4,700 credits of score over 500
ticks), the others the final score. Code: `arena/hostile_acceptance.py`; test in `tests/unit/test_opponents_hostile.py`.
**Reference run on the current `apex_predator`** (merged defaults at 3080a34, seed `redteam-accept-ref1`,
1,245 s with 2 workers = about 41 worker-minutes on this loaded machine; `--scale 0.8` brings it near 33;
`docs/apex/redteam_runs/acceptance_ref1_apex.txt`):

    second-slot  no attacker  n= 20  one store  2/20  DNQ  0/20   (369 customers)
    second-slot  closer x1    n= 20  one store  3/20  DNQ  0/20   customers   -41.8 ±  42.7 ( -9.0% ±  9.1%)  worse/better 8/7
    second-slot  closer x3    n= 20  one store  5/20  DNQ  0/20   customers   -63.7 ±  43.4 (-11.1% ± 16.8%)  worse/better 14/6
    zone-arena   no attacker  n=  6  one store  0/6   DNQ  0/6    (score 2,065,164)
    zone-arena   2 dumpers    n=  6  one store  0/6   DNQ  0/6    score  -11.9% ±  7.9%  worse/better 6/0
    zone-arena   predator     n=  6  one store  0/6   DNQ  0/6    score   -6.2% ±  9.7%  worse/better 4/2
    zone-real    no attacker  n=  8  one store  0/8   DNQ  0/8    (score 2,385,853)
    zone-real    2 dumpers    n=  8  one store  0/8   DNQ  0/8    score  -24.8% ±  9.3%  worse/better 8/0
    zone-real    predator     n=  8  one store  0/8   DNQ  0/8    score  -11.2% ± 11.0%  worse/better 6/2
    deniers-seq  no attacker  n= 24  one store 13/24  DNQ  0/24   (180 customers)
    deniers-seq  2 deniers    n= 24  one store 20/24  DNQ  0/24   customers   -37.1 ±  34.7 ( -5.7% ± 24.0%)  worse/better 16/6
    deniers-par  no attacker  n= 16  one store 13/16  DNQ  0/16   (158 customers)
    deniers-par  4 deniers    n= 16  one store 11/16  DNQ  4/16   customers   -79.5 ±  33.9 (-46.1% ± 19.2%)  worse/better 13/1

**The integrated defaults end with no store in 4 of 16 Default ZONE_PARALLEL auctions against four deniers**
(`enhanced_v3`: 1 of 12, A3). In all four the planner's sealed bids stay far under the prices paid (12-20
thousand on stores sold for 30-84 thousand), the few rounds it would have won (33,712; 84,020; 87,870) go to a
denier for one credit more, and at the end the at-risk bid, 95,118, exactly ties a SpiceBot copy of the line-up
and loses on arrival, and 98,000 is tied or topped by 98,001. This is the most urgent item for the auction and
parallel modules: the all-cash bid at DNQ risk, a tie spread, and a planner that does not reach the last batch
without a store on a scarce map. When the integrated bot is run with the same prefix, every line compares
game for game with this one.

## Findings, ranked (resumed session)


| # | rank | weakness | worst damage measured (95% interval) | seed | decision in our code | module |
|---|---|---|---|---|---|---|
| A1 | (a) one store | last slot passes stores that close unbid and loses its late bids | one store in 7/74 auctions with no attacker (9.5%, 4.7-18.3%; dev3 2/30, dev4 4/20, confirm2 1/24); a one-store game -54% to -73% of score | dev3, dev4, confirm2 | `EnhancedV2Agent._single_bid`, `_ceiling` (free == 1) | auction |
| A2 | (a) one store, (b) exploiter | `hostile_closer`: tops every bid for our second store | one store 1/24 -> 8/24 with 3 closers, customers -130 ± 55; whole games: one closer **-16.2% ± 15.5%** (rank +4.5), three **-24.9% ± 18.5%** (rank +6.0); a closer gains +402k over the seat it takes; in `real20` three closers -11.8% ± 11.6% (confirm4) | **confirm2, confirm4** | same as A1, plus bids that are a function of public data | auction |
| A3 | (a) DNQ / one store, exploiter | deniers take our rounds by one credit; copies of our bot tie our at-risk bid, which keeps a reserve | Default sequential, 2 deniers: one store 19/32 -> 30/32, customers **-51 ± 19**; members hold more customers than we do; DNQ 1 in 48 per arm (2%, 0.4-11%); Default ZONE_PARALLEL: DNQ 1/12 with 4 deniers (customers -59 ± 36), 1/12 with 2 closers; **`apex_predator`: DNQ 4/16 with 4 deniers** (acceptance reference) | **confirm3** (DNQ: dev4, accept-ref1) | bids that are a function of public data; `AdaptiveAgent._first_store_bid` (reserve, `at_the_top` timing); no tie spread in v2/v3 | auction |
| C1 | (c) griefer | a rival next door selling at cost | in `real20` two dumpers **-31.5% ± 12.7%** at 500 ticks, **-21.8% ± 4.3%** at 300 (confirm4); in `investors19` **-24.8% ± 7.3%** (6/0, dev9); in `arena20` two dumpers **-15.7% ± 6.7%** at 500 ticks, -7.6% ± 6.7% at 300; one dumper -14.0% ± 12.9% (300); predator -10.6% ± 8.2% (300), -4.0% ± 10.2% (500) | **confirm1, confirm4** | `AdaptiveAgent._best_for_rating`, `_learn_rival_prices` | pricing |
| V4 | (a) one store | `enhanced_v4` (not our base) loses its second store with no attacker | one store 3/6 with no attacker, 6/6 with 3 closers; rank 10.2 / 14.5 | dev7 only | `shade_to_market` in `strategy/enhanced_v4.py` | (team's v4) |
| V4b | (c) supply trap | one blinker destroys `enhanced_v4` (not our base): 212 queued cancels a game | **-95.1% ± 2.8%** (6/0), rank 4.3 -> 15.0 | dev11 only | `BaselineAgent` queue patience + v4/gemini supplier choice | (team's v4); `apex_predator`: +1.8% ± 12.6%, robust |
| A5 | (a) DNQ / one store | ZONE_PARALLEL, generated map: coalitions; walls make us wait to the end | 4 deniers: one store 10/12, customers **-167 ± 67**; 4 flooders: **DNQ 1/12** (24 stores unsold) | dev16 only | `EnhancedV2Agent._choose_in_batch` keeps the slot for later | parallel |
| A4 | (a) searched, negative | walls of bids in ZONE_PARALLEL | Sunday40: one store 3/16 with one flooder, customers -17 ± 84; Default: +2 ± 39 (one), -24 ± 37 (four): no effect measured on those maps (but see A5) | dev4 | `_choose_in_batch` never bids under a bid in view | parallel |

**Hand-over by module** (details and measurements in each finding):

| module | defence | against |
|---|---|---|
| auction | a last-slot guard: in the last rounds (about the last fifth on Sunday40), or once richer rivals with a free slot outnumber the good stores left, take a store that is about to close with no bid in view | A1, A2 |
| auction | in rounds where a DNQ is possible, bid all the cash, sent as the round opens; a team-name spread of a few credits on every bid (copies of one bot tie); a private random part of each bid so that "ours plus one" is not a sure win | A3, A2 |
| auction / parallel | on a scarce map, start the at-risk logic before the last batch: the deniers' DNQ comes from reaching the end with no store | A3 (par) |
| pricing | read the zone average without the sellers at or under a plausible unit cost; weigh the rating lost per tick against the margin lost by following; the dumper and predator are frozen fixtures | C1 |
| parallel | the last-slot guard in the parallel auction too: in the late batches, bid for a store nobody has bid on rather than keep the slot for the best still to come (24 stores went unsold in the walls' DNQ); walls alone cost nothing measurable on Sunday40 and Default | A5, A4 |

### A1. One store: the last-slot gamble (auction, sequential) — rank (a)

**What happens.** In the two one-store games of dev2a (one dumper, Sunday40, sequential, seed
`redteam-dev2`, games 1 and 2) the focus bought a single-zone store in round 8 or 9 (127 customers,
23,045 and 25,113) and then lost every bid it placed for a second store (10 of 11, and 7 of 8),
while it held 74,887-76,955 credits and a free slot. Five or six stores of 106-134 customers closed
in the same auctions with no bid at all (NO_BIDS), and the focus never bid for one. Its last bid in
game 1 was an exact tie with the dumper (51,168 both, round 40): the dumper's auction is a private
copy of the same strategy, so the two compute the same number from the same public data, and the
order of arrival decided. In game 2 the dumper bid 73,000 against our 68,887 in the last round: it
had paid less for its first store, so it had more left. The base games with the same seeds show
the same path: the focus passes every free store and wins its second store in one of the last
rounds, by a margin that depends on what one or two rivals happen to bid (in base game 1 it won
round 36 at 70,955 because opus-alpha bid 64,751 there; with the dumper in the field opus-alpha
bid 76,956, our cash plus one, a candidate its own bid search always includes).
Damage of those two games: score -73% and -54% against the same seed without the dumper (rank 2
-> 17 and 4 -> 15).

Trace: `PYTHONPATH=src:. $PY experiments/redteam/trace_auction.py hostile_zone19 sunday40 seq 300 redteam-dev2 1`
(and `arena20 ... 1` for the base game).

**The decision that fails.** `EnhancedV2Agent._single_bid` (`strategy/enhanced_v2.py`):

    fallback = future[free] if len(future) > free else 0.0
    if value >= self.cfg.similar * fallback or len(future) < free:   # bid
    elif free > 1 and self.cfg.bargain_share > 0 and ...:            # bargain: never for the last slot
    else: return None

With one free slot a store gets a bid only if it adds at least 0.85 (`prize_similar`) of the
second-best store still to come, and the bargain path (a good store about to close unbid, taken for
4% of the cash) is closed to the last slot by `free > 1`. `_ceiling` then shades the last-slot bid
to 60% of what can be spent while four or more stores as good are still to come (`prize_patient_share`,
`prize_plenty`). The rule assumes that passing costs nothing because one of the best stores to come
will be ours. It never asks how likely that is: how many rivals with a free slot hold more cash than
we do, how many of our last-slot bids have already been beaten, what such stores have sold for.
There is no protection of the second slot like `_first_store_at_risk` for the first.
`apex_predator` inherits it unchanged: `auction_lookahead = false` by default, so the sequential
bid is `enhanced_v3`'s.

**Suggested fix (auction module).** A last-slot guard, the counterpart of the first-store
protection: with one slot free, (1) count as "still to come" only the stores we can expect to win
(the evidence of this auction: our lost last-slot bids, the prices paid for stores as good against
our ceiling, the rivals with a free slot and more cash than our ceiling); (2) when that count falls
to the number of richer rivals with a free slot, or a store as good as the median left is about to
close with no bid in view, take it (the bargain path, open to the last slot, at the min bid when
nothing is in view). Cash kept is worth its face value only (auction report: a credit is worth
about 1 from 30,000 up) while a second store is worth 100+ customers x 4,400-5,000 credits.

How late the guard should act, first-order estimate from the dev4 auctions (counterfactual: the focus
takes the first store that closes with no bid while it holds one store and at most R rounds are left,
instead of the second store it actually bought later; ignores what that changes for the other teams;
customers of the store taken = its zones' population shared among all their stores, a lower bound):

| R (rounds left) | arena20: one store | customers vs actual | 3 closers: one store | customers vs actual |
|---|---|---|---|---|
| 40 (any time) | 4 -> 0 of 20 | -86 ± 49 | 9 -> 0 | -33 ± 59 |
| 20 | 4 -> 0 | -57 ± 50 | 9 -> 0 | -25 ± 60 |
| 12 | 4 -> 0 | -30 ± 45 | 9 -> 0 | +22 ± 48 |
| 8 | 4 -> 1 | +2 ± 30 | 9 -> 2 | +13 ± 42 |
| 4 | 4 -> 3 | -2 ± 20 | 9 -> 9 | 0 |

An early guard gives away the good second stores we do win; a late one (the last fifth of the rounds
here) removes most one-store endings at no measurable cost. A rule tied to the evidence of the auction
(rivals richer than our last-slot ceiling, our lost last-slot bids) should do better than a fixed R:
for the auction module to design and measure.

**Measured rate** (`--auction-only`, Sunday40 sequential, `redteam-dev3`, 30 auctions per arm;
`docs/apex/redteam_runs/dev3_auction_sunday_seq.txt`):

    $PY -m arena.hostile_probe --auction-only --base arena20 --hostile hostile_plain19,hostile_zone19 \
        --map sunday40 --auction seq --ticks 300 --games 30 --workers 2 --seed redteam-dev3

| line-up | one store | 95% interval | customers | paired customers vs arena20 |
|---|---|---|---|---|
| arena20 (no attacker) | 2/30 | 1.8-21.3% | 354 ± 28 | |
| hostile_plain19 (control) | 4/30 | 5.3-29.7% | 340 ± 36 | -14 ± 39 (fewer stores 3, more 1) |
| hostile_zone19 (dumper) | 1/30 | 0.6-16.7% | 348 ± 24 | -6 ± 25 (0 / 1) |

**The rate depends on the field** (auction only, no attacker, seed `redteam-dev6`, `resume3.sh`;
`dev6_base_*.txt`): one store in 0/20 auctions with `openai2`, 0/20 with `strong19` (Sunday40), 0/20 with
`arena20` on a generated map, 0/12 with the real-field clones `real20` (Sunday40, 10 s rounds). The hazard
needs a field where several strong rivals bid late for the top stores we wait for, as in `arena20`
(the Opus bots and two copies of our own strategy took 10 of our 39 lost last-slot bids). The closer of A2
builds that field on purpose.

So the dumper does not cause it; the two one-store games of dev2a were this base hazard (2 of 6 by
chance at a rate near 7%). Expected cost: about 7% x 60% = 4% of the expected score on this cell, all
of it in a tail where the focus finishes 15th to 17th.

### A2. The same hazard on purpose: a coalition against the second slot (`hostile_closer`) — rank (a)

`HostileCloser` (coalition, `sim/opponents/hostile.py`): members keep their slots and budget until the
target owns a store; from then on, whenever the target is about to bid (the shadow model gives the
amount from public data), the poorest member that can pay bids one credit more. Where the field
outbids the target anyway the member pays nothing (first price). A member without a store takes a store
that closes with nothing in view for 2% of the budget, so none ends storeless.

Auction only, Sunday40 sequential, 20 auctions per arm, seed `redteam-dev4`
(`docs/apex/redteam_runs/dev4_closer_sunday_seq.txt`; closer version before the free-store rule:
4 of 140 member seats ended storeless, fixed in 4547874):

    $PY -m arena.hostile_probe --auction-only --base arena20 \
        --hostile hostile_closer19,hostile_closer2_19,hostile_closer3_19 \
        --map sunday40 --auction seq --ticks 300 --games 20 --workers 2 --seed redteam-dev4

| line-up | focus with one store | 95% interval | paired customers | fewer / more stores than without |
|---|---|---|---|---|
| arena20 | 4/20 | 8.1-41.6% | (338 ± 46) | |
| 1 closer | 7/20 | 18.1-56.7% | -24 ± 49 | 3 / 0 |
| 2 closers | 7/20 | 18.1-56.7% | -42 ± 56 | 3 / 0 |
| 3 closers | 9/20 | 25.8-65.8% | -62 ± 53 | 5 / 0 |

In the one-store auctions the focus passed 5.6-6.9 stores that closed with no bid (115-117 customers
each) while it held one store, and lost 5.4-6.6 bids with one store. What the members pay: they end with
1.05-1.45 stores and 231-312 customers for 62-80 thousand; the first member topped 4.2-4.7 of our
bids per auction (paying only for those it won). Base rate on this seed: 4/20, so 6 of 50 base auctions
pooled with dev3 (12%, 5.6-23.8%).
**Confirmed** on `redteam-confirm2` with the corrected closer, 24 auctions per arm
(`docs/apex/redteam_runs/confirm2_closer_sunday_seq_v3.txt`):

    $PY -m arena.hostile_probe --auction-only --base arena20 --hostile hostile_closer19,hostile_closer3_19 \
        --map sunday40 --auction seq --ticks 300 --games 24 --workers 2 --seed redteam-confirm2

| line-up | focus with one store | 95% interval | paired customers | fewer / more | each member |
|---|---|---|---|---|---|
| arena20 | 1/24 | 0.7-20.2% | (385 ± 32) | | |
| 1 closer | 5/24 | 9.2-40.5% | **-72 ± 55** | 5 / 1 | 1.96 stores, 367 customers for 74,415 |
| 3 closers | 8/24 | 18.0-53.3% | **-130 ± 55** | 7 / 0 | 1.92-2.00 stores, 352-387 customers for 77-81 thousand |

The members lose nothing at the auction: each ends with about the customers our bot holds when nobody
attacks it (385). One closer ends with more customers than we do in the same games (367 against 313):
it is an exploiter, not a griefer.

Whole games, same confirm seed, 300 ticks, 8 per arm (`confirm2_closer_sunday_seq_300_v3.txt`):

    $PY -m arena.hostile_probe --base arena20 --hostile hostile_closer19,hostile_closer3_19 \
        --map sunday40 --auction seq --ticks 300 --games 8 --workers 2 --seed redteam-confirm2

| line-up | our rank | our score, paired | worse / better | we end with one store | the closer(s) |
|---|---|---|---|---|---|
| arena20 | 3.50 ± 1.48 | 1,165,378 | | 0/8 | (`supply_baron` in the seat: 17.4, 407,899) |
| 1 closer | **+4.50 ± 3.80** | **-16.2% ± 15.5%** | 5 / 3 | 1/8 | 11.9, 809,443; above us in 2 of 8; against the rival whose seat it took: place -5.5 ± 2.6, score +401,544 ± 134,858 |
| 3 closers | **+6.00 ± 3.05** | **-24.9% ± 18.5%** | 7 / 1 | 2/8 | 11.8, 754,969 each; above us in 29% of seats; place -4.9 ± 2.1 against the seats they took |

They do this with the arena challengers' shop (their rating falls to 2.4-2.5): a closer with a good shop
would finish higher. Exploiter, ranked (b) as well as (a).

### A3. DNQ on the Default map: deniers in the middle, copies of our bot at the end — rank (a)

The first DNQ found. Default map (24 stores for 20 teams), sequential, auction only, 16 auctions per arm,
seed `redteam-dev4` (`docs/apex/redteam_runs/dev4_default_seq.txt`):

    $PY -m arena.hostile_probe --auction-only --base arena20 \
        --hostile hostile_coalition2_19,hostile_coalition19,hostile_closer2_19,hostile_shill19,hostile_auction19 \
        --map default --auction seq --ticks 300 --games 16 --workers 2 --seed redteam-dev4

| line-up | DNQ | one store | paired customers | fewer / more stores |
|---|---|---|---|---|
| arena20 | 0/16 | 6/16 | (182 ± 28) | |
| 2 deniers (`hostile_coalition2_19`) | **1/16** (1.1-28.3%) | 11/16 | -36 ± 44 | 8 / 2 |
| 4 deniers (`hostile_coalition19`) | **1/16** (1.1-28.3%) | 14/16 | -68 ± 33 | 9 / 0 |
| 2 closers | 0/16 | 14/16 | -52 ± 37 | 8 / 0 |
| shill | 0/16 | 6/16 | +8 ± 34 | 2 / 2 |
| sniper | 0/16 | 11/16 | -20 ± 45 | 6 / 1 |

The two DNQs are the same game (index 12) in both coalition arms. The focus bid in all 24 rounds and won
none: in rounds 1-14 the field paid 66-96 thousand, far above our bids; in rounds 15, 18, 20, 21 a denier
bid ours plus one (39,078 against 39,077, and so on: in the game without deniers we won round 15 at that
same 39,077, and round 19); in rounds 22 and 23 our first-store-at-risk bid, 95,118, was **exactly
the bid of the two SpiceBot copies of the line-up** (same strategy, same untouched cash, so the same
number, sent as the round opens) and arrival order gave both rounds to them; in round 24 we bid
98,000 and gpt6_atlas_v2 bid 98,001. What it cost the deniers: they end with 1.6-1.9 stores each and
paid ordinary prices (39-44 thousand for the four stores they took from us).

**Decisions that fail.** (1) Every bid we place at the final call is a function of public data
(`AdaptiveAgent._first_store_bid`, `EnhancedV2Agent._single_bid`), so a rival that models it tops it by
one credit; nothing in our bid is unknown to a rival. (2) At the very end of a scarce auction the
at-risk bid keeps a last-resort reserve (`_first_store_bid`: `spendable = balance - ...reserve...`), so it
is not the most anyone can pay (100,000 at the start): a rival with untouched cash tops it, and every
copy of our strategy with the same cash bids the same amount at the same moment (`at_the_top`: "among
equal bids the earliest wins: it goes out as soon as the round opens"). A tie-break spread exists
elsewhere in the code (`tie_spread`: 1 to n credits fixed by the team name, in `strategy/enhanced.py` and
`strategy/gemini_carbon.py`, 17 there, so `enhanced_v4` has it) but not in `enhanced_v2`/`enhanced_v3`, so
`apex_predator` has none.

**Suggested fix (auction module).** In the rounds where a DNQ is possible (`_last_rounds`), bid all
the cash, not cash less the reserve: a store with no working capital ranks above any DNQ, and only an
equal bid placed earlier can then beat ours. Turn on a team-name spread of a few credits on every bid
(copies of one bot in the field are realistic: Diana 1-3 in the practice matches, and our own team may
enter several bots). Against one-credit snipes in mid-auction: a private random part of the bid
(say 0-5% of it) makes "ours plus one" fail as often as it is below the drawn part, at that expected cost.

**Confirmation**, 32 auctions per arm, `redteam-confirm3` (`docs/apex/redteam_runs/confirm3_default_seq_v3.txt`):

    $PY -m arena.hostile_probe --auction-only --base arena20 --hostile hostile_coalition2_19,hostile_coalition19 \
        --map default --auction seq --ticks 300 --games 32 --workers 2 --seed redteam-confirm3

| line-up | DNQ | one store | paired customers | fewer / more | each member |
|---|---|---|---|---|---|
| arena20 | 0/32 | 19/32 (42-75%) | (172 ± 19) | | |
| 2 deniers | 0/32 | **30/32** (80-98%) | **-51 ± 19** | 12 / 1 | 1.5-1.8 stores, 169-198 customers |
| 4 deniers | 0/32 | **30/32** | **-48 ± 21** | 13 / 2 | 1.5-1.9 stores, 168-205 customers |

**Default map, ZONE_PARALLEL** (12 auctions per arm, `redteam-dev4`, `dev4b_default_par_v3.txt`): DNQ
**1/12 with four deniers** (customers -59 ± 36: 89 against 148) and **1/12 with two closers** (-26 ± 44);
walls: +2 ± 39 (one flooder), -24 ± 37 (four). Base: one store in 12/12, no DNQ. In the deniers' DNQ
(game 5) we bid 13-21 thousand through the auction against prices of 18-96 thousand; in the last batch a
denier topped our 98,000 by one credit, and two others **met our all-cash bids of 100,000 with 100,000**
(the denier's `all_in` move) and won both ties on arrival. In the closers' DNQ (game 10) a closer topped our
98,000 by one credit in the last batch and our last bid did not stand. Here the members pay for it: they
end with 0.75-1.42 stores each, some without one. So bidding all the cash at the end is not enough: a rival
with untouched cash can meet it. The defence has to keep us from reaching the last batch without a store
on a scarce map (at-risk logic that engages earlier, when the stores left are still contested by few).

The DNQ did not recur in the sequential confirmation: 1 in 48 auctions per coalition arm over both seeds (about 2%, interval 0.4-11%);
the path exists (one complete trace above) but is rare. What is confirmed is the loss of the second store
where stores are scarce: two deniers take 30% of our customers, and each member ends with more customers
than we hold even without attackers. On this map the coalition is an exploiter, not a sacrifice.

### A4. ZONE_PARALLEL: walls of bids (`hostile_flooder`) — weak on Sunday40

`HostileFlooder`: when the target is about to bid in a batch (the shadow says so as the batch opens), it
finds by bisection the lowest bid that, shown on every store of the batch, leaves the target nothing
to bid (our bot never bids at or under a bid in view: `EnhancedV2Agent._choose_in_batch`,
`ParallelMixin._choose_bid`), and places that wall early, one store per cooldown window; it pays for
the top store (two if the wall is under half its cash). Members of a coalition take turns.

Sunday40, ZONE_PARALLEL, auction only, 16 auctions per arm, `redteam-dev4`
(`docs/apex/redteam_runs/dev4_sunday_par.txt`):

| line-up | DNQ | one store | paired customers | fewer / more | attackers |
|---|---|---|---|---|---|
| arena20 | 0 | 0/16 | (414 ± 29) | | |
| 1 flooder | 0 | 3/16 | -17 ± 84 | 3 / 0 | 1.8 walls a game over 5.6 stores; it pays 86,636 for 1.75 stores (210 customers) |
| 4 flooders | 0 | 1/16 | +1 ± 42 | 1 / 0 | 1.0-2.1 walls each; 1.0-1.1 stores, 126-274 customers |
| 2 closers | 0 | 2/16 | -41 ± 63 | 2 / 0 | |
| 1 dumper | 0 | 0/16 | -18 ± 51 | 0 / 0 | |

With 13 batches our bot loses one or two to walls and buys in the next; we did not pay more afterwards
(85,657 base, 77,621 with a flooder), so the unpaid wall bids that the simulator publishes as closing bids
did not push our later bids up measurably. The wall costs the flooder most of its budget for one store.
Default map (8 batches, scarce): no effect either (+2 ± 39 with one flooder, -24 ± 37 with four, 12 auctions; the flooder pays 72,915 for one store of 110 customers). Walls are a negative result.
Against `apex_predator`'s parallel planner (`parallel_plan` on; Default ZONE_PARALLEL, 10 auctions,
`redteam-dev8`, `REDTEAM_SHADOW=apex_predator`, `dev8_apex_flood_default_par.txt`): base 162 ± 34 customers,
one store 8/10; one flooder -13 ± 41; four flooders **+35 ± 35** (more stores in 6 auctions, fewer in none:
each flooder ends with one store and leaves room on a scarce map). No DNQ.

### A5. ZONE_PARALLEL on a generated map: the coalitions, and a DNQ from walls (dev, after the checkpoint)

`arena20`, generated map, ZONE_PARALLEL, auction only, 12 per arm, `redteam-dev16` (`dev16_generated_par.txt`;
`--base arena20 --hostile hostile_flood19,hostile_flood4_19,hostile_coalition19,hostile_closer2_19 --map generated
--auction par --games 12`):

| line-up | DNQ | one store | paired customers | fewer / more |
|---|---|---|---|---|
| arena20 | 0/12 | 1/12 | (339 ± 58) | |
| 1 flooder | 0/12 | 4/12 | +27 ± 80 | 3 / 0 |
| 4 flooders | **1/12** | 5/12 | -58 ± 109 | 5 / 0 |
| 4 deniers | 0/12 | **10/12** | **-167 ± 67** | 9 / 0 |
| 2 closers | 0/12 | 7/12 | -91 ± 90 | 6 / 0 |

The DNQ (four flooders, game 1): the focus placed 3 bids in the whole auction, all in the last batch, and lost
them to the SpiceBot copies of the line-up (575 against their 575, an exact tie, 43,179 against 87,073, 4,320
against 5,184), while **24 stores went unsold**: the flooders had walled 21 stores in 6 batches, and in the
others our bot kept its slots for "the best still to come" (`EnhancedV2Agent._choose_in_batch`: a slot is
kept unless the store is about as good as the best of the later batches). The same fault as A1, in the
parallel auction: passing stores that end unsold. The format where `enhanced_v3` is weakest anyway (the
baseline league places it 8.67th) is where the coalitions take most.

### C1. The zone attack: a rival next door that sells at cost (`hostile_dumper`, `hostile_predator`) — rank (c), confirmed

Sunday40, sequential, whole games, 8 per arm, **confirm seed `redteam-confirm1`**, paired against the same
games without the attacker; the plain control takes the same seat with no hostile move
(`docs/apex/redteam_runs/confirm1_zone_sunday_seq_300_v3.txt`):

    $PY -m arena.hostile_probe --base arena20 \
        --hostile hostile_plain19,hostile_zone19,hostile_zone2_19,hostile_predator19 \
        --map sunday40 --auction seq --ticks 300 --games 8 --workers 2 --seed redteam-confirm1

| 300 ticks | our rank | our score, paired | worse / better | our rating t100 / t300 | our price / zone's | profit per customer | attacker's own place, score |
|---|---|---|---|---|---|---|---|
| arena20 | 3.50 ± 2.34 | 1,176,939 | | 3.36 / 4.02 | 38.7 / 38.1 | 2,874 | (`supply_baron` in that seat: 16.4, 434,598) |
| plain control | +1.00 ± 1.17 | -3.0% ± 7.7% | 4 / 4 | 3.41 / 4.16 | 38.9 / 38.5 | 3,022 | 10.4, 863,811 |
| 1 dumper | +2.38 ± 2.54 | **-14.0% ± 12.9%** | 5 / 3 | 3.14 / **2.53** | 37.7 / **34.5** | 2,513 | 16.4, 470,667 |
| 2 dumpers | +1.50 ± 1.48 | **-7.6% ± 6.7%** | 6 / 2 | 3.26 / 3.11 | 38.3 / 36.0 | 2,732 | (one store in 1 of 8) |
| predator | +2.25 ± 1.21 | **-10.6% ± 8.2%** | 7 / 1 | 3.22 / 3.53 | 38.2 / 36.5 | 2,792 | 15.5, 603,399 |

500 ticks, same seed and command with `--ticks 500` (`confirm1_zone_sunday_seq_500_v3.txt`; the single
dumper was left out to save time):

| 500 ticks | our rank | our score, paired | worse / better | our rating t300 / t500 | our price / zone's | profit per customer | attacker's own place, score |
|---|---|---|---|---|---|---|---|
| arena20 | 3.62 ± 1.81 | 1,968,599 | | 4.37 / 4.88 | 36.9 / 37.1 | 5,198 | (`supply_baron`: 19.1, 266,968, DNQ in 5 of 8) |
| plain control | +0.50 ± 4.16 | -0.1% ± 17.9% | 2 / 6 | 4.43 / 4.93 | 37.4 / 37.8 | 5,358 | 13.3, 1,165,631 (we had one store in 1 of 8: A1) |
| 2 dumpers | +3.62 ± 1.65 | **-15.7% ± 6.7%** | 7 / 1 | 3.70 / **2.89** | 35.4 / **33.5** | 4,382 | |
| predator | +1.38 ± 2.25 | -4.0% ± 10.2% | 5 / 3 | 4.06 / 4.71 | 36.6 / 36.4 | 5,014 | 15.4, 908,676 |

The dev measurement (dev2a: two dumpers -8.3% ± 6.4%, predator -10.1% ± 4.7%) holds on the confirm seed
at 300 ticks. Over 500 ticks the damage of two dumpers doubles (our rating keeps falling: 3.70 at tick 300,
2.89 at 500), while the predator's fades (it harvests from rating 4.7 and lets the zone price recover).
Mechanism: we keep our price (37.7-38.3) while the zone's sales-weighted price falls to 34.5-36.5, so the
rating term `0.05 x (zoneAvg - price) / zoneAvg` is negative every tick and our rating, which rises to
4.0 without the attacker, falls to 2.5 by tick 300 next to one dumper. The attackers lose nothing
against the weak rival whose seat they take (the dumper places as `supply_baron` does; the predator better).

**In a field of legitimate strong rivals that price low** (`investors19`, practice game 20; Sunday40,
sequential, 300 ticks, 6 games, dev seed `redteam-dev9`, `dev9_investors_sunday_seq_300_v3.txt`):

| line-up | our rank | our score, paired | worse / better | our rating t100 / t300 | one store |
|---|---|---|---|---|---|
| investors19 | 2.33 ± 1.20 | 1,677,028 | | 2.85 / 2.58 | 0/6 |
| plain control | +0.50 ± 0.67 | +0.6% ± 12.0% | 3 / 3 | 2.81 / 2.44 | 0/6 |
| 2 dumpers | +1.33 ± 1.20 | **-24.8% ± 7.3%** | **6 / 0** | 2.62 / **1.27** | 0/6 |
| predator | +0.50 ± 1.94 | -8.0% ± 23.3% | 4 / 2 | 2.67 / 2.23 | 0/6 |
| 3 closers | +1.67 ± 2.80 | -7.9% ± 30.9% | 3 / 3 | 3.01 / 2.77 | 2/6 |

Here our rating falls even without an attacker (we sell at 37.6 in zones at 31.3), and two dumpers take a
quarter of our score: the zone attack is worst where the field already prices low, which is what the real
practice matches look like (27-30 in mid-game).

**In the other arena fields** (Sunday40, sequential, 300 ticks, 6 whole games per arm, `redteam-dev15`,
`dev15_openai_sunday_seq_300.txt`, `dev15_strong_sunday_seq_300.txt`):

| field | our rank without | plain control | 2 dumpers | predator | 3 closers |
|---|---|---|---|---|---|
| `openai2` | 1.50 ± 0.67 (first in 4 of 6) | +1.8% ± 5.1% | -0.3% ± 9.7% | -0.6% ± 4.7% | -6.5% ± 25.7% (one store 1/6, 13th) |
| `strong19` | 1.67 ± 0.83 (first in 4 of 6) | +3.9% ± 7.0% | **-22.9% ± 4.0%** (6 / 0), no win left | -4.8% ± 5.3% | -13.9% ± 13.6% (5 / 1; one store 1/6) |

In `openai2` no attack is measurable (we win 4 of 6 games either way; why the dumpers do nothing there was
not looked into); in `strong19` two dumpers cost us a fifth of the score.

**On a generated map** (`arena20`, sequential, 300 ticks, 6 whole games per arm, `redteam-dev16`,
`dev16_generated_seq_300.txt`): the plain control itself costs -12.8% ± 10.8% (5 / 1), and no attack separates
from it: two dumpers -14.3% ± 20.1%, predator -11.8% ± 10.4%, two deniers -16.1% ± 19.0%, three closers
-16.6% ± 28.1% with **one store in 3 of 6** (no attacker: 0 of 20 auctions on this map, dev6). The closer
makes the last-slot hazard appear on a map where it does not occur by itself.

**The decision that fails.** `AdaptiveAgent._best_for_rating` (`strategy/adaptive.py`, inherited by
`enhanced_v3` and `apex_predator`, whose `pricing_plan` and `pricing_exact_reading` are off by default)
chooses the price between the cost floor and the profit price that maximises profit now plus `value x`
the rating change, against ONE learned rival price per store (`_learn_rival_prices`). Next to a seller at
cost every price above the dumper's loses rating, so the rule settles near the profit price and pays the
rating every tick; it neither follows (margin) nor recognises that the low price is one seller's, who
serves only part of the zone.

**Suggested fix (pricing module; the pricing agent is on it).** Read the zone average without the sellers
at or below a plausible unit cost (the pricing report's exact reading gives a fully served one-zone rival's
price); compare the rating loss per tick (at most 0.05 x the gap) with the margin lost by following; and
where a dumper shares only one of our store's zones, weigh that zone's share of our customers. The
fixtures below are frozen for that work.

### R. Attackers in the real field (`real20`: clones of practice game 12, 10 s rounds) — confirmed

One to three hostile seats replace the last four teams of game 12 (`WEAK["real20"]`); line-ups
`hostile_<attack>_real20`; played with `--param auctionRoundDurationSeconds=10`. Seed `redteam-dev12`.

Auction only, 20 per arm (`dev12_real20_auction.txt`): no one-store ending in any arm (0/20), but worse stores:
one closer -33 ± 47 customers, three closers **-78 ± 55** (each closer: 2 stores, 401-442 customers against our
484 base), two deniers **-69 ± 57**.

Whole games, Sunday40, 300 ticks, 6 per arm (`dev12_real20_zone_300.txt`):

    $PY -m arena.hostile_probe --base real20 \
        --hostile hostile_plain_real20,hostile_zone2_real20,hostile_predator_real20,hostile_closer3_real20 \
        --param auctionRoundDurationSeconds=10 --map sunday40 --auction seq --ticks 300 --games 6 --workers 2 --seed redteam-dev12

| line-up | our rank | our score, paired | worse / better | our rating t100 / t300 | our price / zone's | attackers |
|---|---|---|---|---|---|---|
| real20 | 5.67 ± 2.13 | 1,175,900 | | 2.95 / 2.86 | 37.0 / 32.8 | |
| plain control | -0.50 ± 1.31 | +0.9% ± 7.4% | 3 / 3 | 2.90 / 2.77 | 36.9 / 33.1 | 13.5, 729,564 |
| 2 dumpers | **+2.33 ± 1.40** | **-19.7% ± 5.9%** | **6 / 0** | 2.75 / **1.55** | 35.5 / **29.2** | 17.0, 401,140 each |
| predator | +0.50 ± 1.73 | -8.1% ± 6.3% | 5 / 1 | 2.81 / 2.54 | 36.3 / 32.0 | 12.2, 784,176 |
| 3 closers | +3.17 ± 4.37 | **-16.5% ± 13.2%** | 5 / 1 | 2.99 / 2.99 | | 11.2, 897,362 each; above us in 33% of seats |

**Confirmed** on `redteam-confirm4`, 8 whole games per arm (`confirm4_real20_300.txt`, `confirm4_real20_500.txt`;
same command with `--seed redteam-confirm4 --games 8`, arms plain, zone2, closer3):

| line-up | 300 ticks: rank, score, worse / better | 500 ticks: rank, score, worse / better | our rating t500 |
|---|---|---|---|
| real20 | 5.88 ± 2.33, 1,164,875 | 4.12 ± 1.41, 2,108,274 | 4.03 |
| plain control | -0.50 ± 2.31, +3.6% ± 8.2%, 2 / 6 | +2.00 ± 2.10, -7.7% ± 13.3%, 6 / 2 | 4.09 |
| 2 dumpers | **+2.38 ± 2.31, -21.8% ± 4.3%, 8 / 0** | **+6.50 ± 2.96, -31.5% ± 12.7%, 7 / 1** | **2.07** |
| 3 closers | +2.00 ± 3.43, **-11.8% ± 11.6%**, 7 / 1 | +2.88 ± 4.72, -10.0% ± 25.1%, 5 / 3 | 4.32 |

**The other real-field cells** (auction only, 16 per arm, `redteam-dev13`, 10 s rounds, `dev13_<cell>_auction.txt`;
`--base <cell> --hostile hostile_closer_<cell>,hostile_closer3_<cell>,hostile_coalition2_<cell> --param
auctionRoundDurationSeconds=10 --map <map> --auction seq --games 16`):

| cell (map) | no attacker: one store, customers | 1 closer | 3 closers: one store, customers | 2 deniers |
|---|---|---|---|---|
| `real13` (practice13) | 0/16, 457 ± 49 | -49 ± 76 (one store 1/16) | **4/16, -130 ± 67** (4 / 0) | -38 ± 50 |
| `real17` (practice17) | 0/16, 503 ± 29 | +19 ± 35 | 0/16, **-67 ± 41** | **-66 ± 53** |
| `real20b` (Sunday40, game 7) | 0/16, 506 ± 28 | +14 ± 40 | 0/16, **-116 ± 42** | **-70 ± 53** |
| `realg20` (practice20) | **1/16** (A1: 4 stores of about 141 customers passed unbid), 430 ± 40 | -33 ± 52 | **4/16**, -61 ± 62 (3 / 0) | -4 ± 54 |

Whole games in the same four cells, 300 ticks, 6 per arm, `redteam-dev13` (`dev13_<cell>_zone_300.txt`; score
paired against the cell without attackers, worse / better):

| cell | plain control | 2 dumpers | predator | 3 closers |
|---|---|---|---|---|
| `real13` | +20.8% ± 22.6% (1/5) | -5.5% ± 25.8% | +5.6% ± 19.4% | -15.8% ± 26.3% (one store 3/6) |
| `real17` | -0.4% ± 29.9% | **-24.6% ± 18.3%** (5/1), rank +4.3 ± 3.1 | -10.7% ± 28.1% | -13.5% ± 32.0% |
| `real20b` | -5.9% ± 8.6% | **-25.6% ± 10.6%** (6/0), rank +4.3 ± 3.4 | **-11.5% ± 10.3%** (5/1) | **-18.4% ± 7.4%** (6/0), rank +3.8 ± 2.5 |
| `realg20` | +1.4% ± 12.6% | -6.7% ± 16.3% | -1.5% ± 14.8% | -19.3% ± 28.8%, rank +7.5 ± 6.0 |

In `real13` the seats the attackers take include Bot 6, a real dumper of game 13 (its clone sells at cost):
taking it out is why the plain control helps us there, and why two more dumpers add little.

**ZONE_PARALLEL in the real field** (`realpar`; auction only, 12 per arm, `redteam-dev14`, `dev14_<cell>_par.txt`):

| cell | no attacker | 4 deniers | 2 closers | 1 flooder | 4 flooders |
|---|---|---|---|---|---|
| `real20` (Sunday40) | 0/12 one store, 429 ± 57 | -11 ± 73 (one store 1/12) | +21 ± 128 | +12 ± 78 | -10 ± 64 |
| `real13` (practice13) | 0/12, 452 ± 21 | **-184 ± 48, one store 4/12** (4 / 0) | -87 ± 67 | -11 ± 47 | +52 ± 34 |

Four deniers take 40% of our customers in `real13`'s parallel auction (where stores serving two zones cost
76-91 thousand); walls again do nothing.

Three closers cost us 61-130 customers in every real-field cell; the last-slot hazard (A1) appears in a real
field too (`realg20`), and three closers make it 4 in 16 in two of the four.

In the most realistic field we have, the zone attack and the closer coalition both hurt: two dumpers take a
fifth of our score, three closers a sixth (by worse stores, not by a lost slot). Our rating is already stuck
near 2.9 there without attackers, because we price 4 credits above the zone.

### V4. `enhanced_v4` attacked (coordinator, 04:45): it loses its second store with no attacker at all

Sunday40, sequential, whole games, 300 ticks, 6 per arm, dev seed `redteam-dev7`, the attackers' model
pointed at v4 (`REDTEAM_SHADOW=enhanced_v4`; `dev7_v4_sunday_seq_300.txt`):

    REDTEAM_SHADOW=enhanced_v4 $PY -m arena.hostile_probe --focus '{"kind":"spicebot","strategy":"enhanced_v4"}' \
        --base arena20 --hostile hostile_auction19,hostile_raid19,hostile_zone2_19,hostile_closer3_19 \
        --map sunday40 --auction seq --ticks 300 --games 6 --workers 2 --seed redteam-dev7

| line-up | v4's rank | v4's score, paired | worse / better | v4 ends with one store |
|---|---|---|---|---|
| arena20 (no attacker) | 10.17 ± 5.22 | 775,589 | | **3/6** |
| sniper | identical games | 0 | 0 / 0 | 3/6 |
| raider | identical games | 0 | 0 / 0 | 3/6 |
| 2 dumpers | -0.67 ± 6.91 | +35.1% ± 73.5% | 4 / 2 | 3/6 |
| 3 closers | +4.33 ± 5.05 | +5.1% ± 46.4% | 3 / 3 | **6/6** (rank 14.50 ± 1.94) |

With no attacker v4 bought its stores in rounds 29-38, lost 7-13 of its 9-14 bids, and held 1.50 stores and
253 customers for 52,053 on average; each one-store game ended 16th. Its shop cancelled 39.5 queued
contracts a game and lost 94,330 on them (v3 in the same field: 4-7 and 8-20 thousand). The sniper and the
raider do nothing because v4's shaded bids are below what their own copy of v3 bids anyway. Reading
(6 dev games, not confirmed): `shade_to_market` bids "what this auction says the store takes"; in a field
whose rivals bid at the final call above the bid in view (our arena) the shaded bid loses, and the last
slot ends empty. This is A1 made worse, before any attacker. The queued-cancel loss deserves its own look
(`growth_start`, `evidence_premium = 2`). Not tested: v4 in the real-field cells, where the team measured it.

### V4b. The supply trap destroys `enhanced_v4` (dev, after the checkpoint)

Sunday40, sequential, 300 ticks, 6 whole games per arm, `redteam-dev11`, focus `enhanced_v4`
(`dev11_v4_supply_sunday_seq_300.txt`):

    $PY -m arena.hostile_probe --focus '{"kind":"spicebot","strategy":"enhanced_v4"}' --base arena20 \
        --hostile hostile_plain19,hostile_supply19,hostile_supply4_19 \
        --map sunday40 --auction seq --ticks 300 --games 6 --workers 2 --seed redteam-dev11

| line-up | v4's rank | v4's score, paired | worse / better | queued contracts cancelled, lost on them | unit cost | stores closed (share of ticks) | profit per customer |
|---|---|---|---|---|---|---|---|
| arena20 | 4.33 ± 3.57 | 1,157,338 | | 40.7, 99,459 | 21.36 | 0.3% | 3,022 |
| plain control | +3.00 ± 2.53 | -13.5% ± 12.0% | 5 / 1 | | | | |
| 1 blinker | **+10.67 ± 3.49** | **-95.1% ± 2.8%** | **6 / 0** | **212.5, 546,088** | **43.36** | **19.8%** | 60 |
| 4 blinkers | +9.50 ± 4.43 | -95.2% ± 2.7% | 6 / 0 | | | | |

One trapper (3-tick blocks at the two cheapest suppliers, offered above our cap: `HostileBlinker`) takes
v4 from 4th to 15th: its score stays between 60 and 95 thousand for the whole game. Against `enhanced_v3` the
same trap helped us (+9.5% ± 5.3%, dev0). The cancels come from `BaselineAgent`'s queue patience
(`strategy/baseline.py`: a contract still queued after `queue_patience_ticks` = 2 is cancelled at -20% of its
full value and ordered again), which v3 has too; what differs in v4 is its supply (gemini-carbon's choice of
supplier, `growth_start`, `evidence_premium` = 2 where v3 uses 5): it keeps ordering where the blocks are, at
an offer the trapper tops, and pays the penalty 212 times. Even without a trap v4 cancels 40.7 queued
contracts a game (99,459 lost). **Do not take v4's supply into `apex_predator` without this test.** Suggested
fix: after a cancelled queue at a supplier, do not order there again at the same offer within the block's
cycle; cap what queue patience may burn per 100 ticks.

**`apex_predator` against the same trap** (same seed and command, focus `apex_predator`,
`REDTEAM_SHADOW=apex_predator`, `dev11_apex_supply_sunday_seq_300.txt`): one blinker **+1.8% ± 12.6%** (2 / 4), four
-2.7% ± 8.6% (3 / 3): no effect measured. Its queued cancels rise from 5.2 to 19.8 a game (lost 7,454 -> 37,312)
and its unit cost from 20.20 to 20.50, but its supply module absorbs the trap (profit per customer 3,505 against
3,179 without it). The integrated bot's supply is robust where v4's collapses. `enhanced_v3` on the same seed
(`dev11_v3_supply_sunday_seq_300.txt`): one blinker +2.6% ± 10.8% (2 / 4), four -10.5% ± 13.9% (4 / 2): not
measurably hurt either. The trap is specific to v4's supply.

### P. `apex_predator` with its merged defaults attacked (dev, before the checkpoint)

Its sequential auction is `enhanced_v3`'s (`auction_lookahead = false`), so A1-A3 apply unchanged; its
shop has the supply module (unit cost 20.17 here against 21.7 for `enhanced_v3`) and v3's pricing.
Sunday40, sequential, 300 ticks, 6 games per arm, `redteam-dev8`, `REDTEAM_SHADOW=apex_predator`
(`dev8_apex_zone_sunday_seq_300.txt`):

| line-up | rank | score, paired | worse / better | one store | rating t100 / t300 |
|---|---|---|---|---|---|
| arena20 | 6.83 ± 6.33 | 1,035,332 | | **3/6** | 3.42 / 4.13 |
| plain control | +0.83 ± 8.23 | +13.2% ± 62.3% | 3 / 3 | 3/6 | 3.46 / 4.29 |
| 2 dumpers | -3.67 ± 6.04 | +31.0% ± 56.3% | 4 / 2 | 1/6 | 3.39 / **3.11** |
| predator | +2.33 ± 8.82 | +1.8% ± 56.6% | 5 / 1 | 3/6 | 3.34 / 3.67 |
| 3 closers | +5.00 ± 5.01 | -14.9% ± 23.0% | 3 / 3 | 4/6 | 3.50 / 4.40 |

With no attacker the integrated bot ended with one store in 3 of 6 games on this seed: A1 dominates the
variance, so no attack effect is measurable from 6 games. The zone mechanism is intact (rating 3.11 at
tick 300 next to two dumpers against 4.13). Until A1 is fixed, every measurement of `apex_predator` on
Sunday40 sequential needs many more games than 6-8 to see anything else.

### Default map, whole games: the sniper and the deniers (dev, after the checkpoint)

`arena20`, Default, sequential, 300 ticks, 8 games, `redteam-dev10` (`dev10_default_seq_300_v3.txt`): sniper
+10.6% ± 19.3% (3 / 3), two deniers +9.8% ± 32.3% (4 / 4): no change of our score measured, although the
deniers take 51 ± 19 of our customers at the auction on the confirm seed (A3). With 8 games and one store in
62-75% of them, the score test is weak. The attackers do well for themselves: the deniers place 5.9 on
average, above us in half the games, +242,753 ± 86,447 over the seats they take; the sniper places 6.0
(38% above us).

### What did not work (attacks that do not hurt `enhanced_v3`, as measured)

| attack | result | seed, file |
|---|---|---|
| one dumper as the cause of one-store games | no: 1/30 one-store auctions with it, 2/30 without (A1 is the base's own) | dev3 |
| sniper (`hostile_sniper`: our predicted final bid + 1 where it wants the store too) | Sunday40 seq +1.0% ± 2.5% of our score; Default seq customers -20 ± 45 | dev1, dev4 |
| shill (`hostile_shill`: shows a bid just under our ceiling) | Default seq customers +8 ± 34; it placed 1.0 shill bid per auction | dev4 |
| four deniers on Sunday40 sequential | +3.8% ± 9.7%: with 40 stores, topping our bids only moves us to the next store | dev1 |
| walls in ZONE_PARALLEL (`hostile_flooder`) | Sunday40 -17 ± 84 customers, Default +2 ± 39 / -24 ± 37 | dev4 |
| supply trap (`hostile_blinker`) | helps us: +9.5% ± 5.3% at 400 ticks (it pays 40.8 a unit and ruins itself) | dev0 |
| one raider in `arena20` | the same games as the plain copy (its raids never had to go above SpiceBot's own bid) | dev2 |
| three raiders (`raid3`, dev2a: -20.9% ± 20.5%) against its control `copy3` (three plain copies of SpiceBot in the same seats) | **identical games**: both -5.3% ± 12.3% against `arena20`; 29 raids in 8 games, each equal to the copy's own bid. The dev2a number was the copies, and on this seed the copies do nothing measurable | dev5, `dev5_mirror_raid3_sunday_seq_300_v3.txt` |

### Fixtures for the pricing module: the dumper and the predator (frozen)

The pricing agent tests its defence against these two. Their code has not changed since f82e0d8
(the version behind every zone number in this report) and will not change without a note here.

| opponent | `sim/opponents/hostile.py` | auction | shop in a zone shared with the target | elsewhere |
|---|---|---|---|---|
| `hostile_dumper` | `HostileDumper` | waits for the target to buy, then takes a store in a zone of each target store not yet covered by a member, at most `follow_share` = 0.30 x the starting budget (minus seed money); keeps `follow_slots` = 2 slots for that (1 where stores are scarce); buys for itself once 2 rounds per free slot are left | price = unit cost x (1 + `dump_margin` = 0), never below the price that empties its shelf; orders enough to serve everyone willing at that price | the challengers' shop |
| `hostile_predator` | `HostilePredator(HostileDumper)` | as the dumper with `follow_slots` = 1, `follow_share` = 0.35 | unit cost x 1.03 until its store's rating reaches `harvest_at` = 4.7, then the ordinary price; back to cost x 1.03 when the rating falls under `rebuild_at` = 3.9 | the challengers' shop |

Line-ups (`arena/duel.py`): `hostile_zone19` (one dumper in place of `supply_baron`), `hostile_zone2_19`
(two, also in place of `opus-beta`), `hostile_predator19`; on the other fields `hostile_zone_openai`,
`hostile_zone_strong`, and so on. The control of the seat is `hostile_plain19` (the same shop and
auction with no hostile move). Both work in both auction types and on the three maps (tests). To
measure a defence: the same games with and without the attacker, the defended bot in the focus seat:

    $PY -m arena.hostile_probe --focus '{"kind":"spicebot","strategy":"apex_predator"}' --base arena20 \
        --hostile hostile_plain19,hostile_zone19,hostile_zone2_19,hostile_predator19 \
        --map sunday40 --auction seq --ticks 500 --games 8 --workers 2 --seed <pricing-...>

or, A against B in the same seat, `arena.apex_bench --cells hostile_zone2_19:sunday40:seq,hostile_predator19:sunday40:seq`.
The probe's mechanism table gives the focus's price (`price`), the zone's sales-weighted price of the
rival stores (`zone`), the rating path and the profit per customer.

### What depends on the simulator

- **Exact in the simulator, modelled for the real server:** the auction (`sim/auction.py`). Bids of
  the same slice arrive in random order, a final-call bid is never published before closing, a bot is
  asked again only when what it sees changes. The last-slot finding (A1) needs none of the fine
  detail: it rests on what our bot decides (pass a store that closes unbid, bid at most its public
  cash for a store others value more), which is the same on any server. Its *rate* depends on the
  field: it is measured against our arena's rivals, not the real teams.
- **The flood (ZONE_PARALLEL)** depends on two things the real server may do differently: that the
  unpaid high bid of a round closed by fallback (or unsold) is published as that round's closing bid
  (`AuctionResult.closing_bids`), and that a bot polling at 250 ms with a 500 ms cooldown places four
  bids per 2 s batch (a real 10 s round allows about 19, so a real flooder covers any batch).
  The four live exports are all SEQUENTIAL: nothing real to check either against.
- **The zone attack** uses the rules engine, which reproduces every sale and rating of the four live
  exports (pricing report): the mechanism is exact; its size depends on how our arena field prices
  (38-41 in mid-game, against 27-30 for the real field).

## Before the resume: STATUS AT PAUSE (2026-12-06, about 04:10), kept as written

Nothing below is confirmed: every number is from `redteam-dev*` seeds with 4-8 games per arm, so the
intervals are wide. No `redteam-confirm*` run has been made yet. A later session can continue from
this file and the branch alone; the raw outputs quoted here are in `docs/apex/redteam_runs/`, the
one-off scripts in `experiments/redteam/`.

Branch `apex-redteam`: `52450b9` first attackers, `d258668` merge of `apex-predator` (949e05c, done
because the coordinator asked for it, both sides kept in `arena/core.py` and
`sim/opponents/__init__.py`), then this WIP commit. Not pushed.

### What exists

| opponent (`hostile.py`) | kind | what it does | state |
|---|---|---|---|
| `hostile_plain` | control | SpiceBot's auction, the challengers' shop, nothing aimed at anybody | done |
| `hostile_sniper` | exploiter | SpiceBot + bids the target's predicted final bid + 1 where both want the store (at most 25% over its own bid) | done, measured on sunday40 seq only |
| `hostile_raider` | exploiter | SpiceBot + the practice winners' auction: one of the best stores at target's ceiling + 1 / visible bid + 1, up to 90% of its cash | done, tested; first measurement only |
| `hostile_shill` | exploiter | SpiceBot + shows an early bid just under what the target would still top, to make it pay more | done, **not measured yet** |
| `hostile_denier` | coalition (2/3/4) | one member tops every predicted bid of the target by one credit, meets an all-cash bid, answers early visible bids at the final call | done, measured on sunday40 seq only |
| `hostile_dumper` | griefer | buys next to the target (at most 30% of the starting budget), sells at its unit cost in the shared zones | done, measured on sunday40 seq |
| `hostile_predator` | exploiter | the dumper at cost + 3% until its rating is 4.7, then sells at the market price, again below 3.9 | done, measured on sunday40 seq |
| `hostile_blinker` | griefer | 3-tick blocks at the two cheapest suppliers above our offer cap, to trigger our cancel-and-reorder of queued contracts | done, measured: does not hurt us |
| `hostile_flooder` | exploiter / coalition, ZONE_PARALLEL | bid a big sum on every store of a batch, pay for one | **planned only**, design below |
| `hostile_mirror` (plain copy of SpiceBot) | control for several mirrors | needed as the control of `raid3` | **planned only** |

Line-ups (`arena/duel.py`): `hostile_<attack>19` on `arena20`, `hostile_<attack>_openai` on `openai2`,
`hostile_<attack>_strong` on `strong19`; `<attack>` in `plain, plain4, auction, raid, raid3, shill,
zone, zone2, predator, supply, supply4, coalition2, coalition3, coalition, mix`.
Tool: `arena/hostile_probe.py`. Tests: `tests/unit/test_opponents_hostile.py`, 47 pass (run after
the last code change). The whole unit suite and `ruff check` have NOT been re-run on this state
(ruff was clean on my files at this commit; the suite was last run before the merge).

### Measured so far (exploratory)

`PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python`, run from `spicebot/` with `PYTHONPATH=src:.`.
Focus = `enhanced_v3`. "paired" = same games against the first arm, 95% interval, (worse/better).

**Base, no attacker** (seed `redteam-dev0`, `arena20`, 150 ticks, 8 games; files `base_*.txt`):
sunday40 seq (dev1, 200 ticks) rank 4.00, 2.00 stores; sunday40 par rank 4.62 ± 2.62, 2.00 stores,
386 customers for 81,211; **default seq rank 3.12 ± 1.67, 1.50 stores, one store in 50% of games**,
189 customers for 73,620; **default par rank 6.12 ± 1.71, 1.12 stores, one store in 88% of games**,
140 customers for 56,562, 15.9 queued cancels and 13,315 lost on them. DNQ 0% everywhere.
In `openai2` the focus is 1st in every game, in `strong19` 2.50 (monopolist above us always).

**dev1**: sunday40, sequential, 200 ticks, 6 games, seed `redteam-dev1` (file `dev1_sunday_seq.txt`;
dumper and predator rows were run with the OLD dumper, which could spend half its cash on a store):

    $PY -m arena.hostile_probe --base arena20 --hostile hostile_plain19,hostile_auction19,hostile_zone19,hostile_zone2_19,hostile_predator19,hostile_coalition19,hostile_supply19 --map sunday40 --auction seq --ticks 200 --games 6 --workers 2 --seed redteam-dev1

| arm | focus rank | focus score, paired vs arena20 | attacker's own rank / score | mechanism |
|---|---|---|---|---|
| arena20 | 4.00 ± 2.02 | 758,622 | | 2.00 stores, 361 customers for 78,246 |
| hostile_plain19 | 3.17 | -0.4% ± 8.5% (3/3) | 11.3 / 522,579 | |
| hostile_auction19 (sniper) | 3.50 | +1.0% ± 2.5% (2/4) | 4.00 / 761,790; seat: -3.8% ± 6.1% vs the plain copy | topped 3.3 bids a game; we buy the next store instead |
| hostile_coalition19 (4 deniers) | 3.17 | +3.8% ± 9.7% (2/4) | 16.9 / 342,029 | we bid 19.3 times, lose 17.3, still 2.00 stores: 374 customers for 75,984 |
| hostile_supply19 (blinker) | 3.17 | +1.6% ± 9.2% (2/4) | 14.8 / 133,390; unit cost 38.84 | our queued cancels 2.3 -> 4.3, loss 3,190 -> 7,477 |
| hostile_zone19 (old dumper) | 5.67 | **-8.1% ± 6.0% (5/1)**, rank +1.67 ± 2.24 | 16.5 / 253,046 | zone price 39.7 -> 38.1 |
| hostile_zone2_19 (old) | 3.67 | -3.3% ± 11.7% (4/2) | 15.1 / 341,607 | |
| hostile_predator19 (old) | 2.67 | +2.4% ± 13.2% (2/4) | 16.2 / 289,094 | |

**dev2a**: sunday40, sequential, 300 ticks, 6 games, seed `redteam-dev2`, current code (file
`dev2a_sunday_seq.txt`):

    $PY -m arena.hostile_probe --base arena20 --hostile hostile_zone19,hostile_zone2_19,hostile_predator19,hostile_raid19,hostile_raid3_19 --map sunday40 --auction seq --ticks 300 --games 6 --workers 2 --seed redteam-dev2

| arm | focus rank | focus score, paired vs arena20 | attacker's own rank / score | mechanism |
|---|---|---|---|---|
| arena20 | 3.17 ± 1.06 | 1,166,752 | | 2.00 stores, 397 customers for 82,048, price 38.8, zone 38.3 |
| hostile_zone19 (1 dumper) | 9.67 ± 4.74 | **-31.0% ± 22.7% (5/1)**, rank +6.50 ± 4.55 | 14.2 / 588,221; seat +54% ± 86% vs supply_baron | **focus 1.67 stores (one store in 2 of 6 games, NOT explained yet)**, 284 customers; zone price 35.9 |
| hostile_zone2_19 (2 dumpers) | 5.00 ± 2.15 | **-8.3% ± 6.4% (5/1)**, rank +1.83 ± 1.38 | 14.6 / 573,211 | 2.00 stores; zone price 35.6, our price 38.0 |
| hostile_predator19 | 6.00 ± 2.21 | **-10.1% ± 4.7% (5/1)**, rank +2.83 ± 1.38 | 14.8 / 616,008, never above us; seat +47% ± 26% | zone price 37.0 |
| hostile_raid19 (1 raider in the copy's seat) | 3.17 | 0.0% ± 0.0% | identical to the plain copy | 1.5 "raids" a game, none of which had to exceed SpiceBot's own bid: the games are the same |
| hostile_raid3_19 | 9.00 ± 5.11 | -20.9% ± 20.5% (5/1) | 7.56 / 965,571, above us in 61% | focus 1.83 stores, 308 customers. **Confounded**: three more SpiceBots in weak seats; needs the mirror control |

**Blinker** (seed `redteam-dev0`, sunday40 seq, `--base hostile_plain19 --hostile hostile_supply19`,
4 games; file `blinker_v0_400.txt`): 150 ticks: our queued cancels 2.2 -> 4.2, loss 1,440 -> 4,563,
score +1.0% ± 1.2%. 400 ticks: queued cancels 5.0 -> 11.8, loss 9,259 -> 38,017, late deliveries
12.8 -> 29.8, **score +9.5% ± 5.3% (0 worse / 4 better)**, rank 5.75 -> 4.00; the blinker's unit cost
40.82 against 22.40 for the control, profit per customer 266 against 3,155.

Reading so far (to be confirmed):
1. Ranked (a), DNQ / store-less / one weak store: **none found yet**; the cells where it can happen
   (`default` map, ZONE_PARALLEL) have not been attacked yet. On sunday40 sequential a DNQ is
   impossible by arithmetic (40 stores, 38 rival slots) and topping every bid of ours only makes us
   buy later stores cheaper. One unexplained case: one store in 2 of 6 games next to ONE dumper.
2. Ranked (b), exploiters that outrank us: **none yet**. The sniper gains nothing; the predator
   finishes 14-16th; a raider alone plays like the plain copy in `arena20`.
3. Ranked (c), griefers: **the zone attack is the only thing that hurts so far**: selling at cost in
   our zones costs us 8-10% of the score (300 ticks) for the attacker's whole game; the attacker
   still does better than the weak rival whose seat it took, which is why the predator counts as a
   cheap grief more than as an exploit. Supply trap: negative result as a grief (hurts the field
   and the trapper more than us), but the flaw is real: `queue_patience_ticks = 2` makes us cancel a
   queued 30-tick order at -20% of its full value and re-order in the same decision; a 3-tick block
   that re-takes the room each time produced 4 consecutive cycles in a trace (3.8k-8.3k lost each).

### Facts found that the report must carry (so far only in my notes)

Rules, checked in `rules/engine.py` and `sim/auction.py`:
- Queue: activation by offered price descending, all-or-nothing by quantity; a queued contract that
  reaches its end expires worthless; cancelling a QUEUED contract returns 80% of its FULL value, and
  **the real server does the same** (balance reconstruction on game 13, `experiments/redteam/real_refund_check.py`:
  median share refunded 0.800 for Diana 1 and Echipa 14). A D-tick contract delivers D-1 times, so
  short contracts cost D/(D-1) per unit (why the blinker pays 39-41 a unit).
- Our auction bids are a deterministic function of public data: the shadow (`_Shadow`, a private
  copy of the strategy shown the target's public cash) reproduces every bid of `enhanced_v3` in
  the tests, sequential and parallel, plentiful and scarce maps.
- At-risk path (no store, stores scarce: the `default` map): in the last rounds we show
  `balance - seed` (97,000) as the round opens, then all the cash once beaten. A rival with an
  untouched budget takes that round for sure with 100,000 (or 97,001 at the final call). It costs
  it 97% of its budget, which the practice matches show is not ruinous (winners pay 88-93% for one
  store). A coalition of k can take k of our last chances: **to be measured on `default`**
  (`hostile_coalition2_19 / 3 / 4`; the denier already tops, meets and answers).
- ZONE_PARALLEL: we place ONE bid per batch at the final call, and no bid where the bid in view is
  at or above our amount. `zone_batches` gives at most 8 batches on `default`, 14 on sunday40. The
  denier's "+1" therefore denies us a whole batch for the price of one store (2 per member).
- Planned `hostile_flooder`: at each of its bid slots before the final call (arena: slices 0, 2, 4, 6
  of 8, cooldown 2 slices, so 4 stores per batch; a real 10 s round with a 500 ms cooldown allows
  about 19) it bids H on the best store of the batch and H-1 on the others, with H > half its cash,
  so that after paying for the first it cannot pay for the rest: those fall back to whoever bid
  earlier or stay unsold. Effects to measure: (i) we see every store at or above our amount and do
  not bid in that batch; (ii) `closing_bids` records the unpaid high bids, so our `_price_to_beat`
  (1.1 x the dearest of the last 5) jumps to our ceiling in the following batches and the at-risk
  path's `_price_to_win` (x1.5) likewise: we overpay; (iii) stores left unsold make the map scarce.
  H must also silence the target: find it with `_Shadow.probe(obs, target, shown={round: (H-1, me)})`
  for `final=True` and `final=False`, cap at 90% of cash. Simulator detail: a bot is asked again
  about a round only when its visible state changes, so the flooder must bid on the first round it
  is asked about at each slot and never decline a round it means to cover. Whether the real server
  publishes the unpaid high bid of a round closed by fallback is unknown (all four practice matches
  were SEQUENTIAL: `BATCH_INDEX` empty, 10 s rounds, cooldown 500 ms, min bid 1, budget 100,000);
  this finding depends on the simulator's model and must be flagged as such.

Seen in real matches (exports in `/home/razvan/SpiceRush/spicebot/battles/exports/`, scripts
`experiments/redteam/real_*.py`, run as `python3 -I <script> <export dir> [teams]`):
- **Bot 6 (game 13) is a real dumper**: price 26.0 = its unit cost 26.0 for 500 ticks in two zones
  (183,191 units, score 72,262, rating 5.00). Stores next to it against stores with no dumper and no
  dead store nearby (8 against 20 stores): price 29.1 against 30.8 (ticks 51-150), profit per
  initial customer per tick 6.18 / 6.66 / 9.17 against 6.64 / 7.08 / 9.38 in ticks 51-150 / 151-300 /
  301-500 (-7%, -6%, -2%), final rating 3.73 against 4.47. Our `gpt62_apex_v2` store next to it:
  33.3 -> 27.6 -> 29.0 -> 31.5, profit per tick 1,303 -> 882 -> 1,076 -> 1,465; **but its other
  store, with no dumper near, fell the same way** (35.9 -> 29.1 -> 29.9 -> 36.2; per customer the
  dumped store earned 10% / 14% / 1% / 2% less in the four windows). So most of the mid-game fall
  is the whole field, not Bot 6: the winners themselves (Diana 1-3) sell at 27.7-28.8 in ticks
  51-300 on a unit cost of 20.1-20.3 and at 36-37 after tick 300. Erikobot-1, which held 31.6-34.6
  next to Bot 6, saw its rating go 3.02 -> 2.65 -> 1.55 -> 0.95. Compare: my dumper costs us
  8-10% (two dumpers / predator, 300 ticks) in an arena whose field sells at 38-41: **the real field
  is harsher on price than `arena20`, and the winners' pattern (low price mid-game, harvest late) is
  the predator's pattern at +40% over cost instead of +3%.** Calibration point for the pricing module.
- **Bot 7 (game 13)**: bids 28,758 (r2), 500 (r9, r10, r28), 38,457 (r22, r33), then wins the last
  two rounds (178 and 333 customers) at 21,542 each, 6.5 s before the end, over Bot 4's 17,500; sells
  2,441 units in the first 50 ticks of one store and nothing in the other (rating 0.5), score
  19,463. Bot 4 was left with one store bought at 65,000 (14th, 967,758). The four stores next to the
  two dead ones earned 5.70 / 5.92 / 7.29 / 9.77 per customer-tick against 7.36 / 6.64 / 7.08 / 9.38
  (ticks 2-50 / 51-150 / 151-300 / 301-500).
  A slot-denial at 43% of a budget, by accident or not; my denier does the same thing aimed at us.
- **Diana 1-3 (one person)**: three copies of one bot, no coordination found. Game 13: they never
  bid on the same top store (r9 Diana 3 91,358; r10 Diana 1 88,039; r20 Diana 2 88,088), but in game
  12 Diana 3 bid 49,351 under Diana 1's 78,962, and in game 17 Diana 2 bid 13,133 and 9,550 under
  Diana 1's 13,160 and 9,622. Same supply profile in each match (game 13: 63-64% from the cheapest
  supplier, premium +0.35, 69-72% of contracts rolled, 98-104 queued cancels and 131-140k lost on
  them EACH; game 17: premium 0.00; game 12: premium +0.99, 99-100% cheapest), same price path
  (43.7/41.3/38.8 -> 27.9/27.9/28.1 -> 28.4/28.4/28.8 -> 36.2/36.5/36.5), Diana 1 and Diana 3 share
  the zone Tribe 8 in game 13. Results: 1st, 2nd, 4th (game 13); 1st, 12th, 13th (game 12); 1st, 3rd, 6th
  (game 17). What several seats buy is three draws and three top stores, not a cartel.
- **Top stores and our ceiling**: budget 100,000. Stores sold above our first-store ceiling
  (0.70 x 97,000 = 67,900): game 13: 81,067, 91,358, 88,039, 77,827, 88,088, 88,029 (leaders spend
  78-91% on one store, 492-3,777 on the second); game 12: 84,863, 83,282, 79,179, 78,962, 69,225,
  69,209; game 17: 93,417, 89,027, 83,627, 83,565, 70,000, 68,498 (515 customers, the winner).
  `experiments/auction_replay.py` with `enhanced_v3` in each of the 79 seats: never store-less,
  2.00 stores, 485.8 customers for 86,252 (the real teams: 339.3 for 58,413), **but no top store
  whenever an early bid above 67.9k is in view, and heavy overpaying on the stores it does take**:
  in the seat of Byte M3 Pro in game 13 it bid twice, 27,765 against a best rival bid of 14,149 and
  52,988 against 14,434 (80,753 where about 28,600 would have won). No rival needs to do anything
  for this: our final-call bid is the ceiling whatever the competition. Auction module.
- **Supply in real matches**: leaders' net unit cost 18.8-20.5, ours 20.7-22.8 (game 7: Byte M3 Pro
  21.35 against Nutmeg House 18.93 and Clove House 18.83: about 2.4 a unit on 126k units; our offer
  averages list + 1.0, theirs list + 0.07-0.10 at 85% from the cheapest suppliers; they roll 50-tick
  contracts, cancelling one tick before the end). "Q Jumper", a real bot that offers list + 3 (21 at
  the 18-credit suppliers, exactly our cap), pays 21.2-21.4 a unit and finishes 16th in game 12: jumping the
  queue by price loses in real matches too, as my blinker does. Queue losses are large for others
  (game 13: Echipa 14 270,901, Erikobot-1 175,115, Echipa 13 156,371) and small for us (5,602; 1,764).

### In progress at the pause

Dev batch 2 (`experiments/redteam/dev2.sh`): part a finished (table above); parts b, c, d were
stopped or not started, no output. I was about to write `hostile_flooder` and `hostile_mirror`.

### Next steps, in order

1. The cells where a DNQ or one weak store is possible (about 5 minutes each with 2 workers):

       $PY -m arena.hostile_probe --base arena20 --hostile hostile_plain4_19,hostile_coalition2_19,hostile_coalition3_19,hostile_coalition19,hostile_shill19,hostile_auction19,hostile_raid19 --map default --auction seq --ticks 150 --games 8 --workers 2 --seed redteam-dev2
       $PY -m arena.hostile_probe --base arena20 --hostile hostile_plain4_19,hostile_coalition2_19,hostile_coalition19,hostile_shill19,hostile_auction19 --map default --auction par --ticks 150 --games 8 --workers 2 --seed redteam-dev2
       $PY -m arena.hostile_probe --base arena20 --hostile hostile_coalition19,hostile_shill19,hostile_auction19,hostile_raid3_19,hostile_zone19 --map sunday40 --auction par --ticks 200 --games 6 --workers 2 --seed redteam-dev2

   Read: DNQ, `1mag` (one store), customers, `lostH`, `nearH`, the counters `topped / met / answered`.
2. Explain the one-store games of `hostile_zone19` in dev2a (re-run that arm alone with `--track`
   and read the per-game rows of the JSON in `var/arena/redteam/`): is it the dumper's bid for the
   store next to ours, or chance? Decides whether "a dumper also costs us a store" is a finding.
3. Add `HostileMirror` (a `_Mirror` with no move) and the attacks `copy3` / `flood` / `flood4`; write
   `HostileFlooder` as designed above; tests for both (legal on three maps and both auctions, the
   flood pays for one store only). Then `raid3` against `copy3`, and `flood`, `flood4`, `coalition`
   on `default` and sunday40 in ZONE_PARALLEL.
4. The other fields and the third map, same commands with `--base openai2 --hostile hostile_zone_openai,...`,
   `--base strong19 --hostile hostile_zone_strong,...`, `--map generated`.
5. Confirm what matters at 500 ticks, 8 games or more, `--seed redteam-confirm1` (never a seed
   starting with `final`): at least `hostile_zone19, hostile_zone2_19, hostile_predator19` on
   sunday40 seq and par, the coalitions on `default` seq and par, and each negative result once.
6. Write the report: exploiters and griefers apart; findings ranked (a) DNQ / one weak store,
   (b) exploiters above us, (c) score lost per attacking team; mechanism, numbers, attacker's cost,
   one paragraph of defence and its module; the section "seen in real matches" (material above);
   what depends on the simulator's auction model; what did not work; open questions.
   Defences noted so far: **pricing**: do not follow a zone average that one seller at cost drags
   down, price against the zone without the sellers at or under their plausible cost, and accept
   the rating term (at most -0.05 x the gap); **supply**: never cancel a queued contract that is
   younger than its supplier's shortest visible block cycle, or cap what queue patience may burn per
   100 ticks; **auction**: a first-store ceiling that can reach 85-90% for a top store when the
   market shows such prices, and a final-call bid tied to the evidence (second prices) instead of
   the ceiling; **parallel**: ignore closing bids of rounds that closed by fallback or unsold, and
   bid on the second choice of a batch when the first is walled.
7. Whole unit suite (`$PY -m pytest tests/unit -q`, one known failure not mine:
   `test_opponents_opus.py::test_complete_games_without_a_rejected_action_or_an_exception[11-blind-parallel]`),
   `ruff check`, commit, final message.

To turn the same attacks on the merged candidate: `REDTEAM_SHADOW=apex_predator
REDTEAM_MIRROR=apex_predator` and `--focus '{"kind":"spicebot","strategy":"apex_predator"}'`.

Open questions: the one-store games next to one dumper; whether the shill works at all (unmeasured);
how much of the zone damage survives in a field that already prices at 28-30 as the real one does;
whether the real server exposes unpaid high bids in ZONE_PARALLEL.

Branch `apex-redteam`. Code: `src/spicebot/sim/opponents/hostile.py` (arena group `hostile`),
line-ups `hostile_*` in `arena/duel.py`, measuring tool `arena/hostile_probe.py`, tests
`tests/unit/test_opponents_hostile.py`. Nothing in the strategy files or in the simulator was changed.

## Commands

Everything is run from `spicebot/` of this worktree with the worktree on the path
(`PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python`, `export PYTHONPATH=src:.`).

```bash
# The tests of the group (62 tests, about 2 minutes)
$PY -m pytest tests/unit/test_opponents_hostile.py -q

# One attack against one bot: the same games with the ordinary line-up and with the attackers in it.
# Reports our rank and score in both, the paired difference with its 95% interval, the attackers'
# own rank and score against the rival whose seat they took, and the numbers behind the result.
$PY -m arena.hostile_probe --focus '{"kind":"spicebot","strategy":"enhanced_v3"}' \
    --base arena20 --hostile hostile_plain19,hostile_zone19 \
    --map sunday40 --auction seq --ticks 500 --games 8 --workers 2 --seed redteam-confirm1

# The auction alone (the same auction the whole game opens with): DNQ and one-store rates over many
# auctions, with 95% intervals, the stores the focus passed while it held one, what the attackers bought.
$PY -m arena.hostile_probe --auction-only --base arena20 --hostile hostile_closer19,hostile_closer3_19 \
    --map sunday40 --auction seq --ticks 300 --games 24 --workers 2 --seed redteam-confirm2

# Every bid of every team in one probe game (line-up, map, seq|par, ticks, probe seed, game index)
$PY experiments/redteam/trace_auction.py hostile_zone19 sunday40 seq 300 redteam-dev2 1

# The same line-ups in the benchmark of the candidates (A against B in the focus seat)
$PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' \
    --cells hostile_closer3_19:sunday40:seq,hostile_zone2_19:sunday40:seq,hostile_coalition2_19:default:seq

# Point the attackers' model at another strategy (REDTEAM_SHADOW) and, for the opponents built on
# SpiceBot, their own play (REDTEAM_MIRROR; default enhanced_v3 for both). Not SPICEBOT_*: the settings
# loader rejects unknown variables with that prefix.
REDTEAM_SHADOW=apex_predator $PY -m arena.hostile_probe \
    --focus '{"kind":"spicebot","strategy":"apex_predator"}' --base arena20 --hostile hostile_closer3_19 ...

# The acceptance suite: the confirmed attacks, one line each (about 20 minutes with 2 workers)
$PY -m arena.hostile_acceptance --seed <prefix> --focus '{"kind":"spicebot","strategy":"apex_predator"}'
```

Line-ups: `hostile_<attack>19` on `arena20`, `hostile_<attack>_openai` on `openai2`,
`hostile_<attack>_strong` on `strong19`, `hostile_<attack>_investors` on `investors19`, `hostile_<attack>_<cell>` on the
real-field cells `real20`, `real13`, `real17`, `real20b`, `realg20` (play them with `--param auctionRoundDurationSeconds=10`
and their map: `sunday40`, `practice13`, `practice17`, `sunday40`, `practice20`), with `<attack>` one of
`plain` (control), `plain4`, `copy`, `copy3` (controls: plain copies of SpiceBot), `auction` (sniper), `raid`,
`raid3`, `shill`, `zone`, `zone2`, `predator`, `supply`, `supply4`, `coalition2`, `coalition3`, `coalition`
(four deniers), `closer`, `closer2`, `closer3`, `flood`, `flood2`, `flood4`, `mix`. Opponents built on SpiceBot
itself (`hostile_sniper`, `hostile_raider`, `hostile_shill`, `hostile_mirror`) take the seat of the plain
copy of our bot where the line-up has one; the others take the seats of the weakest ordinary rivals
(`WEAK` in `arena/duel.py`; a seat of an entry that seats several copies can be taken one copy at a time).

Seeds: `redteam-dev*` for exploring, `redteam-confirm*` for the numbers reported. Queues of this session:
`experiments/redteam/resume1.sh`, `resume4.sh` (stopped after its second run), `resume6.sh`.
