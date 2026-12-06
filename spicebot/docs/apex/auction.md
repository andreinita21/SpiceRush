# apex_predator, module `auction`: the auction one round at a time

Branch `apex-auction`, worktree `/home/razvan/SpiceRush-wt/apex-auction`. This file is NOT yet the
final report: it starts with the state of the work when it was paused. Everything a later session
needs to continue is in this section and on the branch.

## STATUS AT PAUSE (6 December 2026, 04:00)

### In one paragraph

The module exists and runs without errors, but **no configuration of it is validated yet, so the
committed default is `auction_lookahead = false` (the bot bids exactly like `enhanced_v3`)**. The
only switch left on is `auction_playing_teams` (count the teams of the standings, not the lobby).
The best candidate found so far is "shading only" (`auction_lookahead = true`,
`auction_selection = false`): the stores and ceilings of `enhanced_v3`, with the bid lowered by a
model of late rival bids. On the four real auctions it gets the same customers as `enhanced_v3`
for about 11,000 credits less; on the first simulator cell it loses stores (1.85 against 1.95) and
is not yet acceptable. The full plan (`auction_selection = true`) is worse than `enhanced_v3` on
three of the four real auctions and on generated maps, and must not be switched on as it is.

### What is in the code (all on the branch, commit of this pause)

`src/spicebot/strategy/apex/auction.py`:

* `RivalModel` (kept apart from the agent so that a later stage can carry it to the next game):
  `sales` (every store a rival bought or nobody bought: round, our value of it, price, rivals able
  to pay each price level, winner), `paid` (per rival: value, price, cash before), `late` (per
  round: bid in view at our final call, final price). Methods: `weights`/`evidence` (comparable
  sales: kernel on the log ratio of values, half-life in rounds, span widened when evidence is
  short), `prices` (distribution of the price of a store from comparable sales, optional
  log-normal spread around each, a prior between the cheapest comparable and the richest rival),
  `curve`, `raised` (share of rounds in which the price ended above the bid in view).
* `chances` (price distribution -> chance of winning per bid, raised to the power rivals able to
  pay now / then; a bid above the richest eligible rival's cash is certain), `Forecast` (rivals
  spend as the stores to come are sold, in `auction_phases` steps), `thin`, `able`.
* `plan`: the Bellman recursion over (free slots, cash) along a sampled order of the stores to
  come: sealed-bid form `V = max_b p(b)(gain v + V'(s-1, c-b)) + (1-p(b)) V'(s, c)` blended with
  the "price in view" form `V = W + sum_levels P(level) max(0, gain v + V'(s-1, c-b) - W)` by the
  share of rounds without a late rival bid; first-store protection as a forced purchase
  (`takeover_chances`), `impatience` (write-off per round of what waiting promises).
