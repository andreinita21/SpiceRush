# Real-field clones (`realfield`): status, commands, forensics

Opponent group `realfield` (`src/spicebot/sim/opponents/realfield.py`): simulator opponents that play like
the real teams met on the teams' practice server, built from the full server exports of five practice
matches (`battles/exports/<match>/`). Branch `apex-realfield`, worktree
`/home/razvan/SpiceRush-wt/apex-realfield`.

## STATUS (2026-12-06 05:30, resumed session; checkpoint 07:00)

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
# the clones' auction against the real one (real order of the stores; RF_ROUNDS=1 prints every round)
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

### Auction: 10 simulated auctions in the real order of the stores, every team in its seat

Columns: rank, team, the seat's bot, stores real / simulated, price paid real -> simulated (sd), customers at
equal ratings real -> simulated (sd).

Game 12 (Sunday40):

```
 1 Diana 2        real_diana2          2/2.0   90,161 ->  81,485 ( 5,799)    432 ->  361 ( 69)
 2 Andrei 70%     real_andrei70        2/1.0   48,255 ->  38,633 (22,190)    449 ->  253 ( 55)
 3 Ioan 1         real_ioan1           2/1.8   78,748 ->  63,250 ( 3,509)    497 ->  487 ( 90)
 4 Andrei 30%     real_andrei30        2/2.0   87,768 ->  60,516 (12,968)    387 ->  390 ( 23)
 5 Andrei 5%      real_andrei5         2/1.5   91,745 ->  77,125 (14,625)    413 ->  372 ( 83)
 6 Stefan 1       real_stefan1         2/2.0   93,243 ->  91,549 ( 3,101)    381 ->  345 ( 50)
 7 Byte M3 Pro    enhanced_v2          2/2.0   57,006 ->  85,515 ( 4,040)    371 ->  498 ( 43)
 8 Andrei 20%     real_andrei20        2/2.0   91,231 ->  69,795 (11,005)    367 ->  398 ( 29)
 9 Octabot 4      real_octabot4        2/2.0   48,656 ->  37,059 (10,617)    377 ->  387 ( 58)
10 Octabot 3      real_octabot3        2/2.0   46,605 ->  34,744 (11,171)    381 ->  389 ( 21)
11 Stefan 2       real_stefan2         2/2.0   87,501 ->  90,280 ( 3,229)    283 ->  332 ( 61)
12 Diana 3        real_diana3          2/2.0   93,750 ->  74,388 (12,553)    244 ->  269 ( 47)
13 Diana 1        real_diana1          2/2.0   80,401 ->  75,863 (10,752)    223 ->  251 ( 45)
14 Ioan 2         real_ioan2           2/2.0   68,282 ->  70,877 ( 1,178)    262 ->  286 ( 50)
15 Byte M3 Pro 2  adaptive             2/2.0   20,060 ->   1,108 (     2)    223 ->  246 ( 18)
16 Q Jumper       real_q_jumper        2/2.0   14,519 ->  34,211 (21,834)    269 ->  297 ( 60)
17 Echipa 13      real_echipa13        2/2.0   11,731 ->  20,788 (27,066)    240 ->  278 ( 69)
18 Rival Leader   real_rival_leader    2/2.0   62,105 ->  55,486 ( 3,297)    366 ->  381 ( 17)
19 Sniper         real_sniper          2/1.8   72,897 ->   8,990 (17,672)    407 ->  244 ( 59)
20 Echipa 14      real_echipa14        1/1.9       50 ->      95 (    15)    127 ->  236 ( 54)
closing prices, sum by third of the auction (real -> sim mean): rounds 1-13: 451,167 -> 424,810 | rounds 14-26: 588,205 -> 494,778 | rounds 27-40: 205,342 -> 152,168
total paid: 1,244,714 -> 1,071,756; stores without a winner: 1 -> 2.0; sold under 1,000: 3 -> 8.6
top four, customers real -> sim: Diana 2 432 -> 361, Andrei 70% 449 -> 253, Ioan 1 497 -> 487, Andrei 30% 387 -> 390
```

