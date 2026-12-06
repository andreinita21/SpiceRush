# Real-field clones (`realfield`): status, commands, forensics

Opponent group `realfield` (`src/spicebot/sim/opponents/realfield.py`): simulator opponents that play like
the real teams met on the teams' practice server, built from the full server exports of five practice
matches (`battles/exports/<match>/`). Branch `apex-realfield`, worktree
`/home/razvan/SpiceRush-wt/apex-realfield`.

## STATUS (2026-12-06 07:05; task 2: the late auction, the Dianas' top store, the bias; until 08:30)

**In one line:** the simulated late auction (rounds 27-40) now closes at 0.72-0.97 of the real prices in the
five games (before: 0.47-0.75); in game 20 the whole auction is now within 3% of the real one block by block;
game 13 is only partly fixed (0.72 late, see "what failed"). A customer in the simulated auction still costs
**4-14% less** than in the real one (per cell below): auction modules should discount what they measure by that.

### 1. The late buyers: timing rules read from the bid logs

Tool: `experiments/realfield/timing.py [game ...] [--team name]` prints, for every team, every round it bid
in: the store (share of the best store, zones), what it held and had, its highest accepted bid as a share
of its cash, the second of the round of its first and last bid, the visible price before its first bid, and
who won at what. (The server logs accepted bids only: a bid under the visible price is invisible.)
`experiments/realfield/bidders.py` counts the teams bidding per round, real against simulated.

| kind | first store: what it waits for, its most | second store: when, its most | evidence |
|---|---|---|---|
| Diana (13) | from round 1, every store of 0.88 of the best and up, sealed at 8.9-9.9 s: 85-93% of cash | right after, 27-32% of the rest on stores of 0.34 and up | rounds 9, 10, 20 at 88-91%; rounds 21, 23 at 3.8k |
| Diana (17, 20) | a start of its own (section 2), then every store of 0.8 and up (0.7 from 80% of the rounds): 85-93% before mid-auction, **66-82% after** (rounds 34-39: 66,447 67,642 76,230 76,160 70,598) | the cheap store usually comes first: before 15% of the rounds 0.004-0.9% of cash, then 3.5-17% | 6 Dianas, 25 small bids |
| Echipa 13 | answers every rival bid up to 60-84% on top stores (always outbid by late sealed bids); one-zone stores at 12-20% from 3/4 of the auction (game 20: none before round 30) | 15-37% of the rest | games 13, 17, 20; game 17's silence until round 34 is not modelled |
| Bot 3 (Mace, pi) | 70,000 at 9.66 s on two-zone stores, one-zone stores of 0.47+ only from round 33 of 40 (its 70,000 would have shown in round 31) | 70% of the rest (21,000) | it waits for nothing: richer bids beat its fixed 70,000 until round 33 |
| Bot 4 (omega) | ladder from 200 (x1.28-1.42) to 65,000 on two-zone stores, one-zone stores from round 33 | 50% of the rest (17,500, rounds 37-40) | won round 36 at its cap |
| Bot 6 | ladder to 55,000 on stores of 0.47+ in 4 rounds of 5 | 50% of the rest, the next round (22,500) | 12 rounds lost to higher bids, won round 37 |
| Bot 7 | ladder from 500 (x1.35) to 38,457 on stores of **0.5+** in two rounds of three (8 of 12; none of the seven 0.47-0.49 stores) | the same ladder | won rounds 39, 40 at 21,542 |
| Erikobot | on **two stores in five of 0.45 of the best and up, never on smaller ones** (11 of its 12 priced bids were on such stores; both Erikobots in round 17 of game 13), x1.01-1.10 of the visible bid at 9.2-9.5 s, x1.01-1.28 at 9.8 s, up to **75-93% of cash** (its 92,000 in round 1 of game 20 = 1.084 x Diana 2's 84,863, placed at 9.47 s); 2 credits on unbid stores | a third of the rest | before: 40% of all stores, cap 78% (bought by round 6, real round 15) |
| Andrei (13, 17), kappa (20) | ladder caps from the openings: Andrei/alpha 0.73-0.91 of cash on stores of 0.75+ (0.30-0.40 below and in the first rounds); **kappa its own: 0.73-0.78**, 0.14 on a one-zone store from a third of the auction | **mostly late**: before 0.65 of the auction caps 0.2-0.53 in one round in ten, from 0.65 on 0.74-0.81 in most rounds (15 second-store openings) | before: one fit for the three, clipped at 0.91, so Andrei won a top store by round 18 (real 28) and kappa won one (real: none) |
| Stefan | a cap of its own per team, **69-86% of cash** (69,225 ... 85,230), sealed in the last 250 ms; Stefan 1 and the game-13/20 Stefans only on stores of 0.75+ (all their first stores were); Stefan 2 of game 20 silent until round 30, then the first store | after a wait of its own, **0.15-0.97 of the auction** (observed 0.17 0.30 0.38 0.78 0.82 0.97), 60-89% of the rest | before: always 85% and a second store from 0.3 |
| others of game 20 | Wildcard2: silent until round 21, then 74%; beta: 45-48% on top stores, one-zone stores only from round 31; Sniper: two-zone stores of 0.68+ only (assumption: any store of 0.4+ if still without one in the last 15%) | | |

The rule kinds of game 13's bots (fixed caps, no waiting) mean their late purchases are a consequence: they
buy late only when every richer team has outbid them before. That is what the simulated field must provide.

### 2. The Dianas' choice of top store

Game 13 shows a rule (from round 1, stores of 0.88+; the three passed over the 0.84 and 0.80 stores and took
rounds 9, 10, 20). Games 17 and 20 do not: their Dianas passed over top stores they would have won (0.95 in
round 9 of game 17; 0.80-0.81 in rounds 11 and 22 of game 20, where their bid would have been logged) and
took others, some late. **For the Dianas of games 17 and 20 the choice is therefore a distribution, not a
rule**, fitted to where they ended up: each starts bidding on top stores at once with probability 1/3, else
from a point drawn uniformly in 0.3-0.85 of the rounds. Where they end up, real order, 30 auctions
(`realfield-confirm`): game 17 top store at 0.52 of the auction (real 0.54), game 20 at 0.58 (real 0.67),
97-100% of them get one (real all six); game 13 (the rule) 0.35 (real 0.30), 100%. (Game 12's Dianas are an
older version with no top-store rule; unchanged.)

### 3. The bias, per cell (for the auction modules)

**How much cheaper a customer is in the simulated auction than in the real one** = 1 - (credits per customer
in the simulation / in the real game), customers counted at equal ratings once the auction is over, all
stores, 30 auctions per cell in a random order of the stores (as the cells play), seed `realfield-confirm`,
mean +- 95%. Our seats are played by the bots that sat there in the real game.

| cell | match | customers cheaper in the simulation (all rounds) | rounds 27-40 only | clones' stores only | real order of the stores (all rounds) |
|---|---|---|---|---|---|
| `real20` | game 12 | **13%** (ratio 0.868 +- 0.016) | -9% (1.094 +- 0.057: dearer) | 14% | 17% (0.834) |
| `real13` | game 13 | **10%** (0.902 +- 0.017) | 19% (0.809 +- 0.052) | 13% | 10% (0.896) |
| `real17` | game 17 | **4%** (0.959 +- 0.037) | -9% (1.088 +- 0.147, wide) | 7% | 4% (0.964) |
| `real20b` | game 7 | **14%** (0.864 +- 0.014) | 21% (0.791 +- 0.039) | 12% | 13% (0.874) |
| `realg20` | game 20 | **6%** (0.939 +- 0.015) | 8% (0.919 +- 0.054) | 6% | 2% (0.981) |

To discount: multiply a credits-per-customer measured in a cell by 1 / ratio (1.15, 1.11, 1.04, 1.16, 1.06).
The ratios come from one real game per cell: the real game is one draw, the interval covers only the
simulation's spread. Before this task (same measure, random order): 0.880, 0.930, 0.961, 0.873, 0.934 (all
rounds), 1.036, 0.781, 1.011, 0.741, 0.649 (rounds 27-40).

### 4. Simulated against real, by block of rounds, real order of the stores (30 auctions, `realfield-confirm`)

**Fit on games 13 and 20** (dev seeds; every free number above judged on their simulated-vs-real closing
prices and bidders per round). **Check on games 12, 7 and 17**, not used for any choice, with two
exceptions stated here: the timing rules were read from the bid logs of every game a kind played in
(Stefan's second-store wait from games 7, 12, 20; Andrei's second-store caps include alpha of game 17; the
Dianas' small bids from games 17 and 20), and the Diana distribution uses games 17 and 20 by design (task 2).
I looked at game 17's round table once midway, to understand, and changed nothing for it.

Closing prices summed (thousands), real / simulated before -> after (ratio after); customers per 1,000
credits real / before -> after; whole auction credits per customer sim/real before -> after; same winner
as the real one, share of rounds before -> after.

| game | role | rounds 1-10 | rounds 11-26 | rounds 27-40 | cust. per 1,000 cr. 1-10 / 11-26 / 27-40 | all rounds | same winner |
|---|---|---|---|---|---|---|---|
| 13 | fit | 358 / 377 -> 381 (1.06) | 406 / 421 -> 387 (0.95) | 473 / 320 -> 341 (**0.72**, before 0.68) | 5.20 / 5.07 -> 5.03; 5.76 / 6.28 -> 6.90; 5.29 / 6.70 -> 6.19 | 0.904 -> 0.896 | 0.18 -> 0.26 |
| 20 | fit | 348 / 447 -> 336 (0.97) | 371 / 431 -> 372 (1.00) | 432 / 203 -> 420 (**0.97**, before 0.47) | 5.92 / 4.64 -> 6.07; 5.99 / 6.15 -> 6.24; 5.62 / 9.74 -> 5.57 | 0.940 -> 0.981 | 0.14 -> 0.31 |
| 12 | check | 265 / 264 -> 260 (0.98) | 774 / 659 -> 603 (0.78) | 205 / 153 -> 176 (**0.86**, before 0.75) | 6.33 / 6.44 -> 6.61; 4.12 / 4.94 -> 5.38; 8.92 / 11.36 -> 9.90 | 0.865 -> 0.834 | 0.26 -> 0.23 |
| 7 | check | 386 / 356 -> 350 (0.91) | 429 / 407 -> 406 (0.95) | 440 / 320 -> 340 (**0.77**, before 0.73) | 4.67 / 5.09 -> 5.17; 5.53 / 6.46 -> 6.41; 5.75 / 7.06 -> 6.73 | 0.864 -> 0.874 | 0.11 -> 0.11 |
| 17 | check | 297 / 342 -> 290 (0.98) | 361 / 378 -> 386 (1.07) | 220 / 123 -> 170 (**0.77**, before 0.56) | 6.16 / 6.33 -> 7.47; 7.73 / 8.84 -> 7.85; 9.44 / 9.68 -> 8.79 | 0.960 -> 0.964 | 0.26 -> 0.24 |

Rich teams still without a store (50,000+) at rounds 11 / 27 / 34, real -> simulated now: game 13 13/6/3 ->
12.9/5.0/2.6; game 20 12/4/1 -> 11.7/4.9/2.2; game 12 11/3/1 -> 12.0/3.3/1.9; game 7 12/4/1 -> 13.3/3.8/2.2;
game 17 13/7/5 -> 11.3/4.7/4.6. Teams bidding per round in blocks 1-10 / 11-26 / 27-40 (`bidders.py`, 10
auctions): game 20 real 4.1 / 1.6 / 2.0, simulated 4.2 / 2.0 / 2.0 (before 4.4 / 2.8 / 1.2); game 13 real
3.5 / 2.6 / 2.4, simulated 4.9 / 2.6 / 1.6 (the answerers Echipa 13 / 14 bid in about twice as many early
rounds as in the game). Game 13 with our two seats replaying their real bids (`RF_SCRIPT_OURS=1`): rounds
27-40 at 0.69 +- 0.05 of the real closing prices, all rounds 0.875 per customer: our seats are not what keeps
game 13's late auction soft.

Whole games (`lineup_check.py`, 4 games each, scores of places 1 / 4 / 10 simulated / real): real20 1.01 /
0.94 / 0.90 (before 0.96 / 0.91 / 0.86); real13 0.87 / 0.97 / 1.24 (0.95 / 0.93 / 1.18); real17 0.89 / 1.00 /
0.95 (0.91 / 1.02 / 0.96); real20b 1.06 / 1.11 / 1.05 (1.17 / 1.07 / 1.07); realg20 1.06 / 0.95 / 0.93 (1.00 /
0.94 / 0.89). Our seats: `enhanced_v2` 1.12 of its real score in real20 (445 customers against 371; before
1.16, 498), 1.34 in real20b (510 against 390; before 1.30); `gpt62_apex_v2` 1.28 in real13 (before 1.15);
`gemini_plan` 1.05 in real17 (before 0.97). Four games each: these move by +-0.1 between runs.

### What failed, what I am unsure of

- **Game 13's late auction is only partly fixed** (0.72 of the real closing prices in rounds 27-40, before
  0.68; customers 19% cheaper there in random order). What is left: in the game Bot 6 stayed without a store
  until round 37 because late snipers took the mid stores it laddered on (our `Byte M3 Pro` at 9.8 s in round
  12, both Erikobots at 9.8 s in round 17), so it bought at 55,000 and 22,500 in rounds 37-38 and pushed Bot 4
  to its 65,000 cap in round 36; in the simulation Bot 6 buys by round 22 on average and Bot 7 ends with one
  store (real two at 21,542). Andrei still takes its top store in round 18 on average (real 28: it lost rounds
  9, 10, 16 and 20 to bids just over its caps). Our own seats buy earlier than in the game (rounds 1, 3 instead
  of 12, 13), but replaying their real bids leaves rounds 27-40 at 0.69, so they are not the cause.
- Game 12 (check) got cheaper in the middle block (0.85 -> 0.78 of the real closing prices): the old Stefan
  second-store wait (0.3 of the auction) had been fitted on game 12; the new wait is a draw (0.15-0.97). The
  share of same winners there fell from 0.26 to 0.23.
- Game 17 (check): rounds 27-40 are now dearer per customer in the simulation than in the game (1.15-1.23,
  interval +-0.13-0.20): the game-17 field bought few late stores, most of them nearly free.
- The Sniper fallback (any store of 0.4+ when still without one in the last 15% of the rounds) is an
  assumption: the real Sniper always had its first store by then; without it the Sniper clone of game 20 ended
  storeless in all four whole games.
- Echipa 13 / Echipa 14 (answerers) still bid in about twice as many early rounds as in game 13 (50
  openers and small raises); they move small prices only.
- The Erikobot rule (two stores in five of 0.45+) gives it more purchases at 30-70 thousand than in the
  games in some seeds (game 13: 38-40 thousand paid on average against 33 and 72 thousand real).
- The bias numbers assume the cells' own bots in our seats; with another bot in the focus seat the field's
  prices move with it.

### Defaults changed (all in `realfield.py`)

Erikobot keen 0.4 on any store -> 0.4 on stores of 0.45+ only, cap 0.78 -> 0.75-0.93; Andrei first-store caps 0.73-0.91 (q >= 0.75) and the late
second store; new clones `real_kappa`, `real_beta`, `real_stefan2_20`, `real_wildcard2_20`,
`real_echipa13_20` (game 20 seats now: kappa, beta, Stefan 2, Wildcard2, Echipa 13); Stefan per-team cap
0.69-0.86, top stores only for Stefan 1 / Stefan 13, second-store wait 0.15-0.97; Diana top share 0.85-0.93
before mid-auction, 0.66-0.82 after; Diana 17/20 start distribution, probes by time; Echipa 13 late one-zone
and second-store caps; Bot 3 / Bot 4 one-zone from round 33; Bot 7 stores of 0.5+, join 0.67; Bot 8 keen
0.5 -> 0.8; Sniper two-zone 0.68+ and the fallback. 54 clone classes. Shop unchanged.

## Status after the first task (2026-12-06 05:30; its auction and whole-game numbers are superseded by the section above)

### Cells that exist and play (all SEQUENTIAL, 10 s rounds, 500 ticks; set `real` of `arena/apex_bench.py`)