* `AuctionMixin`: `auction_bid` (team count from the standings), `_choose_bid` (watches every
  round, records sales; optional raise of a first store at risk, off), `_single_bid` (full plan
  when `auction_selection`, else the bid of `enhanced_v3` as a ceiling), `_auction_watch` (state
  reset when `obs.rounds_closed` goes down: a new auction with the same agent object),
  `_auction_rivals` ((cash, free slots) per rival from the standings and the closing prices),
  `_auction_gain` (credits per customer), `_auction_cash_worth` (cash plus a working-capital
  premium), `_auction_planned` (plan cached per round, computed at the round's opening call),
  `_auction_best` (the bid: chance of each candidate given the bid in view, mixture "no late bid" /
  "late bid").
* Fail-safe: any `ArithmeticError/LookupError/ValueError/TypeError` inside -> `enhanced_v3`'s bid,
  counted in `agent.auction_faults`. No standings for every team, unknown map, fewer than
  `auction_min_evidence` comparable sales -> `enhanced_v3`'s bid.

Settings (`config/defaults.toml`, `[strategy.apex_predator]`, values at pause, NOT tuned):
`auction_lookahead=false`, `auction_playing_teams=true`, `auction_first_store_raise=false`,
`auction_worth_cap=false`, `auction_selection=true`, `auction_min_evidence=2.0`,
`auction_alike_span=0.5`, `auction_memory=12`, `auction_price_margin=0.05`,
`auction_prior_weight=1.0`, `auction_price_spread=0.15`, `auction_late_share=0.5`,
`auction_late_weight=4`, `auction_raise_spread=1.0`, `auction_exposure=1.0`, `auction_phases=4`,
`auction_ticks=500`, `auction_customer_worth=0.9`, `auction_capital_ticks=2.5`,
`auction_capital_worth=10`, `auction_no_store_cost=3.0`, `auction_takeover_share=0.2`,
`auction_impatience=0.02`, `auction_orders=2`, `auction_cash_steps=20`, `auction_bid_levels=6`.
Neutral values that give back older behaviour: `auction_late_share=1.0` with a large
`auction_late_weight` (every bid sealed: the plan of before the late-bid model),
`auction_price_spread=0` (step prices), `auction_phases=1` (rivals stay as rich as now).

Hook in a file I do not own (to be said in the final report): `tests/unit/test_apex_predator.py`,
`MEANT[AuctionMixin] = {"__init__", "auction_bid", "_choose_bid", "_single_bid"}` (the methods the
module replaces on purpose).

Tests: `tests/unit/test_apex_auction.py` passes, but four tests are marked `xfail` because they
were written for an earlier shape of the module (`RivalModel.curve` no longer called by the agent,
`_auction_rivals` now returns (cash, slots), chances capped at 0.98). To rewrite: those four, plus
tests for `prices`/`chances`/`Forecast`/`raised`, the informed form of `plan`, the late-bid
mixture in `_auction_best`, `auction_selection=false` never bidding above `enhanced_v3`, the cubic
cash premium. The test "a second auction with the same agent object bids like a fresh agent"
exists and passes. `ruff check` passes on my files; the six findings left in `arena/` and
`sim/opponents/challengers.py` came with the merge and are not mine. `ruff format` has not been
run on `auction.py` (the repository's files are formatted with it).

Probes (not part of the product, saved so the work can continue): `experiments/apex_auction/`.
Run them from the `spicebot` directory with
`PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python` and
`PYTHONPATH=.:src:experiments/apex_auction`:

* `bench.py`: paired full games with a cache per arm (`BENCH_CACHE`, default
  `experiments/apex_auction/cache`); `$PY -m bench --b '<spec>' --cells c1,c2 --games 12 --seed auction-dev [--a '<spec>'] [--quiet]`.
  A spec key `"burn": N` changes the focus team's cash after the auction.
* `alab.py`: the same pairing with the auction only (seconds instead of minutes), score proxy =
  4,300 x customers + cash + working-capital premium; `$PY -m alab --b '<spec>' [--b ...] --cells ... --games 20`.
* `rreplay.py`: the four real auctions through the team's `experiments/auction_replay.py`, every
  seat, several specs; `$PY experiments/apex_auction/rreplay.py [--detail] [--match game13] '<spec>' ...`.
  `rtrace.py game13 "Byte M3 Pro" '<spec>'`: one seat round by round.
* `portfolio.py`: the leaders' rule as a lab-only agent (spec key `"portfolio": true`).
* `trace_apex.py <cell> <game> ['<set json>']`, `trace_v3.py`: one simulated auction traced.
* `calib.py` (calibration of the price model on recorded auctions), `regress.py`, `prices.py`,
  `burn_analysis.py`, `show.py`, `probe_value.py`, `auction_lab.py` (library).
* `old_server_export_replay.py`: my first replay tool (reads `battles/*/server_export`). It is
  SUPERSEDED by the team's tool and must be deleted before hand-back (the coordinator: do not keep
  two that disagree). It has a hindsight search (best pair of stores) the team's tool lacks.
* `real_cash/`, `real_bids/`: scripts of two analysis sub-tasks on the four exports (unreviewed).
* `results/`: raw outputs of the runs quoted below.

### What is measured so far

All simulator numbers are on the explore seed `auction-dev`; nothing has been run on
`auction-confirm*` yet. 95 % intervals. Simulator conclusions rest on our own bots as bidders.

**1. Baseline, `enhanced_v3` against itself, 20 games a cell**
(`$PY -m bench --b '{"kind":"spicebot","strategy":"enhanced_v3"}' --cells <cells> --games 20 --seed auction-dev`;
`results/base_v3_dev.txt`). Rank / win / top-3 / customers / paid / stores:
`arena20:sunday40:seq` 4.95 / 30 % / 55 % / 373 / 77 % / 1.95; `openai2:sunday40:seq` 1.55 / 60 % / 95 % / 416 / 79 % / 2.00;
`pricewar19:sunday40:seq` 1.70 / 60 % / 90 % / 490 / 71 % / 2.00; `arena20:generated:seq` 3.15 / 20 % / 65 % / 436 / 76 % / 2.00;
`strong19:generated:seq` 2.95 / 40 % / 75 % / 491 / 79 % / 2.00; `arena20:default:seq` 5.65 / 25 % / 45 % / 157 / 63 % / 1.45;
`strong19:default:seq` 1.30 / 75 % / 100 % / 255 / 85 % / 1.85; `v3copies5:sunday40:seq` 6.40 / 10 % / 35 % / 445 / 72 % / 1.70.
These were run BEFORE the merge of `apex-predator` 949e05c; rerun before comparing (the cache of
the old lab directory is not on the branch).

**2. What a credit of cash and a customer are worth (hypothesis 1), simulator**

* Regression of score on customers and cash paid with team effects, 5 fields
  (`regress.py`): one customer = 3,400 to 5,100 credits of score over 500 ticks; a credit paid at
  auction costs 2.1 to 4.6 credits of score on average.
* Cash-burn experiment (`enhanced_v3`, same stores, cash changed after the auction, `"burn"` key,
  `arena20:sunday40:seq` and `strong19:generated:seq`, 12 games each; `results/burn.txt`):
  +10,000 -> +1.5 % +- 1.0 %; +20,000 -> +2.75 % +- 1.1 %; -10,000 -> -24 % +- 16 % (games die when
  cash reaches 0; about -76,000 where at least 3,000 remained); -20,000 -> -57 % +- 19 %.
  By cash left: a credit is worth about 7 to 11 near 6-10 thousand left, 4 to 5 near 15, 2.5 to 3
  near 22, about 1 from 30-35 thousand up. Implemented as: marginal worth
  `1 + 10 (1 - cash/need)^2`, need = 2.5 ticks of full stock.
* Real match (game 13, `experiments/results/E44_practice_game13.md`): the four leaders started
  with 8,100 to 11,500, profit per customer 4,300 to 4,850; our bot kept 78,864 and was 11th. So
  for OUR bot the premium above is real in the simulator, for the real leaders it is not: the
  difference is the game after the auction (supply), not the auction. A measurement from
  `teams_by_tick.csv` of all four matches was running at the pause (see "In progress").

**3. Price model calibration** (`calib.py`, share of rounds whose price fell under the model's
q-quantile for q = .10/.25/.50/.75/.90): real top stores n=14: plain comparable sales
.36/.57/.71/.93/1.00 (pinball loss 5,762; "last prices" 6,222); with the rivals-able-to-pay
adjustment .14/.14/.64/.71/1.00 (3,590). Simulated top stores n=61: .00/.18/.48/.70/.89. Ordinary
stores: calibrated, no sharper than naive. A per-rival "declined before" discount made it worse
everywhere (dropped).

**4. Full games, earlier versions of the module** (12 games a cell, `results/run2.txt`,
`results/run1_head.txt`; module as of commit 60f7e66 minus the forecast, full plan, sealed bids):
`arena20:sunday40:seq` rank 4.42 -> 2.83 (-1.58 +- 1.89), score +9.7 % +- 10.6 %, customers 368 -> 403, paid 79 % -> 86 %, stores 2.00/2.00;
`strong19:generated:seq` rank 2.42 -> 6.83 (+4.42 +- 2.95), score -19.5 % +- 11.9 %, customers 491 -> 380;
`arena20:default:seq` rank 6.25 -> 8.25 (+2.00 +- 3.79), score -5.2 % +- 22.9 %, stores 1.50 -> 1.33.
The very first version (run1): `arena20:sunday40:seq` +1.8 % +- 11.1 %, stores 2.00 -> 1.83 (two games with one store).

**5. The four real auctions replayed, every seat (79 seats), team tool, lag 0.45 s**
(`$PY experiments/apex_auction/rreplay.py '{"kind":"spicebot","strategy":"enhanced_v3"}' '{"kind":"spicebot","strategy":"apex_predator","set":{"auction_lookahead":true}}' '{"kind":"spicebot","strategy":"apex_predator","set":{"auction_lookahead":true,"auction_selection":false}}' '{"kind":"spicebot","strategy":"apex_predator","portfolio":true}'`).
Mean customers / mean paid, no seat ever without a store, no errors:

| match | real teams | `enhanced_v3` | full plan | shading only | leaders' rule (90 % + bargain) |
|---|---|---|---|---|---|
| game 7 (Sunday40) | 335 / 62,708 | 403 / 80,125 | 355 / 62,835 | 383 / 77,186 | 409 / 92,000 |
| game 12 (Sunday40) | 335 / 62,236 | 532 / 91,642 | 431 / 85,162 | 553 / 80,260 | 388 / 92,000 |
| game 13 (base map) | 335 / 61,857 | 412 / 82,946 | 427 / 90,909 | 412 / 75,089 | 455 / 92,000 |
| game 17 (base map) | 353 / 46,244 | 602 / 90,509 | 447 / 54,463 | 617 / 69,096 | 632 / 92,000 |

Limits: rivals bid as recorded (the tool's only reaction: a rival that loses a store it won comes
back with the same amount on later stores about as good); customers at equal ratings; the game
after the auction is not played.

Our seat ("Byte M3 Pro"), what each rule bought:
game 17: `enhanced_v3` 231 customers at 32,218 (nobody else bid) + 290 at 61,782 (best rival bid 12,647) = 521;
full plan 178 at 1,000 + 245 at 64,135 = 424; leaders' rule 238 at 2,000 + 385 at 90,000 = 623.
game 12: `enhanced_v3` 244 at 44,840 + 298 at 44,244 (rival bids 38,595) = 541; full plan 127 at 3,000 + 309 at 85,000 = 436; leaders' rule 118 at 2,000 + 254 at 90,000 = 372.
game 7: `enhanced_v3` 93 at 18,979 (the at-risk protection, nobody else bid) + 244 at 52,514 = 336; full plan 346; leaders' rule 283 at 90,000 + 127 at 2,000 = 411.
game 13: `enhanced_v3` 173 at 27,765 + 254 at 52,988 = 426; full plan 101 at 10,000 + 341 at 75,600 = 442; leaders' rule 351 at 90,000 + 101 at 2,000 = 452 (the real leaders: 444 to 520 for 88,500 to 91,900).

**6. Simulator, auction only, current code** (`results/alab1.txt`, stopped by the pause after one
line): `arena20:sunday40:seq`, 20 auctions: `enhanced_v3` 1.95 stores, 373 customers, 76,600 paid;
shading only 1.85 stores, 341 customers, 69,700 paid, proxy -6.9 % +- 7.8 % (9 better, 6 worse),
worst decision 10.2 ms. Full plan and leaders' rule on this cell, and `strong19:generated:seq`,
`arena20:default:seq`: NOT measured with the current code.

**7. Decision time**: worst single decision 7 to 10 ms in traces and in the lab (cash grid 20,
6 bid levels, 2 orders); `arena.apex_timing` has not been run.

### Findings that are not written anywhere else

1. **Team count.** The live bot counted the lobby (24 and 27 teams, 20 played). Then
   `_rivals_can_pay` is off and `_first_store_at_risk` is true from round 1, which explains the
   real purchases at 1,516 and 26,596. With the true count `enhanced_v3` replays game 12 at
   541 to 561 customers instead of 361. `auction_playing_teams` fixes it inside the strategy; the
   runtime should also take the team count from the leaderboard during the auction (proposal for
   the coordinator, no runtime code changed).
2. **The first-store protection fires early on maps with two stores per team.** With 20 teams and
   40 stores, `to_come - rival_open_slots < 1` becomes true after the first store nobody buys and
   stays true until we own a store; the adaptive logic then buys the next store at 19 to 24
   thousand even when nobody else bids (game 7: 93 customers for 18,979). My plan knows this
   (`takeover_chances`) and buys a cheap store before it happens. A sound replacement of the
   trigger exists but is NOT implemented: with our all-in bid M, rivals can beat us at most
   `T(M) = sum_i min(slots_i, floor(cash_i / M))` times, so a store is guaranteed while
   stores to come > T(M) + margin, provided we then bid M on every store left. It needs the
   coordinator's consent (the brief: at-risk first stores belong to the existing logic).
3. **Real auctions are not sealed.** About half of the rounds of game 13 ended at exactly the bid
   visible 0.45 s before the end; in the others the late raise was small near the budget limit
   (1 to 9 %) and large at low levels (x2 to x3). Rounds with nothing in view stayed without a bid
   (5 of 5 in game 13). `enhanced_v3` pays its ceiling regardless: 32,218 for a store nobody bid
   on, 61,782 against 12,647. This is the measured gain of "shading only". In the simulator the
   decisive bids come in the last slice, so the learned late share is high and shading has little
   to work with; there it currently costs stores (item 6), to be understood before anything ships.
4. **Why the full plan loses to `enhanced_v3`.** (a) It fills the first slot with a weak cheap
   store (127 customers in game 12, 69 in a generated game) as insurance or because waiting looked
   no better, and that slot is then missing for a second big store. (b) Prices of big stores fall
   during an auction when stores are plentiful or the field is weak (aggressive bidders leave
   after buying; game 17: 290 customers for 12,647 in round 36; generated map: 66-71 thousand
   early, 42-47 later), and comparable sales do not predict that; the forecast of rivals' cash
   (`Forecast`) does not either, because rivals are able but not willing. (c) Quiet rounds are not
   predictable from comparable sales.
5. **Leaders' rule against two medium stores.** With pi credits per customer (about 4,300 to
   4,850) and cash at face value, top store T at 90 % plus bargain b beats two stores m1, m2 at
   30 % each iff `pi (T + b - m1 - m2) > 0.3 x budget`, i.e. iff it has about 6 more customers:
   the budget is worth only about 21 customers, so the choice is almost purely "which pair has
   more customers", and the answer is in the prices. Two top stores are affordable only when top
   stores close under about half the budget (game 12 and 17 from mid-auction, generated maps);
   when they never do (game 13 until the last round, simulated Sunday40) one top store plus a
   bargain wins. The mistake costs are unequal in the replays: waiting for two cheap top stores
   that never come loses about 40 customers (game 13: 412 against 455), going all-in when two
   were affordable loses about 150 (game 12: 388 against 532). On average over the four real
   auctions the leaders' rule is 16 customers BELOW `enhanced_v3` and pays more.