Game 13 (practice13):

```
 1 Diana 1        real_diana13         2/2.0   91,791 ->  93,152 ( 1,238)    520 ->  513 ( 50)
 2 Diana 2        real_diana13         2/2.0   91,865 ->  93,354 ( 1,696)    507 ->  510 ( 80)
 3 Andrei         real_andrei          2/2.0   88,521 ->  75,156 (18,484)    444 ->  445 ( 54)
 4 Diana 3        real_diana13         2/2.0   91,892 ->  93,528 ( 1,575)    449 ->  527 ( 31)
 5 Stefan 1       real_stefan13        1/1.0   77,827 ->  83,979 ( 1,933)    281 ->  293 ( 17)
 6 Bot 2          real_fixed35         2/2.0   61,450 ->  61,450 (     0)    288 ->  292 ( 48)
 7 Stefan 2       real_stefan13        1/1.0   81,067 ->  84,124 ( 1,780)    338 ->  293 ( 17)
 8 Erikobot-2     real_erikobot        2/2.0   71,615 ->  14,917 (22,276)    304 ->  223 ( 37)
 9 Bot 1          real_scavenger       2/2.0    4,375 ->   2,095 ( 1,729)    237 ->  209 ( 25)
10 Echipa 14      real_echipa14_late   2/2.0   59,655 ->     754 (    79)    298 ->  218 ( 50)
11 Byte M3 Pro    gpt62_apex_v2        2/2.0   21,136 ->  74,978 ( 3,126)    254 ->  306 ( 32)
12 Bot 5          real_bot5            2/2.0   78,880 ->  78,880 (     0)    376 ->  374 ( 24)
13 Byte M3 Pro 2  gpt62_blackout_v2    2/2.0   84,171 ->  60,460 (13,204)    338 ->  341 ( 49)
14 Bot 4          real_bot4            1/2.0   65,000 ->  55,569 (12,182)    261 ->  376 ( 51)
15 Bot 8          real_bot8            2/2.0   43,482 ->  46,436 ( 2,256)    251 ->  284 ( 29)
16 Erikobot-1     real_erikobot        2/2.0   33,230 ->  10,399 (20,984)    340 ->  211 ( 41)
17 Echipa 13      real_echipa13_late   2/1.7      600 ->     148 (   192)    188 ->  210 ( 89)
18 Bot 3          real_bot3            1/2.0   70,000 ->  91,000 (     0)    180 ->  401 ( 65)
19 Bot 6          real_bot6            2/2.0   77,500 ->  57,808 (13,362)    336 ->  367 ( 34)
20 Bot 7          real_bot7            2/1.6   43,084 ->  37,441 (22,507)    512 ->  310 (119)
closing prices, sum by third of the auction (real -> sim mean): rounds 1-13: 385,872 -> 412,896 | rounds 14-26: 378,210 -> 377,614 | rounds 27-40: 473,059 -> 325,119
total paid: 1,237,141 -> 1,115,629; stores without a winner: 4 -> 2.7; sold under 1,000: 7 -> 9.3
top four, customers real -> sim: Diana 1 520 -> 513, Diana 2 507 -> 510, Andrei 444 -> 445, Diana 3 449 -> 527
```

Game 7 (Sunday40):