| cell | match it mirrors | seats | focus seat stands for | shop: clone / real score, top four (median of all) | auction (10 auctions) | whole games: places 1 / 4 / 10 sim / real; our seat |
|---|---|---|---|---|---|---|
| `real20:sunday40:seq` | game 12 | 18 clones + SpiceBot `adaptive` + focus = 20 | Byte M3 Pro (`enhanced_v2`, 7th) | 0.97 0.95 1.06 0.89 (0.98) | clones pay 0.86 of the real total; `enhanced_v2` gets 498 customers, 371 on the server | 0.96 / 0.91 / 0.86; `enhanced_v2` 1.16 of its real score, place 3.8 (real 7) |
| `real13:practice13:seq` | game 13 | 18 clones + `gpt62_blackout_v2` + focus = 20 | Byte M3 Pro (`gpt62_apex_v2`, 11th) | 0.97 1.15 1.03 1.10 (1.09) | 0.90; top four 513 / 510 / 445 / 527 customers against 520 / 507 / 444 / 449 | 0.95 / 0.93 / 1.18; `gpt62_apex_v2` 1.15, place 12.5 (real 11) |
| `real17:practice17:seq` | game 17 | 15 clones + 3 idle seats + focus = 19 | Byte M3 Pro (`gemini_plan`, 14th) | 0.94 0.95 0.92 1.00 (1.00) | 0.95; Echipa 13 misses its 83,627 top store (343 customers against 479) | 0.91 / 1.02 / 0.96; `gemini_plan` 0.97, place 14.8 (real 14) |
| `real20b:sunday40:seq` | game 7 | 19 clones + focus = 20 | Byte M3 Pro (`enhanced_v2`, 5th) | 0.95 0.88 1.03 0.98 (1.02) | 0.85; `enhanced_v2` 516 customers against 390 | 1.17 / 1.07 / 1.07; `enhanced_v2` 1.30, place 3.0 (real 5) |
| `realg20:practice20:seq` | game 20 | 19 clones + focus as a 20th team (no bot of ours played) | nobody | 1.04 0.91 0.93 0.96 (0.99) | 0.94; Stefan 1 343 customers against 430 | 1.00 / 0.94 / 0.89; `enhanced_v3` as 20th team: place 4.0 |

Set `realpar` holds the same five line-ups with ZONE_PARALLEL auctions: **an extrapolation**, the real teams
never played one (the clones keep their per-round timing and amounts inside a zone lot). They play legal
games (tests), nothing about them is validated.

"Shop fidelity" = clone score / real score at tick 500 when every store goes to its real owner and every team
starts with its real cash (`experiments/realfield/replay.py`, 3 games, seed `realfield-confirm`); "auction
fidelity" = 10 simulated auctions in the real order of the stores (`experiments/realfield/auction_check.py`,
seed `realfield-confirm`). A whole line-up game combines both errors. Per-team tables below
("Validation").

**What to keep in mind when using these cells (honest summary):**
- The shop is close: top-four clones end within -15% / +15% of the real score in every match (18 of 20 within
  +/-11%), and the clones of the top teams reproduce what the exports show: 100% of units at list <= cheapest
  + 1 for Diana, 67-100% for the Andrei kind (real 67-100%); unit cost per unit sold 18.97-20.63 against
  18.74-20.33 for the top four (Ioan 1 of game 12 excepted: 21.66 against 21.38, it bought at 21); mean price
  within 1 credit (30.1-35.2 against 30.8-35.1); the low early price and the late rise (Andrei 30% of game 12:
  31 from tick 50, 32 at 150 ... 35 at 450, the real path to the credit; Diana 27 until a third of the game,
  then a ramp to 40-41). The one top store plus a near-free second is what the clones of Diana (games 13, 17,
  20) and Andrei (games 13, 17) buy when the simulated auction lets them (see the auction caveat).
- The auction is softer than the real one. In every match the clones spend 0.85-0.95 of what the real field
  spent, almost all of the shortfall in the last third of the auction (sum of closing prices in rounds 27-40:
  real 205 / 473 / 440 / 220 / 432 thousand, simulated 152 / 325 / 304 / 115 / 186 thousand in games 12 / 13 /
  7 / 17 / 20), and our own bots get more customers in the simulated auction than they did on the server
  (`enhanced_v2`: 498 against 371 in game 12, 516 against 390 in game 7). Part of that is our bot (the real
  `enhanced_v2` bought a 127-customer store for 1,516 in round 4 of game 12 that it does not buy in the
  simulation, which leaves it a slot for the 283-customer store of round 37; in game 7 it paid 26,596 in round 4
  for a store the field had left at 5,287, which the simulated `enhanced_v2` does not do), part is the clones: the real
  late buyers (Diana 1 and 3 of game 20 and Diana 1 of game 17 taking top stores in rounds 35-39, Echipa 13's
  83,627 in round 34 of game 17, Bots 3/4/6/7 of game 13) have often bought earlier in the simulation. **A
  result of our auction on these cells is optimistic; a result of our shop is close to the real field.**

### Done in this session (commits 208508f ... on `apex-realfield`)

1. Shop redesign of the shared `_RealTeam` shop (section "The shop as implemented"): budget split between the
   stores, no stacking of orders in supplier queues, renewals that never shrink, Andrei's pieces, Diana's price
   levels, a contract-length cost guard, `most_room` supplier choice for Octabot / Ioan 1. Game 12 replay, dev
   seed: top four 0.92 / 0.77 / 1.22 / 0.77 before, 0.98 / 0.95 / 1.05 / 0.91 after; mean absolute
   log-residual of all clones 0.304 -> 0.177.
2. The kinds of games 7, 13, 17 and 20 (31 new clone classes, 49 in all) and `REAL_TEAMS` for all five matches.
   Auction rules re-read from the data in the session: Andrei's caps from its opening bids, Andrei of games
   13/17/20 on two-zone stores only, the ladder's late answer, Stefan's 85% cap, Bot 4 on one-zone stores only
   late, Wildcards and Echipa 14's timing, Bot 6's second store, Sumac / Moto1 / the five of game 7.
3. Line-ups `real13`, `real17`, `real20b`, `realg20` in `arena/duel.py` (labels are the real team names), cells
   in `arena/apex_bench.py` (sets `real` and `realpar`), map `arena/maps/practice20.json` (added to
   `SAVED_MAPS`).
4. Tools: `experiments/realfield/auction_check.py` (auction against the real one), `ladder_caps.py` (the
   Andrei ladder's caps read exactly from its opening bids), `replay.py` extended (games 7, 13, 17, 20; our seats
   played by the bots that sat there; per-team unit cost, mean price, profit per customer-tick, supplier mix).
   Results in `experiments/realfield/results/`.
5. Tests `tests/unit/test_opponents_realfield.py` (185 tests, 40-60 s): registration, legal whole games of every
   clone among copies, every line-up on all four saved maps in both auction modes without an exception or a
   rejected action, the cells build from their names, the shop rules (budget split, no stacking, Diana's
   levels), the auction rules (Fennel's 35,750 at 9.0 s, Stefan's 85% cap, the ladder's late answer).

### Fit and check

Rules of each kind were read from the exports of all the games where it played (forensics below), so no game
is fully out of sample for the auction. For the **shared shop**, the redesign was tuned on the game-12 replay
only (Andrei start-up trace, supplier mix) and then checked, unchanged, on games 7, 13 and 17 (before any
replay of those) and on game 20 (which arrived during the session): top four 0.83-1.05 on game 7, 0.97-1.05
on game 13, 0.87-0.99 on game 17, 0.85-1.04 on game 20 (dev seeds). Changes made afterwards from what the
checks showed are **in sample** for the games named: the cost guard (game 20, Erikobot-1 0.16 -> 1.00),
`most_room` for Octabot / Ioan 1, Andrei's patience 4 and +1/+2 offers after a failed order (game 12), the
supplier rule of the five of game 7 (game 7). The final confirm-seed numbers above include all of them. The Andrei caps of games 13/17/20 are a fit on those
three games (`ladder_caps.py`: 0.851 x q^2.45 x left^-0.40, sd 0.26 in logs; game-12 openings give
0.507 x q^1.95 x left^-0.72, sd 0.27, the same as the fit already in the code).

### Measured (all with the commands below; numbers in `experiments/realfield/results/`)

- Shop replay, clone / real final score, 3 games each, dev seed `realfield-dev` / confirm seed
  `realfield-confirm`: top four game 12 0.97 0.98 1.06 0.92 / 0.97 0.95 1.06 0.89; game 13 1.03 1.12 1.04 1.03 /
  0.97 1.15 1.03 1.10; game 7 0.93 0.87 1.05 0.99 / 0.95 0.88 1.03 0.98; game 17 0.94 0.94 0.91 1.00 /
  0.94 0.95 0.92 1.00; game 20 1.05 0.95 0.89 0.94 / 1.04 0.91 0.93 0.96. Mean absolute log-residual of all
  clones (confirm) 0.141 / 0.258 / 0.160 / 0.044 / 0.069 (games 12 / 13 / 7 / 17 / 20). The large residuals are
  teams that broke down or ran a shop the clone does not reproduce: Bot 6 of game 13 (sells at its cost, 5.5x),
  Bot 7 (never supplies), Stefan 2 of game 7 (signed nothing for 280 ticks, 2.7x), Sniper / Echipa 14 of game
  12 (stopped at tick 235; their score is near zero, so the ratio is unstable), Erikobot-1 and Echipa 14 of
  game 13 (stock-outs in the real game, 1.4x).
- Whole line-up games (auction + shop, 4 games each, confirm seed): the score of places 1 / 4 / 10 is 0.91-1.17
  / 0.91-1.07 / 0.86-1.18 of the real one; our seat's bot ends 1.15-1.30 of its real score in real20, real13 and
  real20b (more customers from the softer auction), 0.97 in real17. Individual clones swing much more in whole
  games than in the shop replay (Andrei 70% of game 12 0.60, Bot 3 of game 13 2.3, gamma of game 17 2.1): which
  store a team gets is where the simulated auction differs from the real one.
- Usability: `apex_bench --a enhanced_v3 --b apex_predator --cells real --games 4 --workers 2 --seed
  realfield-confirm-bench` (500 ticks) ran all 40 games of the five cells with no error, no rejected action
  and no DNQ (`experiments/realfield/results/bench_real_confirm.txt`). For information only (4 games a cell,
  not an evaluation of `apex_predator`): place A / B 3.25 / 1.25 (real20), 6.75 / 5.00 (real13), 4.50 / 3.25
  (real17), 3.75 / 2.50 (real20b), 13.25 / 12.00 (realg20); score B / A +10.4% +/- 1.3% over the 20 pairs,
  the same customers in both arms (the gain is in the shop). `enhanced_v3` places 13th of 20 in realg20, where
  no bot of ours played.
- Reference, `apex_bench --a enhanced_v2 --b enhanced_v3 --cells real --games 8 --workers 1 --seed
  realfield-confirm-v2v3` (code of aa24022, before the supplier rule of the five of game 7): place v2 / v3
  6.12 / 6.25 (real20; `enhanced_v2` was 7th in the real game 12), 6.38 / 6.38 (real13), 4.75 / 4.75
  (real17), 3.88 / 4.38 (real20b; 5th in the real game 7), 6.75 / 6.75 (realg20); over the 40 pairs v3 - v2
  rank +0.13 +/- 0.14, score -0.6% +/- 0.5%: no difference measured between the two on the real field. The
  place of one arm varies a lot with the seed (realg20: v3 13.25 in the 4 games above, 6.75 in these 8).
- Unit suite after the merge of `apex-predator` (e5d892e), last full run at 05:30-05:42: my file passes; three
  failures elsewhere, none in code I touched, all from the merge: `test_apex_parallel.py` (2) and
  `test_apex_pricing.py` (1). (An earlier run also failed the timing bound of
  `test_opponents_opus.py::test_a_complete_game_is_reproducible_and_decisions_are_quick`, 10.3 ms against 10 ms,
  while my replays were running; it passed in the last run.) `ruff check src arena`: only the 6 findings that came
  with the merges (`arena/campaign.py`, `arena/live.py`, `arena/server.py`, `sim/opponents/challengers.py`).

### Not done / next

- The auction's last third (see above): the Diana targeting rule (which top store each of the three Dianas
  goes for; in game 17 two of them let a 0.95 store go to Andrei, in game 20 they bid on 0.82-0.85 stores but
  not on 0.79-0.81 ones) is not understood; only accepted bids are logged, so their refused bids are invisible.
- `enhanced_v4` and `rating_investor` (new on `apex-predator`) are not used: no real seat was played by them.
  The "comeback" of Diana 3 in game 20 (26 between ticks ~60 and 250, then up) is what the Diana clone already
  does (27 Sunday40 credits = 26 on practice20 until a third of the game, then the time ramp): its game-20
  replay ends at 1.06 of the real score with a mean price of 30.4 against 30.8.
- No clone imports a strategy of ours; none was tuned against `apex_predator` or `enhanced_v3`.

## Commands

```bash
cd /home/razvan/SpiceRush-wt/apex-realfield/spicebot; PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
# our candidate against the five real-field cells (set real; realpar = the same with ZONE_PARALLEL, an extrapolation)
PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells real --games 20 --workers 2 --seed <yours>
# paired duel in one real-field line-up (real20 / real13 / real17 / real20b / realg20, with its map)
PYTHONPATH=src $PY -m arena.duel --a '{"kind":"spicebot","strategy":"enhanced_v3"}' --b '{"kind":"spicebot","strategy":"apex_predator"}' --field real13 --map practice13 --ticks 500 --games 40 --workers 2 --seed <yours>
# shop replay of a real match with the real auction outcome (clone against real team, per seat)
PYTHONPATH=src $PY experiments/realfield/replay.py game12 --seeds 3 [--only "Diana"] [--trace "Andrei 30%" --until 30]
# when the real teams bid: every team's bids per round (share of cash, second of the round, price before, outcome)
python3 -I experiments/realfield/timing.py game13 game20 --team "Bot"
# teams bidding per round and per block, real against simulated
PYTHONPATH=src $PY experiments/realfield/bidders.py game13 --seeds 10 --seed realfield-confirm
# the clones' auction against the real one (real order of the stores; RF_ROUNDS=1 prints every round): per team
# the purchase rounds, per block of rounds 1-10 / 11-26 / 27-40 closing prices and customers per credit, the
# Dianas' top store, the BIAS line (credits per customer sim/real with 95% intervals)
PYTHONPATH=src $PY experiments/realfield/auction_check.py game13 --seeds 10 [--random-order]
# the Andrei ladder's caps from its opening bids
python3 -I experiments/realfield/ladder_caps.py
# what the real teams did (M = battles/exports/<match>)
python3 -I experiments/realfield/extract.py $M shop      # stores, cash, score at 100/200/300, price and rating path
python3 -I experiments/realfield/extract.py $M supply    # contracts, cancelled, offer over list, lengths by period, cost
python3 -I experiments/realfield/bids.py $M ["team"]     # per team: quality of the store, bid as % of cash, second, won
python3 -I experiments/realfield/probe_dense.py $M       # one line per round with every accepted bid
python3 -I experiments/realfield/probe_early.py $M "Diana 1" 40   # first 40 ticks of one team
```

Matches: `20261205-234255-game7-practice-fixed` and `20261206-010602-game12-practice-fixed` (map Sunday40),
`20261206-015024-game13-practice-base` (map `practice13`), `20261206-023059-game17-practice-base` (map
`practice17`, 19 teams), `20261206-030035-game20-practice-base` (map `practice20`, 19 teams, no bot of ours).
All have 500 ticks, 40 stores, 100,000 starting cash, 10 s sequential rounds.

## Validation (confirm seed `realfield-confirm`)

### Shop: every store to its real owner, every team its real cash, 3 games per match

Columns: rank, team, customers at equal ratings, price paid at the auction | net unit cost per unit sold real /
clone | mean selling price real / clone | profit per customer-tick (score - cash after the auction, per
customer at equal ratings and tick) real / clone | final score clone / real | share of units from list
<= cheapest + 1 real / clone | mean list price of those units real / clone | never-activated contracts of the
clone. Our seats are played by the bots that sat there (`enhanced_v2`, `adaptive`, `gpt62_apex_v2`,
`gpt62_blackout_v2`, `gemini_plan`).

Game 12 (Sunday40):