6. `self._worth` (a quarter of what a store earns in the believed 150 ticks) capped my bids on
   simulated prize stores at about 78,000; it is now behind `auction_worth_cap` (off).
7. The cash grid of the plan must be fine (20 steps): the price of a top store sits at the budget
   limit (88 to 91 thousand), and a 10,000 insurance purchase made it unaffordable (game 13 replay).
8. After the merge of 949e05c the simulated auction shows bots their beliefs; cached baseline
   games from before are not comparable for scenario cells.
9. Timing of the live runtime (studied earlier, for hypothesis 4, proposal only): polls every
   250 ms; a bid accepted before about 9.75 s can be answered, one in (9.75, 10.0) s cannot; the
   runtime sends at deadline - rtt(p95 or 150 ms) - 60 ms; our real bids were accepted at 9.67 to
   9.85 s.

### In progress at the moment of the pause (stopped)

* `alab` comparison on three cells (item 6): killed after the first line.
* Two analysis sub-tasks on the four exports were asked to stop and report: (a) what a credit of
  cash at tick 0 and a customer are worth from `teams_by_tick.csv`; (b) per-team bidding rules,
  bid timing, gap between the visible and the final bid, game 7 against game 12. Their scripts
  are in `experiments/apex_auction/real_cash/` and `real_bids/`; whatever they reported before the
  commit is in the section "Sub-task results at pause" at the end of this status, otherwise both
  have to be run again.