```
 1 Nutmeg House   real_andrei7         2/2.0   75,128 ->  63,836 (11,023)    474 ->  406 ( 41)
 2 Clove House    real_andrei7         2/2.0   92,690 ->  48,608 (23,016)    364 ->  412 ( 65)
 3 Ioan 1         real_ioan1_7         2/1.7   53,548 ->  66,468 ( 5,303)    432 ->  428 (126)
 4 Stefan 1       real_stefan1         2/2.0   94,884 ->  94,802 ( 3,260)    400 ->  393 ( 51)
 5 Byte M3 Pro    enhanced_v2          2/2.0   87,259 ->  82,400 ( 3,175)    390 ->  516 ( 38)
 6 Sumac House    real_sumac           2/1.9   88,000 ->  86,354 ( 7,520)    383 ->  426 ( 87)
 7 Andreea (Andre real_andreea         2/2.0   71,271 ->  15,757 ( 6,888)    396 ->  254 ( 32)
 8 Fennel House   real_fixed35         2/2.0   61,450 ->  61,450 (     0)    252 ->  247 (  4)
 9 Ioan 2         real_ioan2           2/2.0   54,565 ->  72,138 ( 1,578)    363 ->  293 ( 37)
10 Anise House    real_andrei5         1/2.0   75,422 ->  91,750 (     0)    264 ->  472 ( 64)
11 Octabot        real_octabot7        2/2.0   93,000 ->  91,090 (   230)    426 ->  395 ( 13)
12 Rival Leader   real_rival_leader7   2/2.0   65,859 ->  12,328 ( 1,242)    330 ->  246 ( 20)
13 Moto1          real_moto1           2/2.0   60,081 ->  55,515 ( 4,422)    315 ->  354 ( 23)
14 Cardamom House real_scavenger       2/2.0    4,246 ->   4,027 ( 2,542)    255 ->  246 ( 14)
15 Mace House     real_bot3            1/2.0   70,000 ->  91,000 (     0)    254 ->  403 ( 26)
16 Sniper         real_sniper7         2/1.7    7,375 ->   8,175 ( 3,374)    276 ->  211 ( 91)
17 Echipa 13      real_echipa13_7      2/2.0   74,016 ->  14,732 ( 1,722)    267 ->  238 (  0)
18 Q Jumper       real_q_jumper7       2/1.4   11,849 ->   5,567 ( 4,027)    231 ->  171 ( 92)
19 Echipa 14      real_echipa14_7      2/1.6   14,052 ->   7,289 ( 4,054)    254 ->  202 ( 80)
20 Stefan 2       real_stefan2         2/2.0   99,467 ->  95,130 ( 2,999)    376 ->  388 ( 35)
closing prices, sum by third of the auction (real -> sim mean): rounds 1-13: 438,967 -> 396,526 | rounds 14-26: 375,514 -> 367,576 | rounds 27-40: 439,681 -> 304,314
total paid: 1,254,162 -> 1,068,416; stores without a winner: 2 -> 1.7; sold under 1,000: 1 -> 1.6
top four, customers real -> sim: Nutmeg House 474 -> 406, Clove House 364 -> 412, Ioan 1 432 -> 428, Stefan 1 400 -> 393
```

Game 17 (practice17):