```
   1 Diana 2            432  90,161 | 19.34 19.71 | 33.4 33.1 | 12.78 12.43 | 0.97 |  99% 100% | 18.02 18.00 |    8
   2 Andrei 70%         449  48,255 | 19.41 18.98 | 33.8 33.9 | 10.22  9.75 | 0.95 |  67%  89% | 19.00 18.34 |   18
   3 Ioan 1             497  78,748 | 21.38 21.66 | 33.3 33.8 |  8.92  9.42 | 1.06 |   4%   0% | 20.89 21.03 |    0
   4 Andrei 30%         387  87,768 | 18.98 19.36 | 33.4 33.3 | 11.11  9.89 | 0.89 |  81%  70% | 18.57 18.89 |   20
   5 Andrei 5%          413  91,745 | 19.74 19.37 | 33.5 33.3 |  9.75  9.57 | 0.98 |  70%  70% | 18.89 18.91 |   15
   6 Stefan 1           381  93,243 | 19.78 19.79 | 33.6 32.9 | 10.21 10.19 | 1.00 |  81%  94% | 18.57 18.19 |    3
   7 Byte M3 Pro        371  57,006 | 20.67 20.83 | 35.0 35.0 |  9.69  9.61 | 0.99 |  62%  56% | 19.14 19.31 |    2
   8 Andrei 20%         367  91,231 | 19.08 19.26 | 33.5 33.4 |  9.74  9.13 | 0.94 |  89%  77% | 18.32 18.70 |   16
   9 Octabot 4          377  48,656 | 21.66 22.06 | 36.4 37.1 |  8.66  8.12 | 0.94 |   8%   0% | 20.75 21.20 |    0
  10 Octabot 3          381  46,605 | 21.72 22.15 | 36.5 37.2 |  8.34  8.39 | 1.01 |   8%   0% | 20.76 21.28 |    0
  11 Stefan 2           283  87,501 | 19.62 19.84 | 33.1 32.2 | 10.00  9.77 | 0.98 |  87%  90% | 18.38 18.30 |    3
  12 Diana 3            244  93,750 | 19.38 19.60 | 32.6 32.1 | 10.37  9.96 | 0.96 |  99% 100% | 18.02 18.00 |    3
  13 Diana 1            223  80,401 | 19.31 19.66 | 32.7 32.7 | 10.59 10.48 | 0.99 | 100% 100% | 18.01 18.00 |    3
  14 Ioan 2             262  68,282 | 20.41 20.42 | 35.1 33.9 |  8.29  9.99 | 1.20 | 100%  95% | 18.00 18.16 |    0
  15 Byte M3 Pro 2      223  20,060 | 20.74 20.69 | 34.0 33.9 |  8.80  8.95 | 1.02 |  55%  56% | 19.36 19.33 |    1
  16 Q Jumper           269  14,519 | 21.83 21.43 | 33.0 33.0 |  3.77  3.68 | 0.98 |  96%  97% | 18.12 18.10 |    0
  17 Echipa 13          240  11,731 | 21.86 21.68 | 32.2 32.1 |  4.06  3.96 | 0.98 |  50%  43% | 19.49 19.71 |   12
  18 Rival Leader       366  62,105 | 25.93 26.04 | 29.0 29.0 |  1.32  1.27 | 0.97 |  85%  47% | 18.46 19.59 |    8
  19 Sniper             407  72,897 | 29.48 28.45 | 30.8 31.1 |  0.43  0.96 | 1.94 |  27%  20% | 20.20 20.40 |   49
  20 Echipa 14          127      50 | 33.39 30.85 | 30.4 30.0 | -1.19 -0.36 | 3.18 |  40%  27% | 19.81 20.20 |   35
clone/real final score: top four 0.97, 0.95, 1.06, 0.89; all clones median 0.98, mean abs log-residual 0.141
```

Game 13 (practice13):

```
   1 Diana 1            520  91,791 | 20.03 20.63 | 32.3 33.3 |  9.70  9.43 | 0.97 |  99% 100% | 18.44 18.79 |   26
   2 Diana 2            507  91,865 | 20.09 20.42 | 32.6 33.2 |  9.13 10.47 | 1.15 |  99% 100% | 18.45 18.77 |   28
   3 Andrei             444  88,521 | 20.33 19.71 | 35.1 35.2 |  8.82  9.08 | 1.03 |  75%  81% | 19.51 19.08 |   24
   4 Diana 3            449  91,892 | 20.21 20.45 | 32.1 33.1 |  8.62  9.46 | 1.10 |  99% 100% | 18.48 18.77 |   20
   5 Stefan 1           281  77,827 | 20.41 20.99 | 33.0 33.3 | 10.74  9.99 | 0.93 |  89%  78% | 19.09 19.16 |    3
   6 Bot 2              288  61,450 | 20.51 20.53 | 35.9 35.9 |  9.45  9.75 | 1.03 |  91%  86% | 18.61 18.80 |    0
   7 Stefan 2           338  81,067 | 20.40 20.28 | 30.6 31.4 |  8.13  8.74 | 1.07 |  81%  95% | 19.20 18.68 |    2
   8 Erikobot-2         304  71,615 | 23.15 24.41 | 34.5 33.7 |  8.76  7.77 | 0.89 |   3%   0% | 21.92 23.31 |    0
   9 Bot 1              237   4,375 | 20.16 20.79 | 32.9 32.2 |  9.57 10.01 | 1.04 | 100%  83% | 18.06 18.88 |    5
  10 Echipa 14          298  59,655 | 23.58 20.98 | 31.9 32.2 |  7.10 10.68 | 1.49 |  37%  55% | 20.80 20.00 |   20
  11 Byte M3 Pro        254  21,136 | 21.65 21.64 | 30.8 31.9 |  7.44  7.74 | 1.04 |  94%  86% | 18.55 18.80 |    2
  12 Bot 5              376  78,880 | 26.33 25.14 | 33.5 34.3 |  5.24  5.73 | 1.09 |  35%  43% | 20.89 20.53 |   84
  13 Byte M3 Pro 2      338  84,171 | 22.75 22.37 | 30.0 31.1 |  5.82  6.71 | 1.15 |  93%  93% | 18.58 18.45 |    1
  14 Bot 4              261  65,000 | 25.96 23.14 | 34.6 34.8 |  7.14  8.17 | 1.14 |  52%  59% | 20.35 19.88 |   48
  15 Bot 8              251  43,482 | 23.22 21.28 | 35.7 35.5 |  7.21  8.22 | 1.13 |  25%  52% | 21.21 20.10 |   15
  16 Erikobot-1         340  33,230 | 26.19 24.20 | 33.4 33.6 |  4.48  6.69 | 1.45 |  36%   0% | 20.79 23.31 |    0
  17 Echipa 13          188     600 | 22.75 21.17 | 32.5 32.1 |  7.73  8.73 | 1.11 |  62%  61% | 19.97 19.80 |   16
  18 Bot 3              180  70,000 | 22.09 21.93 | 34.9 35.0 |  8.27  8.21 | 0.99 |  72%  73% | 19.51 19.35 |   30
  19 Bot 6              336  77,500 | 25.73 25.03 | 26.0 27.5 |  0.30  2.30 | 5.66 |  32%  40% | 20.99 20.64 |   99
  20 Bot 7              512  43,084 | 58.40  0.00 | 43.1  0.0 | -0.15  0.00 | 2.92 |  40%   0% | 20.67  0.00 |    0
clone/real final score: top four 0.97, 1.15, 1.03, 1.10; all clones median 1.09, mean abs log-residual 0.258
```

Game 7 (Sunday40):

```
   1 Nutmeg House       474  75,128 | 18.95 19.08 | 33.1 33.0 | 10.57 10.04 | 0.95 |  86%  86% | 18.43 18.42 |   16
   2 Clove House        364  92,690 | 18.81 19.14 | 33.2 33.2 | 12.06 10.61 | 0.88 |  85%  79% | 18.46 18.63 |   11
   3 Ioan 1             432  53,548 | 20.42 20.84 | 33.7 33.7 |  9.83 10.13 | 1.03 |  94%  95% | 18.18 18.14 |    0
   4 Stefan 1           400  94,884 | 19.68 20.01 | 32.8 33.0 |  9.95  9.79 | 0.98 |  89%  88% | 18.33 18.36 |    5
   5 Byte M3 Pro        390  87,259 | 21.34 21.16 | 35.2 35.3 |  8.87  9.21 | 1.04 |  66%  56% | 19.03 19.33 |    5
   6 Sumac House        383  88,000 | 21.90 19.98 | 34.7 34.6 |  8.86  9.05 | 1.02 |  11%  65% | 20.67 19.06 |   25
   7 Andreea (Andrei    396  71,271 | 22.46 19.03 | 33.1 33.0 |  8.21 10.40 | 1.26 |  85%  86% | 18.44 18.43 |   16
   8 Fennel House       252  61,450 | 20.06 20.39 | 34.8 34.9 | 12.23 12.24 | 1.00 |  89%  77% | 18.32 18.69 |    4
   9 Ioan 2             363  54,565 | 20.04 20.71 | 34.8 33.6 |  8.42  9.14 | 1.08 |  99%  98% | 18.04 18.06 |    2
  10 Anise House        264  75,422 | 18.97 19.57 | 33.0 33.0 | 10.50  8.93 | 0.85 |  81%  74% | 18.57 18.79 |   10
  11 Octabot            426  93,000 | 22.62 22.14 | 33.6 34.1 |  6.42  8.80 | 1.37 |   8%   0% | 20.75 21.16 |    0
  12 Rival Leader       330  65,859 | 23.58 22.59 | 37.6 38.1 |  7.79  8.37 | 1.07 |   2%   0% | 20.94 21.04 |    0
  13 Moto1              315  60,081 | 21.51 21.66 | 36.0 38.3 |  7.99  7.31 | 0.92 |  98%  71% | 18.07 18.86 |    5
  14 Cardamom House     255   4,246 | 19.46 20.13 | 33.5 30.4 |  9.43  8.46 | 0.90 |  99%  84% | 18.04 18.47 |    5
  15 Mace House         254  70,000 | 25.49 21.09 | 33.8 33.6 |  7.42 10.62 | 1.42 |  40%  58% | 19.79 19.27 |   30
  16 Sniper             276   7,375 | 21.97 21.29 | 40.2 41.0 |  5.97  4.81 | 0.83 |  12%   0% | 20.63 21.00 |    0
  17 Echipa 13          267  74,016 | 22.24 21.33 | 40.3 41.0 |  6.37  6.61 | 1.04 |   3%   0% | 20.92 21.07 |    0
  18 Q Jumper           231  11,849 | 21.22 21.60 | 41.6 41.0 |  5.94  6.22 | 1.04 | 100%  87% | 18.00 18.39 |    0
  19 Echipa 14          254  14,052 | 22.38 21.23 | 40.2 41.0 |  5.21  4.44 | 0.87 |  11%   0% | 20.67 21.01 |    0
  20 Stefan 2           376  99,467 | 21.33 20.29 | 32.9 33.7 |  3.96 10.58 | 2.67 |  82%  76% | 18.55 18.71 |    6
clone/real final score: top four 0.95, 0.88, 1.03, 0.98; all clones median 1.02, mean abs log-residual 0.160
```

Game 17 (practice17):

```
   1 Diana 2            681  75,060 | 19.01 19.76 | 32.3 31.9 |  9.27  8.70 | 0.94 | 100% 100% | 18.28 18.80 |    4
   2 α                  551  84,305 | 18.91 18.97 | 32.4 33.7 |  9.08  8.65 | 0.95 | 100% 100% | 18.59 18.50 |    4
   3 Diana 1            452  77,264 | 18.74 19.65 | 32.4 32.1 | 10.29  9.43 | 0.92 | 100% 100% | 18.18 18.56 |    4
   4 Echipa 13          479  83,677 | 19.68 19.21 | 31.9 31.1 |  9.47  9.50 | 1.00 | 100% 100% | 18.57 18.63 |    4
   5 ω                  484  62,897 | 21.56 20.04 | 33.5 32.9 |  8.85  9.87 | 1.11 | 100% 100% | 18.52 18.56 |    8
   6 Diana 3            486  93,421 | 18.87 19.36 | 31.9 32.1 |  8.83  8.77 | 0.99 | 100% 100% | 18.23 18.59 |    3
   7 Erikobot-2         530  23,303 | 20.25 22.86 | 31.0 32.6 |  7.74  6.84 | 0.89 |  84%   1% | 19.14 21.92 |    1
   8 Sniper             417  50,872 | 19.63 19.05 | 32.4 31.2 |  9.36  9.51 | 1.02 |  98% 100% | 18.96 18.29 |    3
   9 λ                  383     666 | 19.19 19.78 | 31.9 31.7 |  9.22 10.17 | 1.10 | 100% 100% | 18.01 18.31 |    1
  10 Wildcard2          390  63,424 | 19.36 18.76 | 33.9 34.2 |  9.35  8.99 | 0.96 | 100% 100% | 18.95 18.25 |    3
  11 Wildcard1          379  90,150 | 19.50 19.02 | 34.8 34.7 |  9.65  9.64 | 1.00 | 100% 100% | 18.99 18.51 |    4
  12 Echipa 14          348     100 | 19.80 18.97 | 31.5 31.6 |  9.29 10.26 | 1.10 | 100% 100% | 18.60 18.32 |    2
  13 π                  408  91,000 | 19.56 19.75 | 33.8 33.6 |  7.94  8.01 | 1.01 | 100% 100% | 18.43 18.45 |    8
  14 Byte M3 Pro        290  21,052 | 19.80 19.55 | 38.2 38.1 |  7.27  6.87 | 0.95 | 100% 100% | 18.13 18.31 |    3
  15 γ                  242  61,450 | 19.94 19.80 | 34.7 34.6 |  8.34  7.76 | 0.93 | 100% 100% | 18.34 18.25 |    0
  16 Erikobot-1         183       2 | 19.79 22.47 | 30.8 32.6 |  7.86  7.46 | 0.95 |  88%   6% | 19.12 21.71 |    0
  17 Stefan 1             0       0 |  0.00  0.00 |  0.0  0.0 |  0.00  0.00 | 1.00 |   0%   0% |  0.00  0.00 |    0
  18 Stefan 2             0       0 |  0.00  0.00 |  0.0  0.0 |  0.00  0.00 | 1.00 |   0%   0% |  0.00  0.00 |    0
  19 Stefan 3             0       0 |  0.00  0.00 |  0.0  0.0 |  0.00  0.00 | 1.00 |   0%   0% |  0.00  0.00 |    0
clone/real final score: top four 0.94, 0.95, 0.92, 1.00; all clones median 1.00, mean abs log-residual 0.044
```

Game 20 (practice20):

```
   1 Diana 3            484  74,185 | 19.29 19.77 | 30.8 30.4 |  7.62  7.97 | 1.04 | 100% 100% | 18.37 18.83 |   20
   2 αZ                 415  79,442 | 19.36 19.22 | 31.1 31.8 |  8.49  7.70 | 0.91 |  94% 100% | 18.87 18.59 |   14
   3 Diana 1            440  83,660 | 19.46 19.83 | 30.9 30.3 |  7.77  7.21 | 0.93 | 100% 100% | 18.40 18.73 |   23
   4 Stefan 1           430  89,504 | 19.93 20.02 | 30.9 30.1 |  7.94  7.62 | 0.96 | 100% 100% | 18.63 18.51 |    2
   5 β                  389  49,912 | 19.04 18.92 | 31.7 30.8 |  8.50  8.37 | 0.99 |  98% 100% | 18.64 18.35 |    3
   6 π                  484  91,000 | 20.27 20.56 | 32.4 31.7 |  6.95  7.13 | 1.03 |  95%  98% | 18.92 18.83 |   34
   7 Erikobot-1         472  92,830 | 20.55 21.12 | 29.6 30.8 |  6.45  6.40 | 0.99 |  59%   0% | 19.41 20.00 |    1
   8 Sniper             392  75,857 | 20.49 19.57 | 30.0 29.2 |  7.51  7.64 | 1.02 |  85% 100% | 19.06 18.79 |   16
   9 Erikobot-2         312   4,338 | 19.80 20.71 | 31.1 30.6 |  8.54  7.38 | 0.87 |  75%   0% | 19.24 20.00 |    0
  10 Stefan 3           330  85,230 | 19.88 20.44 | 31.8 30.8 |  8.53  8.04 | 0.94 | 100% 100% | 18.57 18.56 |    1
  11 λ                  295   3,250 | 19.75 20.09 | 32.4 28.1 |  8.36  6.36 | 0.78 | 100%  99% | 18.17 18.50 |    2
  12 Echipa 14          288   1,204 | 19.59 19.59 | 29.6 29.4 |  8.23  7.97 | 0.97 | 100% 100% | 18.82 18.69 |   11
  13 Wildcard2          353  78,688 | 21.55 19.65 | 32.7 32.7 |  6.94  7.16 | 1.03 |  57%  99% | 19.36 18.85 |   15
  14 Stefan 2           284  84,113 | 19.41 19.85 | 31.1 29.9 |  8.55  7.68 | 0.90 | 100% 100% | 18.52 18.44 |    1
  15 Diana 2            377  90,345 | 19.41 19.85 | 30.7 30.5 |  5.82  6.35 | 1.09 | 100% 100% | 18.27 18.83 |   29
  16 γ                  289  61,450 | 20.20 20.13 | 32.8 32.6 |  7.18  7.47 | 1.04 | 100% 100% | 18.55 18.51 |    0
  17 φ                  390  78,880 | 24.21 22.51 | 30.4 30.3 |  4.78  5.70 | 1.19 |  96%  97% | 18.99 18.86 |   57
  18 κ                  147  14,342 | 18.77 19.02 | 31.3 31.4 |  7.44  8.10 | 1.08 | 100% 100% | 18.56 18.49 |    4
  19 Echipa 13          132  11,908 | 20.16 19.94 | 30.0 29.3 |  7.64  7.74 | 1.01 | 100%  99% | 18.77 18.69 |    8
clone/real final score: top four 1.04, 0.91, 0.93, 0.96; all clones median 0.99, mean abs log-residual 0.069
```

### Auction: 30 simulated auctions in the real order of the stores, every team in its seat