### Next steps, in order

1. Finish item 6: `$PY -m alab --b '{"kind":"spicebot","strategy":"apex_predator","set":{"auction_lookahead":true,"auction_selection":false}}' --b '{"kind":"spicebot","strategy":"apex_predator","set":{"auction_lookahead":true}}' --b '{"kind":"spicebot","strategy":"apex_predator","portfolio":true,"label":"portfolio"}' --cells arena20:sunday40:seq,strong19:generated:seq,arena20:default:seq --games 20`.
2. Find why shading loses stores in the simulator: trace `$PY experiments/apex_auction/trace_apex.py arena20:sunday40:seq <game> '{"auction_lookahead":true,"auction_selection":false}'`
   against `trace_v3.py` on a game where the store count differs. Likely cause: with nearly every
   price above the bid in view, the bid is still lowered by comparable sales (blind shading).
   Candidate fix: in shading mode lower the bid only for the share of rounds without a late bid
   (bid just over the bid in view or the ceiling, nothing in between), or require a learned late
   share under a threshold before shading at all.
3. If shading only is then no worse than `enhanced_v3` on every cell, make it the default
   (`auction_lookahead = true`, `auction_selection = false`) and tune `auction_late_share`,
   `auction_late_weight`, `auction_raise_spread` on the replays and on `auction-dev`.