```
 1 Diana 2        real_diana17         2/2.0   75,060 ->  80,540 ( 5,857)    681 ->  556 ( 49)
 2 α              real_andrei          2/2.0   84,305 ->  73,178 (22,971)    551 ->  518 ( 49)
 3 Diana 1        real_diana17         2/2.0   77,264 ->  87,041 ( 7,653)    452 ->  555 ( 80)
 4 Echipa 13      real_echipa13_late   2/2.0   83,677 ->  16,411 (29,586)    479 ->  343 ( 86)
 5 ω              real_bot4            2/2.0   62,897 ->  64,144 ( 7,413)    484 ->  652 (148)
 6 Diana 3        real_diana17         2/2.0   93,421 ->  82,757 ( 7,683)    486 ->  509 ( 46)
 7 Erikobot-2     real_erikobot        2/2.0   23,303 ->  29,374 ( 8,957)    530 ->  332 ( 44)
 8 Sniper         real_sniper_late     2/2.0   50,872 ->  36,391 ( 5,977)    417 ->  485 (147)
 9 λ              real_scavenger       2/2.0      666 ->   3,817 ( 3,101)    383 ->  303 ( 44)
10 Wildcard2      real_wildcard2       2/2.0   63,424 ->  62,380 (     0)    390 ->  391 ( 50)
11 Wildcard1      real_wildcard1       2/1.9   90,150 ->  89,990 (   330)    379 ->  356 (124)
12 Echipa 14      real_echipa14_late   2/2.0      100 ->   1,842 ( 3,095)    348 ->  288 ( 53)
13 π              real_bot3            2/2.0   91,000 ->  91,000 (     0)    408 ->  537 ( 84)
14 Byte M3 Pro    gemini_plan          1/1.0   21,052 ->  28,642 (20,098)    290 ->  199 ( 27)
15 γ              real_fixed35         2/2.0   61,450 ->  61,450 (     0)    242 ->  322 ( 37)
16 Erikobot-1     real_erikobot        1/2.0        2 ->  23,120 ( 6,498)    183 ->  355 ( 34)
17 Stefan 1       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0)
18 Stefan 2       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0)
19 Stefan 3       real_idle            0/0.0        0 ->       0 (     0)      0 ->    0 (  0)
closing prices, sum by third of the auction (real -> sim mean): rounds 1-13: 407,267 -> 448,578 | rounds 14-26: 251,463 -> 268,741 | rounds 27-40: 219,913 -> 114,759
total paid: 878,643 -> 832,078; stores without a winner: 10 -> 9.1; sold under 1,000: 8 -> 6.7
top four, customers real -> sim: Diana 2 681 -> 556, α 551 -> 518, Diana 1 452 -> 555, Echipa 13 479 -> 343
```

Game 20 (practice20):

