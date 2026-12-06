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

(nothing received before the commit unless text follows here)