Columns: rank, team, the seat's bot, stores real / simulated, price paid real -> simulated (sd), customers at
equal ratings real -> simulated (sd), rounds of the first and second purchase real -> simulated mean. Then
the blocks of rounds, the BIAS line, round-by-round agreement, rich teams without a store, the Dianas' top
store. The same in a random order of the stores (as the cells play): `results/late_<game>_random_confirm.txt`;
before this task: `results/late_<game>_*_confirm_before.txt`.

Game 12 (Sunday40):

```
 1 Diana 2        real_diana2          2/2.0   90,161 ->  81,466 ( 7,453)    432 ->  390 ( 51) | R12 R21 -> 10.2 18.2
 2 Andrei 70%     real_andrei70        2/1.2   48,255 ->  41,646 (30,772)    449 ->  266 (131) | R27 R37 -> 21.1 28.6
 3 Ioan 1         real_ioan1           2/1.5   78,748 ->  62,224 ( 3,723)    497 ->  418 (139) | R11 R26 -> 11.1 36.3
 4 Andrei 30%     real_andrei30        2/1.9   87,768 ->  51,625 (22,582)    387 ->  363 ( 91) | R15 R38 -> 19.9 23.7
 5 Andrei 5%      real_andrei5         2/1.7   91,745 ->  82,975 (13,404)    413 ->  432 (105) | R08 R28 ->  9.9 29.2
 6 Stefan 1       real_stefan1         2/2.0   93,243 ->  93,719 ( 3,306)    381 ->  404 ( 36) | R05 R16 ->  7.4 26.7
 7 Byte M3 Pro    enhanced_v2          2/2.0   57,006 ->  82,636 ( 7,173)    371 ->  501 ( 57) | R04 R19 -> 16.0 24.4
 8 Andrei 20%     real_andrei20        2/2.0   91,231 ->  69,999 (11,245)    367 ->  414 ( 36) | R17 R18 -> 12.5 18.9
 9 Octabot 4      real_octabot4        2/2.0   48,656 ->  30,376 (15,626)    377 ->  370 ( 48) | R03 R24 ->  3.6 18.9
10 Octabot 3      real_octabot3        2/2.0   46,605 ->  32,191 (12,948)    381 ->  371 ( 54) | R01 R25 ->  3.4 20.6
11 Stefan 2       real_stefan2         2/2.0   87,501 ->  87,435 ( 5,508)    283 ->  357 ( 87) | R06 R13 ->  5.7 23.7
12 Diana 3        real_diana3          2/2.0   93,750 ->  72,348 (10,644)    244 ->  260 ( 46) | R23 R39 -> 22.7 29.6
13 Diana 1        real_diana1          2/2.0   80,401 ->  77,269 ( 9,415)    223 ->  258 ( 42) | R22 R32 -> 22.4 30.6
14 Ioan 2         real_ioan2           2/1.9   68,282 ->  69,987 ( 2,361)    262 ->  287 ( 73) | R35 R36 -> 35.0 37.4
15 Byte M3 Pro 2  adaptive             2/2.0   20,060 ->   1,104 (    14)    223 ->  254 ( 20) | R02 R07 ->  1.0  2.0
16 Q Jumper       real_q_jumper        2/2.0   14,519 ->  21,575 (17,232)    269 ->  287 ( 61) | R20 R31 -> 16.4 24.6
17 Echipa 13      real_echipa13        2/1.8   11,731 ->  14,442 (21,818)    240 ->  245 ( 91) | R33 R34 -> 23.0 32.4
18 Rival Leader   real_rival_leader    2/2.0   62,105 ->  56,736 ( 7,234)    366 ->  381 ( 40) | R14 R29 -> 14.1 18.3
19 Sniper         real_sniper          2/1.9   72,897 ->   8,699 (14,055)    407 ->  250 ( 63) | R09 R30 -> 18.1 30.5
20 Echipa 14      real_echipa14        1/1.5       50 ->      77 (    31)    127 ->  191 ( 80) | R10   - -> 29.6 36.2
by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean
  rounds  1-10:   264,979 ->   259,519 (0.98) | customers per 1,000 credits   6.33 ->   6.61
  rounds 11-26:   774,393 ->   602,966 (0.78) | customers per 1,000 credits   4.12 ->   5.38
  rounds 27-40:   205,342 ->   176,045 (0.86) | customers per 1,000 credits   8.92 ->   9.90
  all rounds: 1,244,714 -> 1,038,530 (0.83) | customers per 1,000 credits   5.38 ->   6.45 | credits per customer  185.8 ->  155.0
  clones' stores only (our seats left out): credits per customer  191.2 ->  160.6 (sim/real 0.840)
BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores 0.834 +- 0.012; clones' stores 0.840 +- 0.013; rounds 27-40 0.906 +- 0.059; rounds 27-40 closing sum sim/real 0.857 +- 0.053
teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real 11 / 3 / 1 -> sim 12.0 / 3.3 / 1.9
round by round (real order only meaningful): same winner as in the game 0.23 of the rounds; closing price off by 9,840 on average
stores without a winner: 1 -> 2.5; sold under 1,000: 3 -> 9.2
Dianas' top store (0.7 and up), round real -> sim: Diana 2 R12 ->  9.4, Diana 3 R00 -> 25.0, Diana 1 R00 -> 24.0; share of Dianas with one: real 0.33 -> sim 0.34; share of the auction when bought: real 0.28 -> sim 0.25
top four, customers real -> sim: Diana 2 432 -> 390, Andrei 70% 449 -> 266, Ioan 1 497 -> 418, Andrei 30% 387 -> 363
```

Game 13 (practice13):

```
 1 Diana 1        real_diana13         2/2.0   91,791 ->  90,700 ( 5,402)    520 ->  514 ( 56) | R10 R21 ->  9.8 20.7
 2 Diana 2        real_diana13         2/2.0   91,865 ->  91,120 ( 4,645)    507 ->  497 ( 40) | R20 R23 -> 10.0 20.5
 3 Andrei         real_andrei          2/1.8   88,521 ->  73,999 (25,130)    444 ->  375 (134) | R28 R32 -> 18.0 28.5
 4 Diana 3        real_diana13         2/2.0   91,892 ->  91,446 ( 3,086)    449 ->  518 ( 56) | R03 R09 -> 10.4 20.3
 5 Stefan 1       real_stefan13        1/1.0   77,827 ->  76,642 ( 4,039)    281 ->  307 ( 33) | R16   - -> 24.0  0.0
 6 Bot 2          real_fixed35         2/2.0   61,450 ->  61,450 (     0)    288 ->  274 ( 27) | R18 R27 -> 18.1 29.2
 7 Stefan 2       real_stefan13        1/1.0   81,067 ->  74,405 (14,433)    338 ->  301 ( 66) | R02   - -> 20.8  0.0
 8 Erikobot-2     real_erikobot        2/2.0   71,615 ->  42,923 (33,626)    304 ->  354 ( 84) | R22 R30 -> 13.3 24.1
 9 Bot 1          real_scavenger       2/2.0    4,375 ->   2,806 ( 2,536)    237 ->  192 ( 20) | R08 R14 ->  3.9  6.5
10 Echipa 14      real_echipa14_late   2/2.0   59,655 ->     737 (   142)    298 ->  189 ( 14) | R01 R07 ->  8.6 11.6
11 Byte M3 Pro    gpt62_apex_v2        2/2.0   21,136 ->  75,599 ( 5,660)    254 ->  274 ( 18) | R12 R13 ->  1.7  3.5
12 Bot 5          real_bot5            2/2.0   78,880 ->  78,880 (     0)    376 ->  376 ( 36) | R25 R26 -> 22.1 24.3
13 Byte M3 Pro 2  gpt62_blackout_v2    2/2.0   84,171 ->  68,926 (11,610)    338 ->  308 ( 53) | R29 R34 -> 23.2 27.5
14 Bot 4          real_bot4            1/1.9   65,000 ->  45,240 (23,360)    261 ->  389 ( 92) | R36   - -> 34.9 37.5
15 Bot 8          real_bot8            2/2.0   43,482 ->  46,651 ( 2,693)    251 ->  259 ( 28) | R05 R11 ->  8.9 10.8
16 Erikobot-1     real_erikobot        2/2.0   33,230 ->  39,506 (36,039)    340 ->  368 ( 95) | R17 R31 -> 12.3 22.7
17 Echipa 13      real_echipa13_late   2/2.0      600 ->     712 ( 1,597)    188 ->  227 ( 39) | R04 R06 -> 13.4 17.0
18 Bot 3          real_bot3            1/2.0   70,000 ->  91,000 (     0)    180 ->  390 ( 34) | R33   - -> 31.3 34.1
19 Bot 6          real_bot6            2/2.0   77,500 ->  45,100 (21,726)    336 ->  382 ( 60) | R37 R38 -> 21.6 32.5
20 Bot 7          real_bot7            2/1.0   43,084 ->  11,039 (18,875)    512 ->  207 (148) | R39 R40 -> 38.1 39.3
by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean
  rounds  1-10:   357,961 ->   380,785 (1.06) | customers per 1,000 credits   5.20 ->   5.03
  rounds 11-26:   406,121 ->   387,264 (0.95) | customers per 1,000 credits   5.76 ->   6.90
  rounds 27-40:   473,059 ->   340,833 (0.72) | customers per 1,000 credits   5.29 ->   6.19
  all rounds: 1,237,141 -> 1,108,882 (0.90) | customers per 1,000 credits   5.42 ->   6.04 | credits per customer  184.6 ->  165.5
  clones' stores only (our seats left out): credits per customer  185.3 ->  157.6 (sim/real 0.851)
BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores 0.896 +- 0.016; clones' stores 0.851 +- 0.016; rounds 27-40 0.852 +- 0.038; rounds 27-40 closing sum sim/real 0.720 +- 0.037
teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real 13 / 6 / 3 -> sim 12.9 / 5.0 / 2.6
round by round (real order only meaningful): same winner as in the game 0.26 of the rounds; closing price off by 9,873 on average
stores without a winner: 4 -> 3.4; sold under 1,000: 7 -> 10.3
Dianas' top store (0.7 and up), round real -> sim: Diana 1 R10 -> 14.3, Diana 2 R20 -> 16.2, Diana 3 R09 -> 14.9; share of Dianas with one: real 1.00 -> sim 1.00; share of the auction when bought: real 0.30 -> sim 0.35
top four, customers real -> sim: Diana 1 520 -> 514, Diana 2 507 -> 497, Andrei 444 -> 375, Diana 3 449 -> 518
```

Game 7 (Sunday40):

```
 1 Nutmeg House   real_andrei7         2/2.0   75,128 ->  76,089 (14,461)    474 ->  398 ( 27) | R27 R38 -> 26.6 28.9
 2 Clove House    real_andrei7         2/1.9   92,690 ->  68,101 (25,983)    364 ->  388 (118) | R24 R37 -> 24.9 27.7
 3 Ioan 1         real_ioan1_7         2/1.5   53,548 ->  63,452 ( 4,802)    432 ->  385 (140) | R30 R34 -> 19.0 33.3
 4 Stefan 1       real_stefan1         2/2.0   94,884 ->  92,366 ( 3,671)    400 ->  425 ( 66) | R03 R32 ->  6.2 25.1
 5 Byte M3 Pro    enhanced_v2          2/2.0   87,259 ->  77,127 ( 8,375)    390 ->  473 ( 91) | R04 R33 -> 24.3 29.1
 6 Sumac House    real_sumac           2/1.9   88,000 ->  84,903 ( 9,302)    383 ->  432 ( 99) | R18 R28 -> 18.8 31.5
 7 Andreea (Andre real_andreea         2/2.0   71,271 ->  19,979 (16,618)    396 ->  258 ( 37) | R31 R36 -> 13.0 14.4
 8 Fennel House   real_fixed35         2/2.0   61,450 ->  61,450 (     0)    252 ->  250 ( 10) | R19 R29 -> 19.3 29.7
 9 Ioan 2         real_ioan2           2/1.9   54,565 ->  70,412 ( 2,151)    363 ->  266 ( 40) | R21 R40 -> 35.1 36.9
10 Anise House    real_andrei5         1/2.0   75,422 ->  91,750 (     0)    264 ->  484 ( 65) | R06   - -> 20.8 30.3
11 Octabot        real_octabot7        2/2.0   93,000 ->  91,071 (   336)    426 ->  401 ( 18) | R10 R20 ->  1.0  2.8
12 Rival Leader   real_rival_leader7   2/2.0   65,859 ->  12,128 ( 1,106)    330 ->  252 ( 19) | R09 R11 ->  8.0  9.4
13 Moto1          real_moto1           2/2.0   60,081 ->  59,534 ( 4,877)    315 ->  372 ( 51) | R35 R39 -> 30.0 36.6
14 Cardamom House real_scavenger       2/2.0    4,246 ->   6,776 ( 3,536)    255 ->  250 ( 38) | R12 R22 -> 12.6 17.8
15 Mace House     real_bot3            1/2.0   70,000 ->  91,000 (     0)    254 ->  408 ( 36) | R26   - ->  7.9 12.8
16 Sniper         real_sniper7         2/1.7    7,375 ->   7,448 ( 3,968)    276 ->  213 ( 85) | R14 R17 -> 19.3 24.2
17 Echipa 13      real_echipa13_7      2/2.0   74,016 ->  15,177 ( 1,496)    267 ->  238 (  0) | R01 R13 ->  4.0  5.0
18 Q Jumper       real_q_jumper7       2/1.6   11,849 ->   7,110 ( 4,027)    231 ->  209 ( 74) | R15 R16 -> 21.9 21.6
19 Echipa 14      real_echipa14_7      2/1.5   14,052 ->   6,170 ( 3,894)    254 ->  189 ( 94) | R05 R07 -> 22.7 24.9
20 Stefan 2       real_stefan2         2/2.0   99,467 ->  93,601 ( 3,412)    376 ->  412 ( 57) | R02 R08 ->  4.4 26.6
by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean
  rounds  1-10:   385,789 ->   349,848 (0.91) | customers per 1,000 credits   4.67 ->   5.17
  rounds 11-26:   428,692 ->   406,097 (0.95) | customers per 1,000 credits   5.53 ->   6.41
  rounds 27-40:   439,681 ->   339,699 (0.77) | customers per 1,000 credits   5.75 ->   6.73
  all rounds: 1,254,162 -> 1,095,644 (0.87) | customers per 1,000 credits   5.34 ->   6.12 | credits per customer  187.2 ->  163.5
  clones' stores only (our seats left out): credits per customer  184.9 ->  163.5 (sim/real 0.884)
BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores 0.874 +- 0.012; clones' stores 0.884 +- 0.012; rounds 27-40 0.856 +- 0.031; rounds 27-40 closing sum sim/real 0.773 +- 0.028
teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real 12 / 4 / 1 -> sim 13.3 / 3.8 / 2.2
round by round (real order only meaningful): same winner as in the game 0.11 of the rounds; closing price off by 11,776 on average
stores without a winner: 2 -> 2.0; sold under 1,000: 1 -> 1.3
top four, customers real -> sim: Nutmeg House 474 -> 398, Clove House 364 -> 388, Ioan 1 432 -> 385, Stefan 1 400 -> 425
```

Game 17 (practice17):