```
 1 Diana 3        real_diana17         2/2.0   74,185 ->  86,859 ( 9,319)    484 ->  443 ( 33)
 2 αZ             real_alphaz          2/2.0   79,442 ->  80,759 (   521)    415 ->  458 ( 64)
 3 Diana 1        real_diana17         2/2.0   83,660 ->  90,823 ( 6,567)    440 ->  427 ( 34)
 4 Stefan 1       real_stefan1         2/2.0   89,504 ->  91,825 ( 3,619)    430 ->  343 ( 58)
 5 β              real_andreea         2/2.0   49,912 ->  14,684 (23,177)    389 ->  291 ( 60)
 6 π              real_bot3            2/2.0   91,000 ->  91,000 (     0)    484 ->  466 ( 37)
 7 Erikobot-1     real_erikobot        2/2.0   92,830 ->  26,437 (14,195)    472 ->  281 ( 34)
 8 Sniper         real_sniper_late     2/2.0   75,857 ->  44,974 ( 7,762)    392 ->  462 ( 51)
 9 Erikobot-2     real_erikobot        2/2.0    4,338 ->  19,670 (11,279)    312 ->  292 ( 46)
10 Stefan 3       real_stefan13        1/1.0   85,230 ->  63,096 (15,300)    330 ->  219 ( 37)
11 λ              real_scavenger       2/2.0    3,250 ->   8,076 ( 1,496)    295 ->  261 ( 43)
12 Echipa 14      real_echipa14_late   2/2.0    1,204 ->   4,027 ( 4,763)    288 ->  297 (101)
13 Wildcard2      real_wildcard2       2/2.0   78,688 ->  62,380 (     0)    353 ->  316 ( 55)
14 Stefan 2       real_stefan2         2/2.0   84,113 ->  90,031 ( 3,479)    284 ->  329 ( 69)
15 Diana 2        real_diana17         2/2.0   90,345 ->  83,654 ( 7,973)    377 ->  419 ( 26)
16 γ              real_fixed35         2/2.0   61,450 ->  61,450 (     0)    289 ->  304 ( 23)
17 φ              real_bot5            2/2.0   78,880 ->  78,880 (     0)    390 ->  398 ( 54)
18 κ              real_andrei          1/2.0   14,342 ->  81,638 ( 6,811)    147 ->  433 ( 51)
19 Echipa 13      real_echipa13_late   1/1.9   11,908 ->   1,144 (   400)    132 ->  263 ( 50)
closing prices, sum by third of the auction (real -> sim mean): rounds 1-13: 505,569 -> 627,962 | rounds 14-26: 212,679 -> 267,210 | rounds 27-40: 431,890 -> 186,237
total paid: 1,150,138 -> 1,081,408; stores without a winner: 5 -> 3.1; sold under 1,000: 6 -> 4.8
top four, customers real -> sim: Diana 3 484 -> 443, αZ 415 -> 458, Diana 1 440 -> 427, Stefan 1 430 -> 343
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
 1 Diana 2          2,771,469 -> 2,265,600 (0.82) |  3.0 |  432 ->  433 |  90 ->  81
 2 Andrei 70%       2,347,888 -> 1,418,002 (0.60) | 11.2 |  449 ->  294 |  48 ->  63
 3 Ioan 1           2,236,690 -> 2,082,518 (0.93) |  4.5 |  497 ->  460 |  79 ->  62
 4 Andrei 30%       2,161,774 -> 1,646,921 (0.76) |  7.2 |  387 ->  359 |  88 ->  61
 5 Andrei 5%        2,019,823 -> 1,784,269 (0.88) |  6.5 |  413 ->  414 |  92 ->  84
 6 Stefan 1         1,950,846 -> 1,603,402 (0.82) |  8.0 |  381 ->  342 |  93 ->  92
 7 Byte M3 Pro      1,839,688 -> 2,137,550 (1.16) |  3.8 |  371 ->  483 |  57 ->  84
 8 Andrei 20%       1,797,938 -> 1,985,647 (1.10) |  4.8 |  367 ->  390 |  91 ->  77
 9 Octabot 4        1,683,295 -> 1,139,963 (0.68) | 12.5 |  377 ->  286 |  49 ->  30
10 Octabot 3        1,644,139 -> 1,217,193 (0.74) | 11.8 |  381 ->  326 |  47 ->  42
11 Stefan 2         1,429,089 -> 1,578,866 (1.10) |  8.8 |  283 ->  329 |  88 ->  92
12 Diana 3          1,270,715 -> 1,671,675 (1.32) |  7.0 |  244 ->  313 |  94 ->  78
13 Diana 1          1,202,082 -> 1,755,474 (1.46) |  9.5 |  223 ->  313 |  80 ->  83
14 Ioan 2           1,119,853 -> 1,324,408 (1.18) | 11.2 |  262 ->  272 |  68 ->  73
15 Byte M3 Pro 2    1,062,186 -> 1,429,375 (1.35) | 10.2 |  223 ->  246 |  20 ->  31
16 Q Jumper           592,383 ->   642,064 (1.08) | 16.8 |  269 ->  281 |  15 ->  19
17 Echipa 13          575,227 ->   714,786 (1.24) | 16.2 |  240 ->  353 |  12 ->  37
18 Rival Leader       279,064 ->   160,580 (0.58) | 18.8 |  366 ->  412 |  62 ->  64
19 Sniper             115,111 ->   212,992 (1.85) | 18.2 |  407 ->  229 |  73 ->   0
20 Echipa 14           24,280 ->    63,778 (2.63) | 20.0 |  127 ->  165 |   0 ->   0
place 1: real 2,771,469, sim 2,668,997 (0.96)
place 4: real 2,161,774, sim 1,973,157 (0.91)
place 10: real 1,644,139, sim 1,411,234 (0.86)
```