4. Full games on `auction-dev`, 12 to 20 a cell, then once on `auction-confirm`:
   `$PY -m arena.apex_bench` with the cells `arena20:sunday40:seq, openai2:sunday40:seq, pricewar19:sunday40:seq, arena20:generated:seq, strong19:generated:seq, arena20:default:seq, strong19:default:seq, v3copies5:sunday40:seq`, a `par` cell (must print +0.00), the sets `sizes` and `copies` in `seq`, and `@cash50, @cash300, @cap1, @cap3, @round10, @short, @long` and `@fewstores, @manystores` on a generated map: DNQ 0, no errors, no loss.
5. `$PY -m arena.apex_timing --spec '{"kind":"spicebot","strategy":"apex_predator","set":{"auction_lookahead":true,"auction_selection":false}}'` (worst decision under about 20 ms).
6. Full plan (`auction_selection = true`): only if time allows. What it needs: no weak store in
   the first slot unless the protection is about to fire; a price trend (falling prices when
   stores are plentiful); the regime of finding 5 read from the sales so far.
7. Replay table for the coordinator: each rule in a top-four seat, a middle seat and ours, next to
   what the team really did and its result: `$PY experiments/apex_auction/rreplay.py --detail '<spec>' ...` (prints exactly that).
8. Rewrite the four `xfail` tests and add the missing ones; `ruff format` on my files; whole unit
   suite; delete `old_server_export_replay.py`; final report in this file (model, algorithm,
   every measurement, what failed, risks, open questions, what to carry to the next game:
   `RivalModel.sales`, `paid`, `late`).

### Sub-task results at pause

Both sub-tasks reported after the pause commit 16c33ee, each stopped early by the pause; their
reports follow. Neither is reviewed beyond the spot checks named.

#### (a) What a customer and a credit of cash at tick 0 are worth in the four real matches (sub-task report, NOT reviewed by me)

Scripts: `experiments/apex_auction/real_cash/` (`base.py` loader, `reg.py` and `ols.py`
regressions, `curves.py`, `loss.py`, `fam.py`, `early_reg.py`, `rich.py`, `recon.py`; `t*.py` are
scratch checks). Figures marked [hand] were worked by hand from script output and not re-run.
My spot check: its cash at tick 0, customers and scores of game 13 (Diana 1 8,209 / 520.2 /
2,532,588; Andrei 11,479 / 443.8; Byte M3 Pro 78,864 / 254.0) agree with the team's own table.

Definitions: cash0 = 100,000 minus the auction spend (equal to the first row of
`teams_by_tick.csv`, except two teams that won the last round and game 17, whose tick-0 row is
before the auction: there tick 1 confirms it); cl0 = customers at equal ratings when the auction
ends. 71 team results are kept; 8 are dropped (score under 300,000 or no store: g12 Rival Leader,
Sniper, Echipa 14; g13 Bot 6, Bot 7; g17 Stefan 1/2/3).

Regression `score ~ a + pi cl0 + omega cash0` (standard errors in brackets; all are optimistic,
the same owners recur):

| sample | n | pi per customer | omega per credit of cash0 | R2 |
|---|---|---|---|---|
| game 7 | 20 | 5,127 (1,470) | 0.21 (3.58) | 0.53 |
| game 12 | 17 | 5,362 (724) | -6.98 (2.16) | 0.87 |
| game 13 | 18 | 4,418 (977) | -0.33 (3.31) | 0.73 |
| game 17 | 16 | 4,594 (389) | -0.31 (1.38) | 0.94 |
| pooled, match intercepts | 71 | 4,669 (437) | -1.74 (1.36) | 0.77 |
| plus 11 team-family intercepts | 71 | 4,641 (476) | +1.14 (1.62) | 0.83 |
| families with 2+ teams in a match | 41 | 4,571 (670) | +3.60 (3.07) | |

So a customer is worth about 4,400 to 5,000 credits of score over 500 ticks (top-four teams:
median 4,883, range 4,311 to 6,388 [hand]; median team about 4,420 [hand]; our bot 4,436 in game
7, 4,845 in game 12, 3,721 in game 13, 3,633 in game 17). The final-score regressions cannot pin
down cash: omega runs from -1.74 to +3.60 with standard errors of 1.4 to 3.1, because skill is
tangled with spending (the poor starters are mostly the strongest teams, the rich are weak bots).

The start of the game, medians by cash0 group (poor = under 12,000, 16 teams, final ranks 1-20;
rich = 60,000 to 95,000, 10 teams, ranks 7-19):

```
tick          0      1      2      5     10      20      30      40      60     100     150     200     300       500
poor cash   8,122    868  2,938  6,232  6,488   9,322  11,262  15,376  18,189 124,868 236,054 395,395 848,932 1,946,407
poor score  8,122  6,668  8,497 14,329 21,756  35,466  56,970  86,544 139,219 262,553 408,698 591,168 993,048 1,959,407
rich cash  82,710 82,172  2,622 13,641 22,258  41,326  57,264  75,250 110,336 202,377 297,356 415,142 563,372   866,072
rich score 82,710 82,172 70,663 74,649 81,412 105,110 118,530 152,110 184,027 271,812 364,739 455,768 589,786   871,444
```

Profit per customer per tick in the windows t1-10 | 11-30 | 31-60 | 61-150 | 151-300 | 301-500,
with prepaid contracts at full value: poor 3.88 | 5.80 | 6.91 | 7.37 | 8.92 | 11.81; rich
5.39 | 8.69 | 7.94 | 7.62 | 5.94 | 5.20; the 39 teams in between 5.94 | 7.23 | 8.10 | 8.28 | 8.65 |
10.01. Units sold per customer per tick: poor 0.21 | 0.51 | 0.68 | 0.77 | 0.76 | 0.72; in between
0.48 | 0.66 | 0.76 | 0.79 | 0.77 | 0.66. Poor starters sell about half the others' volume for ten
ticks (at a price about 14 higher), a quarter less to tick 30, a tenth less to tick 60, the same
from tick 61.