```
 1 Diana 2        real_diana17         2/2.0   75,060 ->  81,672 ( 7,608)    681 ->  521 ( 68) | R23 R25 -> 13.1 27.7
 2 α              real_andrei          2/2.0   84,305 ->  77,153 (11,399)    551 ->  533 ( 73) | R09 R37 ->  8.5 25.1
 3 Diana 1        real_diana17         2/2.0   77,264 ->  84,613 ( 7,935)    452 ->  499 ( 76) | R13 R35 -> 11.8 24.9
 4 Echipa 13      real_echipa13_late   2/2.0   83,677 ->  10,312 (14,306)    479 ->  325 ( 65) | R34 R38 ->  5.6 13.4
 5 ω              real_bot4            2/2.0   62,897 ->  60,093 (13,895)    484 ->  515 (144) | R11 R21 -> 12.7 28.7
 6 Diana 3        real_diana17         2/2.0   93,421 ->  82,894 ( 7,840)    486 ->  501 ( 53) | R04 R08 -> 11.9 26.0
 7 Erikobot-2     real_erikobot        2/2.0   23,303 ->  25,611 (27,509)    530 ->  420 ( 91) | R10 R14 ->  4.5 15.1
 8 Sniper         real_sniper_late     2/2.0   50,872 ->  39,596 (12,334)    417 ->  522 (116) | R12 R15 -> 27.0 29.5
 9 λ              real_scavenger       2/2.0      666 ->   1,982 ( 1,231)    383 ->  267 ( 44) | R01 R02 ->  2.6  3.7
10 Wildcard2      real_wildcard2       2/2.0   63,424 ->  62,380 (     0)    390 ->  376 ( 72) | R06 R20 -> 10.2 15.8
11 Wildcard1      real_wildcard1       2/2.0   90,150 ->  90,100 (     0)    379 ->  346 ( 53) | R18 R22 -> 20.2 26.8
12 Echipa 14      real_echipa14_late   2/2.0      100 ->   3,642 ( 4,862)    348 ->  305 ( 47) | R31 R32 -> 11.6 20.5
13 π              real_bot3            2/2.0   91,000 ->  91,000 (     0)    408 ->  594 (102) | R07 R28 ->  9.9 15.4
14 Byte M3 Pro    gemini_plan          1/1.0   21,052 ->  42,319 (21,331)    290 ->  204 ( 52) | R36   - -> 36.9  0.0
15 γ              real_fixed35         2/2.0   61,450 ->  61,450 (     0)    242 ->  341 ( 49) | R19 R27 -> 18.4 27.0
16 Erikobot-1     real_erikobot        1/2.0        2 ->  32,263 (25,019)    183 ->  432 (105) | R29   - ->  4.8 15.6
17 Stefan 1       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0) |   -   - ->  0.0  0.0
18 Stefan 2       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0) |   -   - ->  0.0  0.0
19 Stefan 3       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0) |   -   - ->  0.0  0.0
by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean
  rounds  1-10:   297,415 ->   290,243 (0.98) | customers per 1,000 credits   6.16 ->   7.47
  rounds 11-26:   361,315 ->   386,499 (1.07) | customers per 1,000 credits   7.73 ->   7.85
  rounds 27-40:   219,913 ->   170,337 (0.77) | customers per 1,000 credits   9.44 ->   8.79
  all rounds:   878,643 ->   847,079 (0.96) | customers per 1,000 credits   7.63 ->   7.91 | credits per customer  131.1 ->  126.4
  clones' stores only (our seats left out): credits per customer  133.8 ->  123.9 (sim/real 0.926)
BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores 0.964 +- 0.014; clones' stores 0.926 +- 0.013; rounds 27-40 1.081 +- 0.115; rounds 27-40 closing sum sim/real 0.775 +- 0.083
teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real 13 / 7 / 5 -> sim 11.3 / 4.7 / 4.6
round by round (real order only meaningful): same winner as in the game 0.24 of the rounds; closing price off by 11,433 on average
stores without a winner: 10 -> 9.0; sold under 1,000: 8 -> 7.9
Dianas' top store (0.7 and up), round real -> sim: Diana 2 R25 -> 24.0, Diana 1 R35 -> 19.9, Diana 3 R08 -> 21.9; share of Dianas with one: real 1.00 -> sim 1.00; share of the auction when bought: real 0.54 -> sim 0.52
top four, customers real -> sim: Diana 2 681 -> 521, α 551 -> 533, Diana 1 452 -> 499, Echipa 13 479 -> 325
```

Game 20 (practice20):

```
 1 Diana 3        real_diana17         2/2.0   74,185 ->  80,352 (14,928)    484 ->  431 ( 70) | R15 R39 -> 10.3 27.6
 2 αZ             real_alphaz          2/1.8   79,442 ->  77,781 (14,454)    415 ->  396 ( 98) | R12 R28 -> 14.3 19.0
 3 Diana 1        real_diana17         2/2.0   83,660 ->  80,720 (13,980)    440 ->  430 ( 58) | R16 R35 -> 10.1 27.4
 4 Stefan 1       real_stefan1         2/2.0   89,504 ->  93,111 ( 2,412)    430 ->  456 ( 43) | R11 R40 -> 16.5 29.6
 5 β              real_beta            2/2.0   49,912 ->  37,178 (22,859)    389 ->  341 ( 77) | R32 R36 -> 32.9 34.3
 6 π              real_bot3            2/1.6   91,000 ->  81,900 (10,406)    484 ->  333 (135) | R22 R33 -> 23.1 26.5
 7 Erikobot-1     real_erikobot        2/2.0   92,830 ->  35,809 (37,278)    472 ->  338 ( 91) | R01 R02 ->  6.6 15.0
 8 Sniper         real_sniper_late     2/1.5   75,857 ->  34,409 ( 8,117)    392 ->  322 (126) | R37 R38 -> 35.4 37.4
 9 Erikobot-2     real_erikobot        2/2.0    4,338 ->  30,287 (35,918)    312 ->  337 ( 68) | R09 R26 ->  5.1 13.7
10 Stefan 3       real_stefan13        1/1.0   85,230 ->  75,534 ( 4,885)    330 ->  297 ( 22) | R08   - -> 15.7  0.0
11 λ              real_scavenger       2/2.0    3,250 ->   1,027 ( 1,641)    295 ->  289 ( 20) | R04 R05 ->  3.7  5.1
12 Echipa 14      real_echipa14_late   2/2.0    1,204 ->     124 (    72)    288 ->  270 ( 36) | R03 R06 -> 11.2 15.5
13 Wildcard2      real_wildcard2_20    2/1.8   78,688 ->  77,683 ( 1,647)    353 ->  292 ( 66) | R21 R23 -> 21.0 27.2
14 Stefan 2       real_stefan2_20      2/2.0   84,113 ->  94,602 ( 2,076)    284 ->  294 ( 31) | R30 R34 -> 30.0 34.3
15 Diana 2        real_diana17         2/2.0   90,345 ->  80,964 (14,641)    377 ->  425 ( 69) | R10 R13 ->  7.8 21.9
16 γ              real_fixed35         2/2.0   61,450 ->  61,450 (     0)    289 ->  309 ( 24) | R18 R27 -> 18.0 27.0
17 φ              real_bot5            2/2.0   78,880 ->  78,880 (     0)    390 ->  379 ( 43) | R07 R17 ->  8.2 13.8
18 κ              real_kappa           1/2.0   14,342 ->  76,443 (13,150)    147 ->  435 ( 47) | R14   - -> 12.2 22.4
19 Echipa 13      real_echipa13_20     1/1.7   11,908 ->  30,089 (24,155)    132 ->  328 (105) | R31   - -> 33.2 35.7
by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean
  rounds  1-10:   347,713 ->   335,962 (0.97) | customers per 1,000 credits   5.92 ->   6.07
  rounds 11-26:   370,535 ->   372,047 (1.00) | customers per 1,000 credits   5.99 ->   6.24
  rounds 27-40:   431,890 ->   420,333 (0.97) | customers per 1,000 credits   5.62 ->   5.57
  all rounds: 1,150,138 -> 1,128,343 (0.98) | customers per 1,000 credits   5.83 ->   5.94 | credits per customer  171.6 ->  168.4
  clones' stores only (our seats left out): credits per customer  171.6 ->  168.4 (sim/real 0.981)
BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores 0.981 +- 0.013; clones' stores 0.981 +- 0.013; rounds 27-40 1.009 +- 0.032; rounds 27-40 closing sum sim/real 0.973 +- 0.036
teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real 12 / 4 / 1 -> sim 11.7 / 4.9 / 2.2
round by round (real order only meaningful): same winner as in the game 0.31 of the rounds; closing price off by 5,647 on average
stores without a winner: 5 -> 4.8; sold under 1,000: 6 -> 8.1
Dianas' top store (0.7 and up), round real -> sim: Diana 3 R39 -> 26.5, Diana 1 R35 -> 26.3, Diana 2 R10 -> 21.0; share of Dianas with one: real 1.00 -> sim 0.97; share of the auction when bought: real 0.67 -> sim 0.59
top four, customers real -> sim: Diana 3 484 -> 431, αZ 415 -> 396, Diana 1 440 -> 430, Stefan 1 430 -> 456
```

### Whole games of the line-ups (auction and shop, as `apex_bench` plays them), 4 games each

`experiments/realfield/lineup_check.py <line-up> --games 4 --seed realfield-confirm`; the focus seat is played
by the bot that sat there (`enhanced_v2` in real20 and real20b, `gpt62_apex_v2` in real13, `gemini_plan` in
real17, `enhanced_v3` as an extra 20th team in realg20). Columns: real score -> mean simulated score (ratio),
mean simulated rank, customers real -> simulated, share of the budget paid real -> simulated; then the score
of places 1, 4 and 10, real against simulated.

```
real20 (game12 on sunday40): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'spicebot', 'strategy': 'enhanced_v2'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 2          2,771,469 -> 2,142,758 (0.77) |  4.0 |  432 ->  411 |  90 ->  82
 2 Andrei 70%       2,347,888 -> 1,753,747 (0.75) |  7.5 |  449 ->  328 |  48 ->  73
 3 Ioan 1           2,236,690 -> 2,213,431 (0.99) |  4.8 |  497 ->  483 |  79 ->  61
 4 Andrei 30%       2,161,774 -> 1,807,397 (0.84) |  6.5 |  387 ->  351 |  88 ->  59
 5 Andrei 5%        2,019,823 -> 1,867,144 (0.92) |  6.0 |  413 ->  409 |  92 ->  77
 6 Stefan 1         1,950,846 -> 1,721,486 (0.88) |  7.2 |  381 ->  372 |  93 ->  92
 7 Byte M3 Pro      1,839,688 -> 2,054,280 (1.12) |  4.2 |  371 ->  445 |  57 ->  78
 8 Andrei 20%       1,797,938 -> 1,891,620 (1.05) |  6.0 |  367 ->  398 |  91 ->  75
 9 Octabot 4        1,683,295 -> 1,102,152 (0.65) | 13.2 |  377 ->  289 |  49 ->  33
10 Octabot 3        1,644,139 -> 1,323,734 (0.81) | 11.2 |  381 ->  343 |  47 ->  42
11 Stefan 2         1,429,089 -> 1,844,581 (1.29) |  8.2 |  283 ->  378 |  88 ->  89
12 Diana 3          1,270,715 -> 1,881,709 (1.48) |  6.8 |  244 ->  344 |  94 ->  82
13 Diana 1          1,202,082 -> 1,487,591 (1.24) | 10.8 |  223 ->  295 |  80 ->  82
14 Ioan 2           1,119,853 -> 1,118,378 (1.00) | 13.5 |  262 ->  224 |  68 ->  71
15 Byte M3 Pro 2    1,062,186 -> 1,437,366 (1.35) | 10.8 |  223 ->  266 |  20 ->  32
16 Q Jumper           592,383 ->   535,873 (0.90) | 16.0 |  269 ->  237 |  15 ->  14
17 Echipa 13          575,227 ->   589,926 (1.03) | 16.2 |  240 ->  267 |  12 ->  24
18 Rival Leader       279,064 ->   166,312 (0.60) | 19.0 |  366 ->  379 |  62 ->  61
19 Sniper             115,111 ->   237,127 (2.06) | 18.0 |  407 ->  265 |  73 ->   0
20 Echipa 14           24,280 ->    52,204 (2.15) | 20.0 |  127 ->  218 |   0 ->   0
place 1: real 2,771,469, sim 2,787,261 (1.01)
place 4: real 2,161,774, sim 2,026,152 (0.94)
place 10: real 1,644,139, sim 1,487,607 (0.90)
```

```
real13 (game13 on practice13): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'opponent', 'name': 'gpt62_apex_v2'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 1          2,532,588 -> 2,055,942 (0.81) |  2.8 |  520 ->  464 |  92 ->  84
 2 Diana 2          2,322,022 -> 1,707,192 (0.74) |  5.8 |  507 ->  374 |  92 ->  61
 3 Andrei           1,967,968 -> 2,027,709 (1.03) |  3.0 |  444 ->  462 |  89 ->  81
 4 Diana 3          1,942,699 -> 1,818,600 (0.94) |  5.8 |  449 ->  379 |  92 ->  66
 5 Stefan 1         1,529,364 -> 1,574,342 (1.03) |  6.5 |  281 ->  337 |  78 ->  79
 6 Bot 2            1,401,414 -> 1,194,376 (0.85) | 13.2 |  288 ->  251 |  61 ->  61
 7 Stefan 2         1,395,370 -> 1,657,950 (1.19) |  6.0 |  338 ->  320 |  81 ->  76
 8 Erikobot-2       1,358,551 -> 1,305,172 (0.96) | 12.2 |  304 ->  377 |  72 ->  50
 9 Bot 1            1,229,364 -> 1,283,266 (1.04) | 12.5 |  237 ->  245 |   4 ->   4
10 Echipa 14        1,097,828 -> 1,338,228 (1.22) | 12.0 |  298 ->  264 |  60 ->   1
11 Byte M3 Pro      1,024,010 -> 1,307,307 (1.28) | 11.2 |  254 ->  286 |  21 ->  59
12 Bot 5            1,006,007 -> 1,295,462 (1.29) | 11.2 |  376 ->  445 |  79 ->  79
13 Byte M3 Pro 2    1,001,544 -> 1,238,468 (1.24) | 12.2 |  338 ->  324 |  84 ->  78
14 Bot 4              967,758 -> 1,138,456 (1.18) | 13.0 |  261 ->  313 |  65 ->  47
15 Bot 8              960,007 -> 1,266,224 (1.32) | 13.0 |  251 ->  304 |  43 ->  46
16 Erikobot-1         827,359 -> 1,206,165 (1.46) | 14.0 |  340 ->  368 |  33 ->  58
17 Echipa 13          826,159 -> 1,441,503 (1.74) |  9.0 |  188 ->  328 |   1 ->  23
18 Bot 3              773,512 -> 1,488,991 (1.92) |  7.5 |  180 ->  424 |  70 ->  91
19 Bot 6               72,262 ->   413,803 (5.73) | 19.0 |  336 ->  300 |  78 ->  57
20 Bot 7               19,463 ->    80,692 (4.15) | 20.0 |  512 ->  134 |  43 ->  19
place 1: real 2,532,588, sim 2,206,308 (0.87)
place 4: real 1,942,699, sim 1,890,272 (0.97)
place 10: real 1,097,828, sim 1,360,997 (1.24)
```

```
real17 (game17 on practice17): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'opponent', 'name': 'gemini_plan'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 2          3,178,791 -> 2,492,697 (0.78) |  3.0 |  681 ->  528 |  75 ->  85
 2 α                2,518,464 -> 2,142,053 (0.85) |  5.8 |  551 ->  465 |  84 ->  83
 3 Diana 1          2,345,771 -> 2,394,499 (1.02) |  4.8 |  452 ->  513 |  77 ->  81
 4 Echipa 13        2,283,991 -> 1,848,834 (0.81) |  9.2 |  479 ->  332 |  84 ->   6
 5 ω                2,176,650 -> 2,076,200 (0.95) |  7.0 |  484 ->  445 |  63 ->  41
 6 Diana 3          2,153,224 -> 2,339,568 (1.09) |  5.0 |  486 ->  495 |  93 ->  83
 7 Erikobot-2       2,125,730 -> 1,391,004 (0.65) | 13.8 |  530 ->  367 |  23 ->  11
 8 Sniper           1,999,980 -> 2,258,266 (1.13) |  5.0 |  417 ->  434 |  51 ->  37
 9 λ                1,865,354 -> 1,474,270 (0.79) | 12.8 |  383 ->  286 |   1 ->   2
10 Wildcard2        1,857,962 -> 1,681,177 (0.90) | 10.8 |  390 ->  357 |  63 ->  62
11 Wildcard1        1,840,022 -> 1,847,023 (1.00) | 10.0 |  379 ->  440 |  90 ->  90
12 Echipa 14        1,714,927 -> 2,036,222 (1.19) |  6.8 |  348 ->  373 |   0 ->   5
13 π                1,629,039 -> 2,023,613 (1.24) |  7.2 |  408 ->  467 |  91 ->  91
14 Byte M3 Pro      1,131,196 -> 1,188,365 (1.05) | 14.5 |  290 ->  373 |  21 ->  21
15 γ                1,048,945 -> 1,937,718 (1.85) |  8.0 |  242 ->  429 |  61 ->  61
16 Erikobot-1         818,543 -> 1,526,348 (1.86) | 12.5 |  183 ->  397 |   0 ->  28
17 Stefan 1           100,000 ->   100,000 (1.00) | 17.0 |    0 ->    0 |   0 ->   0
18 Stefan 2           100,000 ->   100,000 (1.00) | 18.0 |    0 ->    0 |   0 ->   0
19 Stefan 3           100,000 ->   100,000 (1.00) | 19.0 |    0 ->    0 |   0 ->   0
place 1: real 3,178,791, sim 2,820,203 (0.89)
place 4: real 2,283,991, sim 2,276,177 (1.00)
place 10: real 1,857,962, sim 1,772,645 (0.95)
```