```
real13 (game13 on practice13): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'opponent', 'name': 'gpt62_apex_v2'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 1          2,532,588 -> 2,036,874 (0.80) |  3.0 |  520 ->  471 |  92 ->  93
 2 Diana 2          2,322,022 -> 2,122,952 (0.91) |  2.8 |  507 ->  510 |  92 ->  93
 3 Andrei           1,967,968 -> 2,010,244 (1.02) |  3.2 |  444 ->  415 |  89 ->  75
 4 Diana 3          1,942,699 -> 1,854,235 (0.95) |  4.5 |  449 ->  445 |  92 ->  92
 5 Stefan 1         1,529,364 -> 1,145,186 (0.75) | 13.0 |  281 ->  237 |  78 ->  66
 6 Bot 2            1,401,414 -> 1,212,256 (0.87) | 12.0 |  288 ->  251 |  61 ->  61
 7 Stefan 2         1,395,370 -> 1,232,690 (0.88) | 11.2 |  338 ->  231 |  81 ->  69
 8 Erikobot-2       1,358,551 ->   977,320 (0.72) | 15.0 |  304 ->  294 |  72 ->  41
 9 Bot 1            1,229,364 -> 1,252,526 (1.02) | 11.8 |  237 ->  238 |   4 ->   7
10 Echipa 14        1,097,828 -> 1,275,452 (1.16) | 11.8 |  298 ->  255 |  60 ->   1
11 Byte M3 Pro      1,024,010 -> 1,178,429 (1.15) | 12.5 |  254 ->  257 |  21 ->  62
12 Bot 5            1,006,007 -> 1,094,314 (1.09) | 14.2 |  376 ->  392 |  79 ->  79
13 Byte M3 Pro 2    1,001,544 -> 1,301,390 (1.30) | 10.5 |  338 ->  317 |  84 ->  79
14 Bot 4              967,758 -> 1,679,554 (1.74) |  6.2 |  261 ->  436 |  65 ->  64
15 Bot 8              960,007 -> 1,408,206 (1.47) |  9.8 |  251 ->  315 |  43 ->  48
16 Erikobot-1         827,359 ->   888,449 (1.07) | 17.5 |  340 ->  238 |  33 ->  14
17 Echipa 13          826,159 -> 1,572,796 (1.90) |  7.5 |  188 ->  309 |   1 ->  11
18 Bot 3              773,512 -> 1,820,104 (2.35) |  4.5 |  180 ->  446 |  70 ->  91
19 Bot 6               72,262 ->   412,662 (5.71) | 19.0 |  336 ->  299 |  78 ->  61
20 Bot 7               19,463 ->    48,865 (2.51) | 20.0 |  512 ->  345 |  43 ->  51
place 1: real 2,532,588, sim 2,414,568 (0.95)
place 4: real 1,942,699, sim 1,802,153 (0.93)
place 10: real 1,097,828, sim 1,296,500 (1.18)
```