What the slow start costs: against its own later rate a poor starter loses a median 21,814 by
tick 60 and 79,117 by tick 100; teams in between lose 16,704 and 37,280 on the same yardstick, so
the part due to cash is about 5,000 by tick 60 and 40,000 by tick 100. Direct regression (n=70)
of profit per customer by tick T on cash0 per customer, with match intercepts and the team's own
later rate: +0.04 (0.02) by tick 10, +0.13 (0.05) by tick 30, +0.19 (0.09) by tick 60, +0.36
(0.16) by tick 100, in credits of score per credit of cash. Split at 45 credits of cash per
customer (about 18,000 for 400 customers), with family intercepts: below it +2.45 (1.40) by tick
60 and +6.20 (2.26) by tick 100; above it +0.16 (0.12) and +0.25 (0.20). Poor starters hold 13 to
26 credits per customer.

Its answer: a credit of cash at tick 0 keeps its face value and adds 0.19 to 0.36, so about 1.2
to 1.4 overall, clearly more for the first credits above a start under about 18,000 and close to
1 beyond. Smallest cash0 that still finished in the top four: 5,116 (g7), 9,839 (g12), 8,108
(g13), 15,695 (g17).

What rich starters did with their cash: 97 % of it went into contracts at ticks 0-1, but long
ones (32.5 ticks against 5.7 for poor starters); cash then piled up (mean cash over ticks 0-30:
30,512 against 2,790). It bought fewer cancellation penalties (3,410 against 20,309 in ticks
0-60) and no better start than the teams in between.

Stalls among the 16 poor starters: 13 served all demand in ticks 2-30. g7 Octabot (7,000) was
cash-starved: 34 % of demand served in ticks 2-30 and 1.0 to 1.8 per customer per tick up to tick
150 against 7.7 after (Octabot 3 and 4, with 51-53 thousand, earned 6.2 to 9.6 in those windows).
g17 "pi" (9,000) served 71 %. g7 Stefan 2 (533) placed no order until tick 222. Our own bot had
its slowest starts in its low-cash games (profit per customer by tick 60: 184 at 12,741 and 143
at 15,829, against 387 to 627 at 43 to 79 thousand), but the bot differed between matches.

What this says about the module's valuation (my reading, not yet tried): the 4,304 credits per
customer in use (`auction_customer_worth` 0.9) match our own bot (3,633 to 4,845) and sit under
the leaders (4,900). The working-capital premium is real but its zone is narrower in the real
matches than the one I measured for `enhanced_v3` in the simulator: it ends near 18,000 (about
45 credits per customer), not 35,000, with a marginal worth of roughly 3 to 7 inside it and about
1.2 beyond. Values to try: `auction_capital_ticks` about 1.3 instead of 2.5,
`auction_capital_worth` about 6 instead of 10. A start under about 7,000 is dangerous whoever
plays it (Octabot, Stefan 2).

Caveats it gives: 4 matches, 3 maps, 71 results, owners recurring, so observations are not
independent; a family is an owner name, not the same code; games 7, 12 and 13 lack every fifth
tick and their snapshots fall inside a tick; most teams price to clear their stock, so "share of
demand served" rarely shows a shortage. Not done: the curves of the individual top-four teams, a
script check of the [hand] figures, standard errors clustered by family.

#### (b) Rival bidding in the four real auctions (sub-task report, NOT reviewed by me)

Scripts: `experiments/apex_auction/real_bids/` (`lib.py` loader; `rounds.py g7|g12|g13|g17` prints
the round tables; `prices.py`, `quiet.py`, `timing.py`, `item5.py`, `sunday.py`, `families.py`,
`teams.py`). I checked a dozen of its figures against my own replay traces and the game 13 tables
(Diana's 88,039 / 88,088 / 91,358 / 93,417 / 84,863, Stefan 2's 95,312, the 35,750 / 25,700 /
70,000 fixed bids, 21,542 in the last round of game 13) and they agree; nothing else is verified.
Its per-team rules are its reading of the bid lists, not fitted models.

Data: 4 matches x 40 rounds, 20/20/20/19 teams, 762/227/402/112 = 1,503 bids. Only accepted bids
are stored, so a bid that was too low leaves no trace. Smallest bid 1, smallest raise 1. "Top" =
the best 10 stores of a map by customers (two-zone, except one in game 13), "rest" = the other 30.

Prices, median winning bid by third of the auction (rounds 1-13 / 14-27 / 28-40):

| match | top stores (n) | runner-up on top stores | top: median, min-max | rest | rest sold: median (mean) | rest without a bid | rest under 1k / 5k / 25k |
|---|---|---|---|---|---|---|---|
| g7 | 76,385 (3) / 62,226 (4) / 60,663 (3) | 75,422 / 55,349 / 41,326 | 68,862, 45,127-95,312 | 7,966 / 5,924 / 23,750 | 13,730 (20,369) | 2 | 1 / 8 / 16 of 28 |
| g12 | 67,002 (4) / 47,393 (5) / 15,515 (1) | 63,750 / 38,595 / 11,525 | 59,002, 15,515-84,863 | 1,516 / 32,740 / 8,117 | 10,700 (23,990) | 1 | 3 / 9 / 19 of 29 |
| g13 | 88,039 (3) / 77,827 (3) / 67,500 (4) | 82,415 / 77,000 / 60,000 | 79,447, 21,542-91,358 | 3,654 / 9,262 / 20,312 | 10,488 (18,854) | 4 | 7 / 11 / 19 of 26 |
| g17 | 70,000 (5) / 39,818 (2) / 67,642 (3) | 55,710 / 3,406 / 12,848 | 68,070, 11,139-93,417 | 5,070 / 17,506 / 50 | 4,481 (13,974) | 10 | 8 / 10 / 15 of 20 |
| all | 76,385 (15) / 61,994 (14) / 65,000 (11) | 70,000 / 48,154 / 41,326 | 68,862, 11,139-95,312 | 6,775 / 22,022 / 10,700 | 8,960 (19,764) | 17 | 19 / 38 / 69 of 103 |