```
real20b (game7 on sunday40): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'spicebot', 'strategy': 'enhanced_v2'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Nutmeg House     2,530,504 -> 2,017,132 (0.80) |  6.0 |  474 ->  376 |  75 ->  77
 2 Clove House      2,201,259 -> 2,122,515 (0.96) |  5.2 |  364 ->  409 |  93 ->  77
 3 Ioan 1           2,169,679 -> 2,345,312 (1.08) |  4.2 |  432 ->  456 |  54 ->  63
 4 Stefan 1         1,997,842 -> 2,024,100 (1.01) |  5.5 |  400 ->  383 |  95 ->  95
 5 Byte M3 Pro      1,743,864 -> 2,328,386 (1.34) |  3.5 |  390 ->  510 |  87 ->  83
 6 Sumac House      1,707,251 -> 1,763,292 (1.03) |  8.2 |  383 ->  400 |  88 ->  80
 7 Andreea (Andrei  1,652,610 -> 1,558,505 (0.94) | 10.2 |  396 ->  262 |  71 ->  31
 8 Fennel House     1,576,010 -> 1,186,830 (0.75) | 14.2 |  252 ->  235 |  61 ->  61
 9 Ioan 2           1,573,647 -> 1,838,174 (1.17) |  7.5 |  363 ->  375 |  55 ->  70
10 Anise House      1,408,158 -> 2,250,428 (1.60) |  4.0 |  264 ->  459 |  75 ->  92
11 Octabot          1,374,081 -> 1,540,836 (1.12) | 10.8 |  426 ->  375 |  93 ->  72
12 Rival Leader     1,320,739 -> 1,022,038 (0.77) | 15.8 |  330 ->  236 |  66 ->  12
13 Moto1            1,299,779 -> 1,168,843 (0.90) | 14.0 |  315 ->  288 |  60 ->  52
14 Cardamom House   1,296,789 -> 1,192,464 (0.92) | 14.2 |  255 ->  214 |   4 ->   8
15 Mace House         973,488 -> 1,940,262 (1.99) |  7.0 |  254 ->  415 |  70 ->  91
16 Sniper             915,529 ->   811,793 (0.89) | 16.8 |  276 ->  244 |   7 ->   9
17 Echipa 13          875,667 ->   748,904 (0.86) | 18.0 |  267 ->  228 |  74 ->  15
18 Q Jumper           773,972 ->   692,113 (0.89) | 19.0 |  231 ->  224 |  12 ->   6
19 Echipa 14          748,456 ->   839,268 (1.12) | 18.0 |  254 ->  281 |  14 ->  10
20 Stefan 2           743,536 -> 1,821,866 (2.45) |  7.8 |  376 ->  331 |  99 ->  89
place 1: real 2,530,504, sim 2,680,376 (1.06)
place 4: real 1,997,842, sim 2,211,688 (1.11)
place 10: real 1,408,158, sim 1,476,010 (1.05)
```

```
realg20 (game20 on practice20): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'spicebot', 'strategy': 'enhanced_v3'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 3          1,869,035 -> 1,233,528 (0.66) |  9.5 |  484 ->  335 |  74 ->  61
 2 αZ               1,784,134 -> 1,633,788 (0.92) |  3.8 |  415 ->  413 |  79 ->  81
 3 Diana 1          1,725,183 -> 1,330,077 (0.77) |  7.8 |  440 ->  356 |  84 ->  65
 4 Stefan 1         1,714,802 -> 1,651,756 (0.96) |  3.8 |  430 ->  452 |  90 ->  94
 5 β                1,704,884 -> 1,421,740 (0.83) |  8.8 |  389 ->  336 |  50 ->  48
 6 π                1,693,121 -> 1,315,685 (0.78) |  9.2 |  484 ->  367 |  91 ->  86
 7 Erikobot-1       1,527,236 -> 1,584,518 (1.04) |  8.8 |  472 ->  449 |  93 ->  63
 8 Sniper           1,496,924 -> 1,154,028 (0.77) | 11.8 |  392 ->  272 |  76 ->  18
 9 Erikobot-2       1,425,374 -> 1,321,162 (0.93) | 10.2 |  312 ->  361 |   4 ->  38
10 Stefan 3         1,424,105 ->   858,136 (0.60) | 16.5 |  330 ->  202 |  85 ->  55
11 λ                1,330,869 -> 1,221,106 (0.92) | 12.5 |  295 ->  285 |   3 ->   1
12 Echipa 14        1,283,214 -> 1,254,336 (0.98) | 11.5 |  288 ->  294 |   1 ->   0
13 Wildcard2        1,245,834 -> 1,043,637 (0.84) | 13.2 |  353 ->  258 |  79 ->  76
14 Stefan 2         1,228,221 -> 1,404,536 (1.14) |  7.5 |  284 ->  366 |  84 ->  94
15 Diana 2          1,107,218 ->   996,762 (0.90) | 14.8 |  377 ->  235 |  90 ->  31
16 γ                1,076,641 ->   948,558 (0.88) | 16.2 |  289 ->  251 |  61 ->  61
17 φ                  952,808 -> 1,197,972 (1.26) | 12.8 |  390 ->  425 |  79 ->  79
18 κ                  631,434 -> 1,534,568 (2.43) |  6.8 |  147 ->  388 |  14 ->  60
19 Echipa 13          593,084 -> 1,011,097 (1.70) | 15.8 |  132 ->  245 |  12 ->  31
   focus (extra seat) sim mean 1,413,990 | rank  9.0
place 1: real 1,869,035, sim 1,974,381 (1.06)
place 4: real 1,714,802, sim 1,628,396 (0.95)
place 10: real 1,424,105, sim 1,329,992 (0.93)
```

## Forensics (from the raw exports; preliminary where marked)

### Mechanics checked on the raw data

- Cancelling a contract that never left the supplier queue refunds 80% of the whole prepayment, as in the
  simulator: Andrei 30%, game 12, tick 9, five never-activated contracts cancelled, balance 12,483 -> 15,206;
  expected with an 80% refund 15,204, with a full refund 16,500.
- Queued contracts are activated later than the next tick on the server too (waits of 2-7 ticks are common),
  so teams leave orders in the queue: ticks before they cancel a never-activated order: Andrei 70/30 and
  Stefan 3; Diana 2 (game 12), 2-4 (game 13); Ioan and the Echipa family 2; Andrei 5%/20%, Octabot, Erikobot,
  Bot 8: 1; Bots 3-6: 4.
- Rating per tick = fulfilment term (+0.004 when everything willing is served, target 0.8, scale 0.02) + price
  term (0.05 x (zone average price - own price) / zone average, sales-weighted, only where two stores sell in
  the zone). A price of 27 in a zone that averages 32 is worth +0.008 rating per tick: this is what the "27
  until tick 150-200" of the leaders buys.
- Every top-ten team ends with 99.3-99.9% of its score in cash and one tick of stock: contracts are cut to end
  with the game (lengths of 2-6 ticks in the last ticks), nobody leaves refunds on the table.
- What the simulator cannot give the clones: prices of rival stores are not in the `Observation`; all teams
  see one snapshot of supplier room per tick (on the server a request sees the state at its own moment), which
  makes over-subscription of the cheapest supplier worse in the simulator unless the clones hold back.

### Who is who across the five games

The same bots return under other names. Kinds, by what they do (auction + shop):

| kind | game 7 | game 12 | game 13 | game 17 |
|---|---|---|---|---|
| Andrei open ladder (opens in the first 0.2 s, answers every 0.5 s; list-price supply rolled in place; price 31 -> 35 by +1 per 100 ticks) | Nutmeg House (1), Clove House (2), Andreea (7) | Andrei 70% (2), 30% (4), 20% (8) | Andrei (3) | α (2) |
| Andrei sealed share of cash at 9.66 s, same shop | Anise House (10) | Andrei 5% (5) | - | - |
| Diana (late sealed bids; price 27 then a time ramp to 40; cheapest suppliers only) | - | Diana 2 (1), 3 (12), 1 (13) | Diana 1 (1), 2 (2), 3 (4) | Diana 2 (1), 1 (3), 3 (6) |
| Stefan (sealed at 9.9 s, value per inhabitant; +1 offers; price by rating) | Stefan 1 (4), 2 (20) | Stefan 1 (6), 2 (11) | Stefan 1 (5), 2 (7), one store each | Stefan 1-3: no bid, no store (idle) |
| Ioan | Ioan 1 (3), 2 (9) | Ioan 1 (3), 2 (14) | - | - |
| Octabot / Erikobot (two steps at 9.2 s and 9.8 s; no rolling, 30-tick contracts) | Octabot (11) | Octabot 4 (9), 3 (10) | Erikobot-2 (8), -1 (16) | Erikobot-2 (7), -1 (16) |
| The five of one author | Rival Leader (12), Sniper (16), Echipa 13 (17), Q Jumper (18), Echipa 14 (19): price 40-42 | the same five (16-20): price 29-33, all stop acting at ticks 222-231 | Echipa 14 (10), 13 (17): 27-31 then up with rating | Echipa 13 (4), Sniper (8), Echipa 14 (12): Diana-like path |
| "1 at 9.0 s" scavenger, 49-tick contracts, offers up to +14 | Cardamom House (14) | - | Bot 1 (9) | λ (9) |
| 35,750 at 9.0 s from round 18, then 40% of cash from round 27; +1 always, no cancelling | Fennel House (8) | - | Bot 2 (6) | γ (15) |
| 70,000 at 9.66-9.68 s on a two-zone store, then 21,000 (70% of the rest); 8 -> 24-tick contracts | Mace House (15) | - | Bot 3 (18) | π (13) |
| Ladder from 200, x1.5 per answer, cap 65,000 / 55,000; flat price, 51 at the end (Bot 6: 26 all game) | - | - | Bot 4 (14), Bot 6 (19) | ω (5) |
| 76,000 at 8.5 s on two-zone stores, then 2,880; 8-tick contracts | - | - | Bot 5 (12) | - |
| Buys late, never supplies | - | - | Bot 7 (20) | - |
| Bids at 8.0-9.0 s, 3-4-tick start then 40-tick rolled, price ramp 30 -> 40 | Sumac House (6) | - | Bot 8 (15) | Wildcard2 (10), Wildcard1 (11) (probably the same; they bid at 9.6-9.75 s) |
| +800 over the visible bid at 7.4 s; 15-tick contracts, +1 | Moto1 (13) | - | - | - |
| ours | Byte M3 Pro (5) | Byte M3 Pro (7), 2 (15) | Byte M3 Pro (11), 2 (13) | Byte M3 Pro (14) |

Game 20 (map `practice20`, 19 teams, no bot of ours; played with these clones in `realfield.REAL_TEAMS["game20"]`):
Diana 1-3 (`real_diana17`: small bids of 0.4-13% of cash on ordinary stores, top stores at 70-85 thousand,
two of them in rounds 35 and 39), Stefan 1-3 (all three bid this time: 72-76 credits per inhabitant on
two-zone stores, Stefan 2 78,178 on a one-zone store in round 30; Stefan 3 one store), Erikobot-1 (92,000 at
9.47 s = x1.23 of the visible bid: above the 78% cap of the clone) and Erikobot-2 (2 on an unbid store, a
second store for 4,336), alpha-Z (new kind `real_alphaz`: one sealed bid of 79-81% at 8.0 s on two-zone stores,
then 785; Andrei's shop: 94% cancelled, unit cost 19.36), beta (`real_beta` since task 2, was `real_andreea`: the +50 ladder, x1.3-1.5
answers, one-zone stores for 23-26 thousand late), kappa (`real_kappa` since task 2, was `real_andrei`: openings exactly cap / 18, caps 0.74-0.77
of cash on two-zone stores, all lost; one store), pi = Bot 3, gamma = Fennel, lambda = Cardamom, phi = Bot 5
(76,000 at 8.57 s, 2,880 at 8.53-8.55 s on five rounds), Sniper (openers of 28-32 thousand at 0.2 s on two-zone
stores), Echipa 13/14 (68-72 thousand in round 1, then 50 openers), Wildcard2 (74,357 at 9.39 s, then 4,331).

Evidence for the identifications: Nutmeg/Clove/Anise/Andreea have the Andrei price path of game 12 to the
credit (31 31 31 32 32 33 33 34 34 35 35 at ticks 50...499) and the same supply (lengths 5 / 8-11 / 37-42 / 50,
92-95% cancelled one tick before the end, offer over list 0.06-0.09); Anise bids at 9.66 s as Andrei 5% (9.655
s); Erikobot bids at 9.23-9.26 s and 9.82-9.85 s as Octabot (9.21-9.29 and 9.79-9.88); Fennel/Bot 2/γ bid the
same 35,750 and 25,700; Mace/Bot 3/π the same 70,000 and 21,000; Cardamom/Bot 1/λ the same 1.

### The four games, top ten (score; paid; customers at equal ratings; cash after the auction; score at tick 100 / 300; profit per tick in ticks 0-100 / 100-300 / 300-500; mean price; net cost per unit sold; offer over list; median contract length in ticks 0-10 / 11-30 / 31-60 / 61+; share of contracts cancelled)

Game 7 (Sunday40, suppliers 18 18 21 21 21 21 24, reservation price 61.7):

| # | team | score | paid | cust. | cash | @100 / @300 | profit per tick | price | cost | +offer | lengths | canc. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Nutmeg House | 2,530,504 | 75,128 | 474 | 24,872 | 386k / 1374k | 3614 / 4939 / 5782 | 33.1 | 18.95 | 0.09 | 5 8 39 50 | 92% |
| 2 | Clove House | 2,201,259 | 92,690 | 364 | 7,310 | 318k / 1200k | 3112 / 4408 / 5006 | 33.2 | 18.81 | 0.06 | 5 11 37 50 | 93% |
| 3 | Ioan 1 | 2,169,679 | 53,548 | 432 | 46,452 | 297k / 1147k | 2506 / 4251 / 5112 | 33.7 | 20.42 | 1.80 | 24 5 50 50 | 91% |
| 4 | Stefan 1 | 1,997,842 | 94,884 | 400 | 5,116 | 268k / 1033k | 2633 / 3825 / 4822 | 32.8 | 19.68 | 1.01 | 5 9.5 18 50 | 92% |
| 5 | Byte M3 Pro (ours) | 1,743,864 | 87,259 | 390 | 12,741 | 159k / 894k | 1467 / 3674 / 4248 | 35.2 | 21.34 | 0.97 | 3 3 4 50 | 80% |
| 6 | Sumac House | 1,707,251 | 88,000 | 383 | 12,000 | 167k / 914k | 1551 / 3736 / 3965 | 34.7 | 21.90 | 0.15 | 3 3 4 40 | 78% |
| 7 | Andreea | 1,652,610 | 71,271 | 396 | 28,729 | 355k / 940k | 3272 / 2924 / 3559 | 33.1 | 22.46 | 0.14 | 5 7 23 50 | 94% |
| 8 | Fennel House | 1,576,010 | 61,450 | 252 | 38,550 | 244k / 842k | 2056 / 2990 / 3669 | 34.8 | 20.06 | 1.00 | 8 16 50 50 | 0% |
| 9 | Ioan 2 | 1,573,647 | 54,565 | 363 | 45,435 | 299k / 949k | 2541 / 3252 / 3119 | 34.8 | 20.04 | 1.34 | 13.5 13 50 50 | 92% |
| 10 | Anise House | 1,408,158 | 75,422 | 264 (1 store) | 24,578 | 264k / 808k | 2400 / 2720 / 2998 | 33.0 | 18.97 | 0.08 | 5 10 42 50 | 95% |

Below: Octabot 1,374,081 (paid 93,000, cash 7,000, 10-tick contracts without cash: 35k at tick 100), Rival
Leader 1,320,739, Moto1 1,299,779, Cardamom House 1,296,789 (paid 4,246 for 255 customers), Mace House 973,488
(one store, cost 25.49: buys 20% more than it sells), Sniper 915,529, Echipa 13 875,667, Q Jumper 773,972,
Echipa 14 748,456 (these four sell at 40-42 and their ratings sink to 0.5-2.3), Stefan 2 743,536 (paid 99,467,
left with 533: signed nothing until about tick 280).

Game 12 (Sunday40):