```
real17 (game17 on practice17): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'opponent', 'name': 'gemini_plan'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 2          3,178,791 -> 2,219,450 (0.70) |  5.5 |  681 ->  476 |  75 ->  81
 2 α                2,518,464 -> 2,613,374 (1.04) |  4.0 |  551 ->  543 |  84 ->  86
 3 Diana 1          2,345,771 -> 2,250,536 (0.96) |  5.2 |  452 ->  497 |  77 ->  86
 4 Echipa 13        2,283,991 -> 1,853,660 (0.81) |  8.8 |  479 ->  363 |  84 ->  22
 5 ω                2,176,650 -> 1,992,260 (0.92) |  8.0 |  484 ->  459 |  63 ->  65
 6 Diana 3          2,153,224 -> 2,419,910 (1.12) |  3.8 |  486 ->  542 |  93 ->  82
 7 Erikobot-2       2,125,730 -> 1,258,799 (0.59) | 14.5 |  530 ->  356 |  23 ->  38
 8 Sniper           1,999,980 -> 2,196,802 (1.10) |  5.8 |  417 ->  401 |  51 ->  43
 9 λ                1,865,354 -> 1,887,440 (1.01) |  9.0 |  383 ->  375 |   1 ->   2
10 Wildcard2        1,857,962 -> 1,612,360 (0.87) | 11.5 |  390 ->  342 |  63 ->  62
11 Wildcard1        1,840,022 -> 1,691,390 (0.92) | 10.5 |  379 ->  414 |  90 ->  90
12 Echipa 14        1,714,927 -> 1,921,603 (1.12) |  8.2 |  348 ->  355 |   0 ->   6
13 π                1,629,039 -> 2,292,007 (1.41) |  6.0 |  408 ->  490 |  91 ->  91
14 Byte M3 Pro      1,131,196 -> 1,092,934 (0.97) | 14.8 |  290 ->  326 |  21 ->  29
15 γ                1,048,945 -> 2,212,336 (2.11) |  5.2 |  242 ->  484 |  61 ->  61
16 Erikobot-1         818,543 -> 1,053,086 (1.29) | 15.2 |  183 ->  280 |   0 ->  23
17 Stefan 1           100,000 ->   100,000 (1.00) | 17.0 |    0 ->    0 |   0 ->   0
18 Stefan 2           100,000 ->   100,000 (1.00) | 18.0 |    0 ->    0 |   0 ->   0
19 Stefan 3           100,000 ->   100,000 (1.00) | 19.0 |    0 ->    0 |   0 ->   0
place 1: real 3,178,791, sim 2,900,566 (0.91)
place 4: real 2,283,991, sim 2,322,394 (1.02)
place 10: real 1,857,962, sim 1,779,853 (0.96)
```

```
real20b (game7 on sunday40): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'spicebot', 'strategy': 'enhanced_v2'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Nutmeg House     2,530,504 -> 2,299,588 (0.91) |  4.8 |  474 ->  419 |  75 ->  85
 2 Clove House      2,201,259 -> 2,287,470 (1.04) |  3.0 |  364 ->  453 |  93 ->  75
 3 Ioan 1           2,169,679 -> 2,143,998 (0.99) |  6.0 |  432 ->  416 |  54 ->  64
 4 Stefan 1         1,997,842 -> 1,758,623 (0.88) |  8.8 |  400 ->  339 |  95 ->  93
 5 Byte M3 Pro      1,743,864 -> 2,275,346 (1.30) |  3.0 |  390 ->  467 |  87 ->  80
 6 Sumac House      1,707,251 -> 1,977,840 (1.16) |  6.8 |  383 ->  405 |  88 ->  80
 7 Andreea (Andrei  1,652,610 -> 1,437,882 (0.87) | 11.5 |  396 ->  233 |  71 ->  23
 8 Fennel House     1,576,010 -> 1,225,130 (0.78) | 13.5 |  252 ->  243 |  61 ->  61
 9 Ioan 2           1,573,647 -> 1,444,246 (0.92) | 11.2 |  363 ->  291 |  55 ->  70
10 Anise House      1,408,158 -> 2,125,878 (1.51) |  5.5 |  264 ->  438 |  75 ->  92
11 Octabot          1,374,081 -> 1,575,698 (1.15) |  9.8 |  426 ->  371 |  93 ->  72
12 Rival Leader     1,320,739 -> 1,056,104 (0.80) | 16.2 |  330 ->  266 |  66 ->  12
13 Moto1            1,299,779 -> 1,348,520 (1.04) | 11.8 |  315 ->  356 |  60 ->  55
14 Cardamom House   1,296,789 -> 1,243,395 (0.96) | 14.2 |  255 ->  213 |   4 ->   5
15 Mace House         973,488 -> 2,160,196 (2.22) |  5.2 |  254 ->  455 |  70 ->  91
16 Sniper             915,529 ->   867,237 (0.95) | 17.2 |  276 ->  277 |   7 ->  10
17 Echipa 13          875,667 ->   802,074 (0.92) | 18.0 |  267 ->  236 |  74 ->  16
18 Q Jumper           773,972 ->   777,530 (1.00) | 18.5 |  231 ->  261 |  12 ->   8
19 Echipa 14          748,456 ->   722,324 (0.97) | 18.5 |  254 ->  227 |  14 ->   7
20 Stefan 2           743,536 -> 1,833,878 (2.47) |  6.5 |  376 ->  333 |  99 ->  91
place 1: real 2,530,504, sim 2,957,371 (1.17)
place 4: real 1,997,842, sim 2,147,272 (1.07)
place 10: real 1,408,158, sim 1,504,044 (1.07)
```