* Two-zone stores (47 rounds): median 65,000, quartiles 48,576-79,447. One-zone (113): median
  5,990, quartiles 351-24,018. Rank correlation of price with customers per match: 0.78, 0.53,
  0.85, 0.63.
* Cheap top stores: none under 5,000; 5 of 40 under 25,000 (g12 r26 20,106 and r37 15,515; g13 r40
  21,542; g17 r21 11,139 and r36 21,052), four of them from round 26 on.
* Prices fall as the spenders are served. Median price of a top store by the number of teams
  with a free slot and at least 85,000 when the round opened: 15 or more teams 78,726 (n 12, min
  62,513); 10-14: 77,827 (n 7); 5-9: 68,070 (n 14, 11,139-90,075); 0-4: 48,681 (n 7, max 67,724).
  By the number of teams that had already bid 50,000 or more on an earlier top store and still
  had a slot: 4 or more 77,827 (n 11, min 54,451); 2-3: 64,780 (n 17); 0-1: 35,007 (n 8,
  11,139-83,627). But 13 of 36 top rounds were won by a team that had shown under 25,000 before,
  and the price beat every amount shown so far in 16 of 36: past bids bound willingness poorly.
* Quiet rounds (no bid or under 5,000): 10/10/15/20 of 40 per match. By rank of the store: best
  ten 0 of 40, 11-20: 8 of 40, 21-30: 23 of 40, 31-40: 24 of 40. Two-zone 1 of 47, one-zone 54 of
  113. Slots and cash of the rivals did NOT predict them (18/33, 13/33, 17/35, 7/19 by number of
  teams with a slot and 50,000). The standing bid did: a rest store with under 5,000 standing
  2 s / 1 s / 0.45 s before the end finished under 5,000 in 55/99, 55/89, 55/71 rounds and at
  25,000 or more in 20/99, 13/89, 5/71. In g17 a quiet round followed a quiet one 15 of 19 times
  (other matches 3/10, 4/9, 7/15).

Timing, seconds before the end of the round (every round lasted exactly 10.000 s; the next one
opens about 250 ms later, in 28 of 156 cases within 10 ms):

| bids | n | q5 | q25 | q50 | q75 | q95 | last 0.12 s | 0.25 s | 0.5 s | 1 s | 2 s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 1,503 | 0.32 | 3.30 | 6.46 | 8.65 | 9.88 | 1.2 % | 4.2 % | 10.6 % | 16.8 % | 20.7 % |
| winning | 143 | 0.09 | 0.20 | 0.34 | 0.99 | 8.73 | 11.2 % | 37.8 % | 64.3 % | 76.9 % | 83.9 % |
| winning, top stores | 40 | 0.03 | 0.20 | 0.34 | 1.73 | 8.72 | 17.5 % | 32.5 % | 70.0 % | 72.5 % | 75.0 % |
| winning, 25,000 or more | 69 | 0.09 | 0.24 | 0.35 | 1.00 | 7.65 | 14.5 % | 29.0 % | 62.3 % | 75.4 % | 84.1 % |

Per match: median lateness of the winning bid 0.40 / 0.24 / 0.40 / 0.53 s; share inside the last
0.25 s 36.8 % / 61.5 % / 38.9 % / 6.7 %. Latest accepted bids: 0.001 s (Stefan 2, g7 r2, 95,312),
0.002 and 0.006 s (g13 r6), 0.023-0.026 s (Stefan 1, three times); in g17 0.174 s. No bid is
stamped after a round's end.

A bidder who looks 0.45 s before the end and whose bid lands 0.12 s before it:

* The final highest rival bid was above what was in view in 84 of 143 rounds with bids (59 %;
  per match 22/38, 32/39, 19/36, 11/30); in 10 of those nothing was in view.
* Size of the gap: q10 602, q25 1,273, median 7,298, q75 21,077, q90 35,598, max 68,215. Relative
  to the bid in view (74 rounds): q10 7.4 %, q25 15.9 %, median 68.3 %, q75 237.5 %. Top stores
  (24 of 40 moved): q25 6,195, median 12,234, q75 24,478, q90 36,564; relative q25 9 %, median
  29 %, q75 70 %, q90 114 %. Rest (60 of 103 moved): q25 851, median 3,954, q75 15,788, q90 27,276.
* A rival bid landed in the last 0.12 s in 16 of 143 rounds (g7 5, g12 7, g13 4, g17 0; top
  stores 7 of 40) and raised the high every time: Stefan in 10, Echipa 3, Octabot 2, Diana 1.
* Adding 10 % / 25 % / 50 % / 100 % to the bid in view on a top store covered the final price in
  23 / 27 / 29 / 36 of 40 rounds (16 of 40 did not move at all).