| # | team | score | paid (stores) | cust. | cash | @100 / @300 | profit per tick | price | cost | +offer | lengths | canc. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Diana 2 | 2,771,469 | 84,863 + 5,298 | 309 + 124 | 9,839 | 277k / 1107k | 2672 / 4152 / 8320 | 33.4 | 19.34 | 0.97 | 6 8 22.5 50 | 90% |
| 2 | Andrei 70% | 2,347,888 | 32,740 + 15,515 | 166 + 283 | 51,745 | 346k / 1155k | 2944 / 4047 / 5961 | 33.8 | 19.41 | 0.06 | 6 8 20 50 | 95% |
| 3 | Ioan 1 | 2,236,690 | 58,642 + 20,106 | 240 + 258 | 21,252 | 225k / 1023k | 2042 / 3989 / 6067 | 33.3 | 21.38 | 0.30 | 3.5 5.5 12 50 | 96% |
| 4 | Andrei 30% | 2,161,774 | 83,282 + 4,486 | 270 + 118 | 12,232 | 283k / 1019k | 2711 / 3683 / 5709 | 33.4 | 18.98 | 0.05 | 5 8 17 50 | 89% |
| 5 | Andrei 5% | 2,019,823 | 62,513 + 29,232 | 264 + 149 | 8,255 | 256k / 981k | 2477 / 3629 / 5190 | 33.5 | 19.74 | 0.11 | 5 5 9 50 | 93% |
| 6 | Stefan 1 | 1,950,846 | 69,225 + 24,018 | 254 + 126 | 6,757 | 273k / 994k | 2666 / 3607 / 4780 | 33.6 | 19.78 | 0.97 | 5 6 18 50 | 86% |
| 7 | Byte M3 Pro (ours) | 1,839,688 | 1,516 + 55,490 | 127 + 244 | 42,994 | 278k / 944k | 2354 / 3329 / 4478 | 35.0 | 20.67 | 0.97 | 5 6 11 50 | 89% |
| 8 | Andrei 20% | 1,797,938 | 69,209 + 22,022 | 233 + 134 | 8,769 | 211k / 841k | 2024 / 3153 / 4781 | 33.5 | 19.08 | 0.11 | 5 5 11.5 50 | 91% |
| 9 | Octabot 4 | 1,683,295 | 1,263 + 47,393 | 126 + 250 | 51,344 | 360k / 978k | 3091 / 3092 / 3522 | 36.4 | 21.66 | 0 | 5 30 30 30 | 3% |
| 10 | Octabot 3 | 1,644,139 | 754 + 45,851 | 118 + 264 | 53,395 | 355k / 914k | 3025 / 2795 / 3646 | 36.5 | 21.72 | 0 | 7.5 30 30 30 | 5% |

Below: Stefan 2 1,429,089, Diana 3 1,270,715 (79,179 for a 124-customer store), Diana 1 1,202,082 (78,962 for
117 customers), Ioan 2 1,119,853, Byte M3 Pro 2 1,062,186, then the five that stop at ticks 222-231.

Game 13 (`practice13`, suppliers 18 19 22 22 22 23 24, reservation 64.3):

| # | team | score | paid (stores) | cust. | cash | @100 / @300 | profit per tick | price | cost | +offer | lengths | canc. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Diana 1 | 2,532,588 | 88,039 + 3,752 | 351 + 169 | 8,209 | 257k / 1111k | 2491 / 4271 / 7106 | 32.3 | 20.03 | 0.35 | 3 6 10 50 | 89% |
| 2 | Diana 2 | 2,322,022 | 88,088 + 3,777 | 346 + 160 | 8,135 | 212k / 1018k | 2044 / 4028 / 6520 | 32.6 | 20.09 | 0.34 | 3 5.5 12 50 | 88% |
| 3 | Andrei | 1,967,968 | 88,029 + 492 | 305 + 139 | 11,479 | 307k / 1014k | 2959 / 3536 / 4767 | 35.1 | 20.33 | 0.38 | 5 5 15 50 | 95% |
| 4 | Diana 3 | 1,942,699 | 534 + 91,358 | 101 + 348 | 8,108 | 213k / 880k | 2050 / 3337 / 5311 | 32.1 | 20.21 | 0.35 | 4 8 20 50 | 93% |
| 5 | Stefan 1 | 1,529,364 | 77,827 | 281 (1 store) | 22,173 | 258k / 794k | 2368 / 2676 / 3676 | 33.0 | 20.41 | 0.96 | 5 6 16 50 | 91% |
| 6 | Bot 2 | 1,401,414 | 35,750 + 25,700 | 150 + 139 | 38,550 | 269k / 805k | 2309 / 2681 / 2979 | 35.9 | 20.51 | 1.00 | 8 12 27 50 | 0% |
| 7 | Stefan 2 | 1,395,370 | 81,067 | 338 (1 store) | 18,933 | 298k / 762k | 2796 / 2319 / 3165 | 30.6 | 20.40 | 0.96 | 5 5 10 50 | 90% |
| 8 | Erikobot-2 | 1,358,551 | 71,613 + 2 | 178 + 125 | 28,385 | 237k / 766k | 2087 / 2645 / 2962 | 34.5 | 23.15 | 0 | 3 18 30 30 | 5% |
| 9 | Bot 1 | 1,229,364 | 1 + 4,374 | 87 + 150 | 95,625 | 238k / 636k | 1427 / 1992 / 2963 | 32.9 | 20.16 | 0.76 | 20 49 49 49 | 0% |
| 10 | Echipa 14 | 1,097,828 | 59,450 + 205 | 173 + 125 | 40,345 | 138k / 442k | 980 / 1520 / 3277 | 31.9 | 23.58 | 0 | 7 15 35.5 50 | 33% |

Below: Byte M3 Pro 1,024,010 (ours), Bot 5 1,006,007 (cost 26.3 with 8-tick contracts), Byte M3 Pro 2 1,001,544
(ours), Bot 4 967,758, Bot 8 960,007, Erikobot-1 827,359, Echipa 13 826,159 (600 for two stores of 188
customers), Bot 3 773,512, Bot 6 72,262 (sells at 26 = its cost all game), Bot 7 19,463. Four stores got no
bid (94, 104, 127, 120 customers); stores of 87-139 customers went for 1-534.

Game 17 (`practice17`, suppliers 18 19 19 20 21 24 24, reservation 62.1; 19 teams, 16 active):

| # | team | score | paid (stores) | cust. | cash | @100 / @300 | profit per tick | price | cost | +offer | lengths | canc. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Diana 2 | 3,178,791 | 6,562 + 68,498 | 166 + 515 | 24,940 | 480k / 1686k | 4559 / 6030 / 7460 | 32.3 | 19.01 | 0 | 4 10 27 50 | 86% |
| 2 | α | 2,518,464 | 83,565 + 740 | 385 + 166 | 15,695 | 425k / 1359k | 4095 / 4671 / 5795 | 32.4 | 18.91 | 0 | 5 9 10 50 | 92% |
| 3 | Diana 1 | 2,345,771 | 9,622 + 67,642 | 152 + 300 | 22,736 | 318k / 1208k | 2954 / 4454 / 5684 | 32.4 | 18.74 | 0 | 3 7 22 50 | 81% |
| 4 | Echipa 13 | 2,283,991 | 83,627 + 50 | 334 + 145 | 16,323 | 291k / 1110k | 2756 / 4092 / 5869 | 31.9 | 19.68 | 0 | 5.5 6 12.5 50 | 10% |
| 5 | ω | 2,176,650 | 51,758 + 11,139 | 245 + 238 | 37,103 | 394k / 1226k | 3570 / 4164 / 4749 | 33.5 | 21.56 | 0 | 8 12 20 20 | 2% |
| 6 | Diana 3 | 2,153,224 | 4 + 93,417 | 152 + 334 | 6,579 | 280k / 1015k | 2744 / 3672 / 5689 | 31.9 | 18.87 | 0 | 3 3 20 50 | 77% |
| 7 | Erikobot-2 | 2,125,730 | 13,990 + 9,313 | 183 + 347 | 76,697 | 332k / 1146k | 2556 / 4070 / 4897 | 31.0 | 20.25 | 0 | 3 6 30 30 | 1% |
| 8 | Sniper | 1,999,980 | 48,472 + 2,400 | 249 + 168 | 49,128 | 371k / 1057k | 3226 / 3428 / 4713 | 32.4 | 19.63 | 0.06 | 9 26 46.5 50 | 94% |
| 9 | λ | 1,865,354 | 147 + 519 | 238 + 145 | 99,334 | 291k / 930k | 1923 / 3195 / 4673 | 31.9 | 19.19 | 0.35 | 28 49 49 49 | 0% |
| 10 | Wildcard2 | 1,857,962 | 35,773 + 27,651 | 152 + 238 | 36,576 | 354k / 1074k | 3183 / 3597 / 3919 | 33.9 | 19.36 | 0.04 | 3.5 16 40 40 | 92% |

Below: Wildcard1 1,840,022 (89,027 for 238 customers), Echipa 14 1,714,927 (100 for two stores, 348 customers),
π 1,629,039, Byte M3 Pro 1,131,196 (ours, one store, price 36-41, rating 2.2), γ 1,048,945, Erikobot-1 818,543
(one store for 2), Stefan 1-3 100,000 each (no bid accepted, no store). Ten rounds closed without a bid; the
whole field paid 878,643 for its stores (1,237,141-1,254,162 in the other three games).

### Auction, kind by kind (seconds are within the 10 s round)

- **Andrei ladder, game 12** (fitted earlier, in the code): cap V, opening bid ceil(V/18) (A30: /15) in the
  first 0.2 s when nobody has bid; first two answers x1.5 of the visible bid (or visible + opening), later
  answers x1.23-1.41; at 9.50-9.76 s visible + opening only where it had bid; cap = cash x 0.4457 x q^1.93 /
  (share of rounds left)^0.885 (q = customers at equal split / best store; residual sd 0.27 in logs); second
  store 42-81% of cash rising with the round (A70: 95% on the best store only).
- **Andrei ladder, game 7** (Nutmeg, Clove, Andreea): opening 50, then 100, 150, 200, 275, 388, 532, 723, 985,
  1340, 1816, 2458, 3326, 4497, 6076, 8206, 11080 (the same numbers in every round and for every bot: +50
  three times, then x1.35-1.41 of the visible bid), one answer every 0.53 s. Nutmeg and Clove bid only on
  two-zone stores (quality >= 0.8), caps 50-54 thousand on the first store from round 20 (36-38 thousand in
  round 21, only 11-14 thousand in round 18: not explained), second store 57-84% of cash on any store (Clove
  63% in round 26 rising to 84% in round 37; Nutmeg 57-73%; Nutmeg's winning second bid at 9.75 s was x1.26 of
  a late rival bid). Andreea ladders on every store: 1.2-6.5 thousand on stores of 106-134 customers (rounds
  4-17), 35-45 thousand on the two-zone stores, then a late jump (60,240 at 9.12 s, 67,724 at 7.43 s: won).
- **Andrei, games 13 and 17** (one bot): `bids.py` gives, as % of cash at its last bid: game 13 round 2
  (quality 84) 39%, rounds 9, 10, 20 (quality 99-100) 81-83%, round 16 (80) 73%, round 25 (67) 31%, round 28
  (78) 88% won; with a store: 70-74% on stores of quality 36-47 (15 bids each, steps of about +490 against our
  Byte M3 Pro 2), then won a 30-quality store with its opening bid 492 (4.1% of cash). Game 17: round 8 (99)
  85.5%, round 9 (95) 83.6% won (55,710 x 1.5); with a store: 51% in round 13 (quality 38), 76-78% in rounds
  34-36 (quality 73-97; six bids each, last bids 12.5-12.8 thousand; its opening bids there, 735-744, are 1/18
  of 0.81 of its cash, the game-12 rule), opening bids of 1.7-4.5% of cash elsewhere, won the last with 740.
  These are its highest bids, so lower bounds of its caps. So the same ladder as game 12 with a much higher
  first-store cap: about 0.82-0.88 of cash on stores of quality >= 0.95, 0.3-0.4 at quality 0.67-0.84 early
  in the auction, rising with the round (0.88 at quality 0.78 in round 28).
- **Andrei 5% / Anise**: one sealed bid at 9.66 s: game 12 62,513 (62.5% of cash) on top two-zone stores, second
  store 78% of cash on a one-zone store that shares no zone with its own; game 7 75,422 three times (rounds 2,
  3, 6), second 13,684 (55.7% of cash, round 39, lost).
- **Diana, game 12**: D2 sealed 64,792 and 84,863 early; D1/D3 nothing until rounds 22-23, then 49.4% of cash at
  8.3-8.7 s and x1.38 raises to 79% (they paid 79 thousand for stores of 117-124 customers: places 12, 13);
  second store 33-35.5% of cash, or visible x1.18, or 7-16%; last chance 70%.
- **Diana, game 13**: one top store (the three best of the map, 346-351 customers) for 88,039 / 88,088 / 91,358
  at 9.50-9.86 s (88-92% of cash), and a second store of 101-169 customers bought in a quiet round for 534
  (D3, round 3, before its big store), 3,752 and 3,777 (27.5-31.7% of the 11.9 thousand left; rounds 21, 23).
- **Diana, game 17**: bids at 8.8-9.7 s. Small first bids on ordinary stores: 13,133 / 13,160 (183 customers,
  round 10, lost to 13,990), 9,550 / 9,622 (114 customers, round 13: x1.14-1.15 of the visible 8,370), 39,655
  (x1.11 of the visible 35,750), 17,078, 6,530, 6,562 (won, 166 customers); D3 86, 410 and 4 (won a 114-customer
  store for 4 in round 4). Then the top store: D3 93,417 at 9.41 s in round 8 (93.4% of cash, 334 customers),
  D2 68,498 at 9.74 s in round 25 (73.3% of cash; 515 customers at equal ratings: the best store of the game,
  the other Dianas and Andrei already had theirs), D1 66,447 (lost to 83,627) and 67,642 (won) in rounds 34-35
  (73.5-74.8% of cash). Rule read from it: a cheap store when one goes for a few thousand, the bulk of the
  cash (73-75% with a store in hand, 88-93% without) on a top two-zone store.
- **Stefan**: sealed at 9.89-9.98 s, value per inhabitant of the store's zones: game 12 75.1 (S2) and 78.4 (S1)
  credits per inhabitant, game 7 88.4 and 67.4; second store 77-78% of cash; game 13 one store each (77,827,
  81,067), no second bid seen; game 17 nothing (bots not running).
- **Ioan** (games 7, 12): I1 58.6-60% of cash at 9.69-9.76 s, second visible x1.158; I2 nothing until 6 rounds
  before the end, then 65% of cash and a low bid.
- **Octabot / Erikobot**: first step at 9.2-9.3 s (x1.03-1.07 of the visible bid), second at 9.8-9.9 s
  (x1.15-1.23), caps 46.2% / 48% of cash in game 12; game 7 90,075 at 9.90 s; Erikobot: 2 at 9.2 s on unbid
  stores (won stores for 2 in games 13 and 17), 54,066 then 71,613 at 9.25 / 9.85 s (game 13), 13,990 and 9,313
  in game 17 (x1.065 and x1.164 of rival late bids).