```
realg20 (game20 on practice20): 4 whole games, seed 'realfield-confirm'; focus = {'kind': 'spicebot', 'strategy': 'enhanced_v3'}
rk team             real score -> sim mean (ratio) | sim rank | customers real -> sim | paid % real -> sim
 1 Diana 3          1,869,035 -> 1,556,198 (0.83) |  5.2 |  484 ->  439 |  74 ->  90
 2 αZ               1,784,134 -> 1,381,935 (0.77) |  9.0 |  415 ->  348 |  79 ->  81
 3 Diana 1          1,725,183 -> 1,535,326 (0.89) |  6.5 |  440 ->  415 |  84 ->  77
 4 Stefan 1         1,714,802 -> 1,357,857 (0.79) |  9.2 |  430 ->  358 |  90 ->  92
 5 β                1,704,884 -> 1,475,020 (0.87) |  7.2 |  389 ->  327 |  50 ->  12
 6 π                1,693,121 -> 1,478,664 (0.87) |  7.5 |  484 ->  421 |  91 ->  91
 7 Erikobot-1       1,527,236 ->   948,123 (0.62) | 16.8 |  472 ->  244 |  93 ->  20
 8 Sniper           1,496,924 -> 1,042,198 (0.70) | 13.0 |  392 ->  250 |  76 ->  22
 9 Erikobot-2       1,425,374 -> 1,133,758 (0.80) | 13.5 |  312 ->  303 |   4 ->  25
10 Stefan 3         1,424,105 ->   830,896 (0.58) | 19.0 |  330 ->  196 |  85 ->  56
11 λ                1,330,869 -> 1,171,975 (0.88) | 12.8 |  295 ->  272 |   3 ->   9
12 Echipa 14        1,283,214 -> 1,172,316 (0.91) | 13.0 |  288 ->  254 |   1 ->   1
13 Wildcard2        1,245,834 -> 1,138,214 (0.91) | 13.5 |  353 ->  298 |  79 ->  62
14 Stefan 2         1,228,221 -> 1,272,873 (1.04) | 10.5 |  284 ->  335 |  84 ->  90
15 Diana 2          1,107,218 -> 1,534,424 (1.39) |  6.0 |  377 ->  390 |  90 ->  77
16 γ                1,076,641 ->   940,023 (0.87) | 18.0 |  289 ->  240 |  61 ->  61
17 φ                  952,808 -> 1,049,484 (1.10) | 15.2 |  390 ->  366 |  79 ->  79
18 κ                  631,434 -> 1,696,286 (2.69) |  2.8 |  147 ->  431 |  14 ->  80
19 Echipa 13          593,084 -> 1,405,125 (2.37) |  7.2 |  132 ->  324 |  12 ->  14
   focus (extra seat) sim mean 1,619,012 | rank  4.0
place 1: real 1,869,035, sim 1,866,955 (1.00)
place 4: real 1,714,802, sim 1,613,288 (0.94)
place 10: real 1,424,105, sim 1,264,975 (0.89)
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
then 785; Andrei's shop: 94% cancelled, unit cost 19.36), beta (`real_andreea`: the +50 ladder, x1.3-1.5
answers, one-zone stores for 23-26 thousand late), kappa (`real_andrei`: openings exactly cap / 18, caps 0.74-0.77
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