What this says about the module's settings (my arithmetic on the quantiles above, not yet tried):
the share of rounds with a late rival bid is about 0.6 (prior `auction_late_share`, now 0.5; per
match 0.58, 0.82, 0.53, 0.37, so it must be learned during the auction); of the 27 rounds with
nothing in view, 10 got a late bid (0.37); a Pareto tail `x^(-1/s)` for the raise over the bid in
view fits the relative quantiles with s about 0.75 (`auction_raise_spread`, now 1.0), and raises
on top stores are much smaller (median 29 %) than on the rest. Hypothesis 4: 11 % of the winning
bids, and Stefan's every time, land after 9.88 s; a final call that lands at 9.88 s would have
been answered in none of these rounds and beaten by a later bid in 16 of 143.

Bidding rules by team family (names are all the identity there is; lateness = seconds before
the end of the round):

* Stefan 1/2 (g7, g12, g13; no bid in g17): one bid a round, 0.001-0.114 s before the end, 10 of
  11 won. Top store first at 66-95 % of cash (76,385; 95,312; 69,225; 66,309; 77,827; 81,067),
  about 261-277 credits per customer; second store at 77-78 % of the remaining cash three times.
* Diana 1/2/3 (g12, g13, g17): 44 bids, never earlier than 1.74 s, median lateness 0.52 s. On a
  top store with a rival bid of 74-86 thousand standing: 84,863 / 88,039 / 88,088 / 91,358 /
  93,417, that is 7-15 % above it and 85-93 % of cash, 5 of 5 won. With at most 16,000 standing
  (g17): 66,447 / 67,642 / 68,498 = 73-75 % of cash. Second store mostly 27-35 % of the remaining
  cash (3,292-3,777 of about 11,900). Order: expensive first in g12 and g13, cheap first in g17.
* Ioan 1/2 (g7, g12): one bid a round at 0.24-0.42 s. Contested two-zone stores at 6-28 % above
  the standing bid and 45-60 % of cash; uncontested 2,816-8,985.
* Andrei (g7, g12 as four bots, g13): a ladder from the first second, a raise about every 0.53 s
  of 1.3-1.75 times the standing bid, so its limit shows 7 s or more before the end: 60-68
  thousand in g7, 62-83 in g12, 82-88 in g13 (four lost to one later bid, 88,029 won).
* Octabot (g7, g12): a raise at about 0.7 s (+3-12 %), sometimes a final at 0.10-0.21 s; cheap
  store first; top-store limit 90,075 in g7 but 45,851-47,393 in g12.
* Erikobot 1/2 (g13, g17): 2 credits at about 0.75 s when nobody has bid, otherwise +6 % over the
  standing bid at 0.73-0.77 s and a final raise of +16-28 % at 0.15-0.18 s.
* Fixed bots under three names (House in g7, Bot N in g13, Greek letters in g17; identity
  inferred from amounts and timing): 35,750 at 0.98 s from round 18-19 and 25,700 from round
  27-29 on any store; 70,000 at 0.33 s on a top store, then 21,000; 1 credit at 0.97 s then a
  raise at 0.45 s; ladders with a visible limit (about 50,000, 53-54,000, 55,000, 65,000, 38,457,
  83,565-85,506); 75,422 at 0.34 s; 76,000 at 1.47 s.
* Echipa 13/14 (all four), Sniper, Q Jumper, Rival Leader: different in every match.
* Same in every match they played (learnable from one game to the next): Stefan's timing and
  size, Ioan, Erikobot, the fixed bots, the shape of Andrei's ladder, Diana's timing and her 7-15 %
  over a high standing bid. Changed: Echipa, Sniper, Q Jumper, Rival Leader, Octabot's limit,
  Andrei's limit, Diana's order of purchase.

Game 7 against game 12 (same map, different round order): rank correlation of the winning bid by
store 0.60 (0.62 over the 37 sold in both). Top ten: mean 68,384 against 54,902, correlation
inside the class 0.04, 8 of 10 within a factor two. Other 30: mean 19,011 against 23,190,
correlation 0.40, 12 of 30 within a factor two. The same store: #34 (283 customers) 76,385 in
round 3 against 15,515 in round 37; #25 90,075 against 20,106; #19 (117 customers) 18,499 against
78,962. So what a store closed at in one game says little about the next; what a class of store
costs and how each family bids says more.

Counts against the recorded bids only (no reaction modelled):

1. On a top store, 70,000 was above every recorded bid in 21 of 40 rounds, 80,000 in 28, 85,000
   in 33, 90,000 in 36, 93,500 in 39 (the highest bid ever recorded is 95,312). Rounds 1-13:
   70,000 wins 5 of 15, 85,000 wins 11 of 15. Rounds 28-40: 70,000 wins 8 of 11, 25,000 wins 3 of 11.
2. On the other 30 stores, 5,000 was above every recorded bid in 55 of 120 rounds, 10,000 in 71,
   15,000 in 77, 25,000 in 86. On a one-zone store with under 5,000 standing 0.45 s before the
   end, 5,000 won 54 of 69 and 10,000 won 60 of 69.
3. Final score against customers bought: rank correlation 0.66 / 0.74 / 0.39 / 0.95; against cash
   kept -0.35 / -0.51 / -0.62 / -0.67; mean final rank with a top store 7.8 / 6.6 / 8.6 / 6.2,
   without 13.2 / 14.4 / 12.4 / 13.4 (confounded by how well each bot plays afterwards).

Not done by the sub-task: fitted formulas for the bid sizes of Stefan and Diana; a second check
of the per-family wording; any model of how these teams would react to a new bidder.