- **The five (Rival Leader, Q Jumper, Echipa 13, Sniper, Echipa 14)**: a 50 opener at 0.2-0.5 s on unopened
  stores; answers 0.15-0.33 s after a late rival bid: QJ x1.16, E13 x1.02-1.12, Sniper x1.08, E14 +54; Rival
  Leader anchors 30% of its cap and raises to the cap only after a rival's late bid. Game 17: Echipa 13 ladders
  against Andrei in rounds 34-36 (x1.3 per answer every 0.5 s up to 15,782, then 83,627 at 9.54 s = x1.26 of
  Diana's 66,447: won the 334-customer store), Echipa 14 took two stores for 50 each, Sniper opens with 26-32
  thousand at 0.1-0.2 s on two-zone stores, answers once (x1.1-1.2, up to 57 thousand) and won at 48,472 at
  9.63 s (x1.46 of a late bid).
- **Fennel / Bot 2 / γ**: exactly 35,750 at 9.01-9.03 s in every round from round 18 until it owns a store
  (won in rounds 19, 18, 19: stores of 118, 150, 97 customers), then exactly 25,700 (40% of its 64,250) from
  round 27 (won in rounds 29, 27, 27). It does not look at the store.
- **Mace / Bot 3 / π**: 70,000 at 9.66-9.68 s on two-zone stores (lost three times in game 7 before winning in
  round 26; won round 33 in game 13, round 7 in game 17), then 21,000 = 70% of the 30,000 left.
- **Cardamom / Bot 1 / λ**: 1 at 9.0 s on stores nobody bid on (won a store for 1 in games 7 and 13), and
  nibbles over a visible bid at 9.54-9.77 s, x1.02-1.23 in game 7 (up to 42,395 once), which brought its
  other stores: 4,245 (game 7), 4,374 (game 13), 147 and 519 (game 17, x1.27-1.7 of the visible bid).
- **Bot 4 / Bot 6 / ω**: open 200 at 0.1 s, answer x1.5 every 0.53 s, caps 65,000 (Bot 4, ω) and 55,000 (Bot
  6) for the first store, 17,500 (half of its cash; Bot 4) / all its cash (Bot 6: 22,500) / 11,139 at 9.54 s (ω,
  x1.7 of a late bid) for the second.
- **Bot 5**: 76,000 at 8.52 s on two-zone stores, then 2,880 at 8.53 s. **Bot 8**: 45,173 at 8.01 s, 36,707 at
  8.53 s (won), 6,775 at 9.03 s (won). **Sumac**: 54-66 thousand at 8.0-9.0 s on two-zone stores, 27,592 and
  36,004 on 149-customer stores. **Wildcard1**: 89,027 at 9.71 s on a 238-customer store, then 1,123.
  **Wildcard2**: 35,773, 33,123 (lost), 27,651 at 9.6 s. **Bot 7**: ladder from 500 (500, 1250, 2188, 4173,
  7640, 14033, 25627, 38457), won the last two rounds at 21,542 each and never supplied them (rating 0.5).
  **Moto1**: visible bid + 800 at 7.35-7.76 s up to about 51 thousand; won at 38,281 and 21,800.

### Shop, kind by kind (prices at ticks 5 20 50 75 100 150 200 250 300 350 400 450 499; larger store)

- **Andrei family**: 31 from the moment the shelf is full (tick 13-25) to tick ~125, then +1 every 100 ticks
  (32 at 150, 33 at 250, 34 at 350, 35 at 450); Andrei 70% and the bot of games 13/17 lift to 36, 39, 40 at
  ticks 400, 450, 499 (game 13: the whole path scaled by the reservation price: 32 ... 35, 38, 40, 42; game
  17: one credit lower until tick 350: 30 30 30 31 32 32 33, then 36 38 41). Supply: list price (5-27% of
  contracts carry +1/+2 after a failed order), each order split in about six equal contracts per store, every
  contract cancelled one tick before its end and renewed (89-95% cancelled), lengths by cash: 5 in ticks 0-10,
  5-9 until 30, 9-39 until 60, 50 after; one-unit 50-tick probes at the cheapest supplier; when the cheapest
  supplier is full it queues 9-17-tick contracts there (they wait 2-7 ticks) and bridges with 5-12-tick
  contracts at the next supplier. 67-89% of units from the cheapest suppliers in game 12, 100% in game 17.
- **Diana family**: price = the price that just empties the shelf while short of goods (41-64 in the first 20-40
  ticks), then 27 (28 on some stores) until tick 150-175, then a ramp in time, about +1 per 23 ticks: 29-30 at
  200, 32 at 250, 33-35 at 300, 35-37 at 350, 37-38 at 400, 39 at 450, 40-41 at the end (45-50 in the very last
  ticks on some stores); in game 12, 40 as soon as the rating reaches 5 (Diana 1 at tick 350). The ramp is by
  time, not by rating: in game 13 the ratings were 3.2-3.7 at tick 300 and the prices the same as in game 12
  (ratings 4.4-5.0). Supply: only the cheapest suppliers (99-100% of units from list <= cheapest + 1; never the
  22-credit suppliers in game 13 even with nothing else free); offers: list + 1 everywhere in game 12 (97%), list
  at the 18-credit supplier and list + 1 (20) at the 19-credit one in game 13 (35%), list in game 17; rolled;
  lengths 3-6 in ticks 0-10, 6-15 until 30, 10-35 until 60, 50 after. In game 13 the two cheap suppliers (3,508
  units per tick for three Dianas, Andrei and two Stefans) were over-subscribed: 98-107 never-activated
  contracts per Diana, cancelled after 2-4 ticks, ratings down to 2.0-2.4 at tick 50, and still places 1, 2, 4.
- **Stefan**: price by rating: 28-29 at rating 3.0-3.3, +1 per 0.3 rating, 34 at 4.7-5.0, then 38-40 once at the
  maximum; +1 on 88-95% of contracts; rolled; lengths 5, 6-9, 16-18, 50. Stefan 2 in game 13 went down to
  28-29 for 250 ticks while its rating stalled at 3.3-3.5 (not explained by a rating rule).
- **Ioan 1**: closed in the first ticks, 28 at rating 3.0-3.2 rising to 35 at 4.8, 39-40 at the maximum; game
  12: 96% of units from the 21-credit suppliers (cost 21.4), game 7: cheapest suppliers at +2 (cost 20.4).
  **Ioan 2**: 34-36 all game.
- **Octabot**: game 12: 36 until tick ~430, then 38, 40; 30-tick contracts, never cancelled, 92% of units from
  the 21-credit suppliers. Game 7: 28 until tick 100, 34-35, then 36, 38, 40; 10-tick contracts until tick 60.
  **Erikobot**: game 13: 33 flat, 34, 38, 41 from tick 400 (Erikobot-1's ratings fall to 1.0-3.3: stock-outs);
  game 17: the Diana path (27-28, ramp from tick 175 to 40). 3-tick contracts first, then 30; no rolling.
- **Fennel / Bot 2 / γ**: 0.535 of the reservation price (33 / 34 / 33) until tick 200-250, then +1 per 50
  ticks, 39-41 from tick 450; +1 on every contract, nothing cancelled, lengths 8, 12-22, 27-50, 50.
- **Mace / Bot 3 / π**: 0.52 of the reservation price (32 / 33 / 32), +1 at tick 250 and again later, 39-41 from
  tick 400-450; list price, nothing rolled, lengths 8, 8, 10-24, 24. **Bot 4 / ω**: the same flat path, then
  50-51 from tick 450; lengths 8, 12, 17-20, 20. **Bot 5**: 32, 33, 39 from tick 450; 8-tick contracts all game
  (cost 26.3). **Bot 6**: 26 all game, 8-tick contracts (969 of them).
- **Cardamom / Bot 1 / λ**: 28 while the rating is below about 4.3, 30 at 4.5, 32 at 4.9, 39-41 at the maximum;
  49-tick contracts from the start (20-28 in the first 10 ticks), never cancelled, +1 to +14 on 24-38% of them.
- **Sumac / Bot 8 / Wildcards**: about 30 at tick 100, then +1 per 28-40 ticks to 40 at tick 450; 3-4-tick
  contracts for 60 ticks (Wildcards: 3 then 12-16), then 40-tick contracts rolled (76-92% cancelled).
- **The five**: game 7: 40-42 from the first tick (Rival Leader 34-36 until tick 200), +1 offers (Q Jumper +3),
  50-tick rolled contracts; game 12: 29-33, stop at ticks 222-231; games 13, 17: 30-32 for 50 ticks, 27-28 until
  tick 200-250, then up to 39-42 with the rating (Echipa 13 in game 17: 28 28 28 29 33 37 39 41 40 from tick
  100), list price, 10-33% of contracts never activated and cancelled after two ticks, lengths 6, 6-32, 12-50, 50.
- **Moto1**: one store at 37-41 all game (rating 1.7), the other 27-30 until tick 100 then 36-40; 10- then
  15-tick contracts at +1, never cancelled.

### Start-up with little cash

Andrei 30% in game 12 (12,232 after the auction), from `probe_early.py`: tick 0: six contracts of 15-18 units
for 5 ticks at the cheapest supplier (100 units per tick, 9,000 = 74% of its cash), split 70/30 between its
two stores; price = the price that empties the shelf (52, 43-44, 48-50, 42, 39-37 at ticks 2-11; demand always
equals sales); every contract cancelled at its last tick but one and bought again; cash 9.6 thousand at tick
4, 15.2 at tick 10, 33.4 at tick 14; both stores full at 31 from tick 13-14 (206 + 85 units); score 283
thousand at tick 100. Diana 1 in game 13 (8,209): 68 units for 6 ticks at tick 0, then 3-tick contracts;
because the two cheap suppliers were full it needed 40 ticks at prices of 44-64 (ratings 2.2-2.4) and reached
full shelves at about tick 60; 257 thousand at tick 100. In game 17 (more cheap capacity: 5,687 per tick at
18-19) the same bots made 280-480 thousand by tick 100. Our Byte M3 Pro in game 7 (12,741): 3-tick contracts for
60 ticks, 159 thousand at tick 100.

### Places 1 to 4 against places 5 to 10 (preliminary: read from the tables above, not yet from a model)

- **Auction.** Customers at equal ratings, places 1-4 against places 5-10: game 7 364-474 against 252-396,
  game 12 388-498 against 367-413, game 13 444-520 against 237-338, game 17 452-681 against 383-530: more on
  average, with overlapping ranges except in game 13. Places 1-4 paid 75-95% of their cash (exceptions: Andrei
  70% in game 12, 48%; Ioan 1 in game 7, 54%). The winners' pattern in games 13 and 17: one top two-zone store
  (300-515 customers) for 67-93 thousand plus a second store of 100-170 customers for 4-9,600 in a quiet round. Paying 78-79 thousand for an ordinary store (Diana 1 and 3 in game
  12: 117-124 customers) or one store only (Stefan in game 13, Anise, Mace) is what places 5-13 did with the
  same shop. Money left over did not help: Bot 1 / λ / Cardamom / Echipa 14 kept 95-100 thousand and finished
  9th-14th.
- **Start-up.** Places 1-4 left the auction with 5-25 thousand and reached 2,000-4,500 per tick within the
  first 100 ticks by selling the little they could buy at the shelf-emptying price and re-investing all of it
  in 3-6-tick contracts (score at tick 100: 212-480 thousand). Not different from places 5-10 in games 12, 13
  and 17 (138-394 thousand there, most of them 211-394); in game 7 our own bot (159 thousand), Sumac (167; both
  3-tick contracts for 60 ticks) and Octabot (35; 10-tick contracts with 7,000 cash) lost 100-350 thousand
  here against the 268-386 thousand of the first four.
- **Supply.** Places 1-4 pay 18.7-20.4 per unit sold in every game (exception: Ioan 1 in game 12, 21.4):
  cheapest suppliers only, list price or +1, every contract rolled one tick before its end, 50-tick contracts
  from tick 61 (Echipa 13 in game 17 is the one top-four team that does not roll: 19.7). Places 5-10 that do not
  roll or buy at the 21-22-credit suppliers pay 21.5-23.6 (Octabot, Erikobot-2 in game 13, ω, Andreea 22.5
  with 19% over-buying); 8-tick contracts cost 26 (Bot 5, Bot 6, Mace in game 7).
- **Price.** Places 1-4 sell at a mean of 31.9-33.8 (exception: Andrei in game 13, 35.1): low early (27
  Diana, 31 Andrei, 28-29 Stefan: 0.44-0.50 of the reservation price) while ratings grow, higher at the end. The teams with a mean price of 35-38 are in places
  5-13 (ours 35.0-35.2 in games 7 and 12; Octabot 36.4; Rival Leader 37.6), those at 40-42 from the first tick
  in places 16-19. The low early price is paid back in the last 200 ticks: profit per tick in ticks 300-500
  is 4,770-8,320 for places 1-4 and 2,960-5,690 for places 5-10; in each game every top-four team is above
  every team of places 5-10, except Diana 3 in game 17 (6th, 5,689 against the 5,684 of Diana 1).
- **End of the game.** Diana, Stefan, Ioan 1 and the lifting Andrei are at 39-42 in the last 50 ticks (Diana's
  ramp ends there; Andrei 70% and the Andrei of games 13/17 go from 34-35 to 36, 39, 40 in the last 100 ticks);
  Nutmeg and Clove (places 1 and 2 of game 7) and Andrei 30% stay at 35 to the last tick. In game 12 the one
  Andrei bot that lifts is the best of the four, but its stores differ too. Contracts end with the game for
  everyone.

### What stays the same across the three maps

The same order of kinds: Diana's and Andrei's bots take three or four of the first four places on every map
they play; the two-store portfolio with one top store; cheapest-supplier supply at list or list + 1 with
rolling; the low price for the first 150-200 ticks and a higher one at the end; a cost of 19-20 per unit
sold; top stores at 50-95 thousand in every game (the eight dearest: 60-95, 65-85, 72-91, 52-93 thousand in
games 7, 12, 13, 17). What changes between the games: how many stores go for almost nothing (rounds without
a bid: 2, 1, 4, 10; stores sold under 1,000: 1, 3, 7, 8, in games 7, 12, 13, 17) and how fast the start is
(capacity at the cheapest suppliers: 3,079 / 3,508 / 5,687 units per tick on Sunday40 / practice13 /
practice17). Games 7 and 12 are the same map, so differences between them are the field, not the map.

## The shop as implemented (`_RealTeam.playing_actions`, resumed session)

One shared shop in `_RealTeam`, per-kind class attributes only where the exports differ:

- **Budget split.** One tick's spendable cash (`max_cash_share` = 0.9 of the balance) is shared between the
  team's stores in proportion to what each lacks (the old code gave the first store all of it; the real
  Andrei 30% split 70/30 between its stores from tick 0).
- **No stacking in queues.** The team's own queued units at a supplier count against its free room, and a
  supplier where an order of an earlier tick still waits (or one was just given up) gets no new order that
  tick: the team bridges at the next supplier (the old code re-ordered at the full cheapest supplier every
  tick and paid 20% on each cancel). A never-activated order is given up after `patience` ticks (Andrei
  kind 4: measured 2-4 for Andrei 70% / 30%; default 2).
- **Renewal never shrinks.** A contract cancelled one tick before its end is renewed first at the same
  supplier, at the length chosen for the whole order (the old code renewed 122 units as 68 when short).
- **Length.** The longest the store's share of the budget pays for the whole need, floor `start_duration`,
  cap `max_duration`; plus a cost guard (`COST_GUARD` = 0.8): never so short that a delivered unit
  (D paid ticks, D - 1 deliveries) costs more than 80% of the price the store sells at. Short contracts are
  what cash-poor teams sign while they sell at the shelf-emptying price (41-64); at 27-33 a 3-tick contract
  leaves no margin and the clone never gets out (Erikobot-1 in game 20 was stuck at 3 ticks, score ratio
  0.16 before the guard, 1.00 after).
- **Supplier choice.** Cheapest first; Diana only at list <= cheapest + 1 (`max_over_cheapest`); Octabot,
  Erikobot and Ioan 1 of game 12 where the most room is free (`most_room`: 92-96% of their units came from
  the 21-credit suppliers of Sunday40, the largest; with that rule the share of the Andrei clones at the
  18-credit suppliers went from 39-55% to 58-89%, real 67-89%).
- **Offer.** `premium` over list, from a utilisation `premium_from`; Diana of game 13 only at suppliers dearer
  than the cheapest (`premium_above_cheapest`).
- **Pieces.** The Andrei kind cuts an order into up to six contracts of at least 12 units (`PIECE_MIN`), never
  past the live-contract limit (`CONTRACT_MARGIN`).
- **Price.** The kind's path (`_level`, in Sunday40 credits, scaled by the map's reservation price), or the
  shelf-emptying price when stock is short. Diana's path is a ramp in time (27 until 32% of the game, then
  +1 per 4.6% of the game, at most 41; 40 as soon as the rating is at the maximum), for all Diana clones.

## Assumptions, open questions, things not explained

- The cap rules of the ladders are statistical fits, not the bots' formulas (game 12: 23 caps, sd 0.27 in
  logs); Nutmeg/Clove's low caps in round 18 of game 7 and Clove's 23,118 on a 118-customer store in round 1
  are not explained.
- Diana's small first bids in game 17 (6.5-17 thousand on stores of 114-203 customers) follow no rule I could
  read; rejected bids are invisible in the exports (only accepted bids are logged).
- Stefan 2 in game 7 (533 cash left) signed nothing for about 280 ticks, and the three Stefans of game 17
  never bid: treated as breakdowns, not as behaviour to clone (line-up `real17` carries three idle seats,
  `real_idle`; in `real20b` Stefan 2 plays the ordinary Stefan clone, hence its 2.7x in the replay).
- The simulated auction gives every bid in time; on the server our bots lost bids to HTTP 429 (postmortem
  report) and the real `gpt62_apex_v2` missed rounds 1-6 of game 13 (connection down): our seats' auction
  results on the server are not what our bots would get with a working connection, which is part of the
  difference between the "our seat" columns.
- The five of one author stop at ticks 222-231 in game 12 only (crash or kill): cloned for `real20` as it
  happened; in the other games they play to the end.
- Rules read in the resumed session: the Andrei ladder opens with exactly cap / 18 (cap / 15 for Andrei 30%),
  so its caps are known for every round it opened, won or lost (`ladder_caps.py`); in its last 1.5 s it adds
  only its opening bid (game 13, round 20); Stefan never bids above 85% of cash (game 13); Fennel / Bot 2 /
  gamma bid 35,750 from round 18 and 25,700 from round 27 of 40 whatever the store; Bot 3 bids 70,000 at 9.66 s
  on every two-zone store (refused where the visible bid is higher, so seen only where it won); Diana's price
  ramp is by time, not by rating.
- Not reproduced: Erikobot-1's 92,000 in game 20 (the clone's cap is 78%); the Diana targeting of top stores
  (see STATUS); Wildcard2's 74% bid in game 20 (34-36% in game 17); the five of one author bidding big only in
  round 1 is a rule read from two games (13 and 20).
- Where a `realfield` clone can replace one of the group `observed`: `house_leader` -> the Andrei ladder
  clones (the "House" bots at the top of game 7 are Andrei's ladder bots, and they sell at 31-35 by time, not
  at 0.8 of the profit price; Nutmeg / Clove replay at 0.92 / 0.85 of their real score); `human_leader` -> the
  Diana and Stefan clones (0.94-1.15); `high_pricer` -> the five as they played in game 7 (0.83-1.07);
  `rating_investor` -> the Diana clone (Diana 3 of game 20 at 1.04). The group `observed` is left as it is.
