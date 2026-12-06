# Real-field clones (`realfield`): status, commands, forensics

Opponent group `realfield` (`src/spicebot/sim/opponents/realfield.py`): simulator opponents that play like
the real teams met on the teams' practice server, built from the full server exports of four practice
matches (`battles/exports/<match>/`). Branch `apex-realfield`, worktree `/home/razvan/SpiceRush-wt/apex-realfield`.

## STATUS AT PAUSE (2026-12-06, work stopped on the coordinator's order)

The work is **unfinished**. Nothing below is a confirmed result: every number measured so far comes from
development seeds (`realfield-dev*`), no `realfield-confirm*` run exists yet.

### Finished and committed

- Merge of `apex-predator` (949e05c) into this branch (`e61cf10`); conflicts in `arena/apex_bench.py`,
  `arena/core.py`, `sim/opponents/__init__.py` resolved keeping both sides (groups `observed` and `realfield`).
- Maps of games 13 and 17 as arena maps: `arena/maps/practice13.json`, `arena/maps/practice17.json` (format of
  `sunday40.json`, store/zone/supplier ids are the server's database ids), registered in `SAVED_MAPS` of
  `arena/duel.py` (`--map` choices) and in the cell check of `arena/apex_bench.py` (`e98f105`).
- 18 clones of the game-12 field (first version, written from the partial E43 tables, **not yet re-fitted to
  the full exports**): `real_andrei70/30/20/5`, `real_diana1/2/3`, `real_stefan1/2`, `real_ioan1/2`,
  `real_octabot3/4`, `real_rival_leader`, `real_q_jumper`, `real_echipa13`, `real_sniper`, `real_echipa14`.
  Line-up `real20` in `arena/duel.py` (18 clones + SpiceBot `adaptive`), cell `real20:sunday40:seq` under the
  set `real` of `arena/apex_bench.py`, `FIELD_PARAMS = {"real20": {"auctionRoundDurationSeconds": 10}}`.
- Hooks outside my files (smallest possible): `sim/auction.py` asks an agent that defines
  `auction_slice(index, slices) -> bool` at every polling slice (the clones need the round clock: real bots bid
  at fixed seconds of the 10 s round); `FIELD_PARAMS` in `arena/duel.py` / `arena/apex_bench.py` (a line-up
  brings its game parameters: the real-field line-ups play 10 s rounds, 40 slices, so that "the last 250 ms"
  is one slice as on the server).
- Analysis tools in `experiments/realfield/` (all read the exports in place, run with `python3 -I`):
  `extract.py` (per team: shop path, supply table, JSON), `bids.py` (per team: every round it bid in),
  `probe_dense.py` (one line per auction round with every accepted bid and its second), `probe_early.py`
  (first N ticks of one team: cash, shelf, contracts signed and cancelled), `probe_mkmap.py` (export -> arena
  map), `probe_fitv.py` (fit of the Andrei ladder cap, game 12; reads the old partial export layout).
- Validation harness `experiments/realfield/replay.py`: shop replay with the real auction outcome (every store
  to its real owner, every team its real cash, every clone in its real team's seat), compared per team with
  the export. Works for game 12 only so far (`REAL_TEAMS` in `realfield.py` has only `game12`).

### Measured so far (development seed only)

`PYTHONPATH=src $PY experiments/realfield/replay.py game12 --seeds 1` (seed `realfield-dev/game12/0`, 10 s per
game), clone score / real score at tick 500, first version of the clones:

| real team (rank) | real | clone | ratio | real/clone score at tick 100 | cost per unit sold real/clone |
|---|---|---|---|---|---|
| Diana 2 (1) | 2,771,469 | 2,553,621 | 0.92 | 277k / 267k | 19.3 / 20.4 |
| Andrei 70% (2) | 2,347,888 | 1,809,269 | 0.77 | 346k / 233k | 19.4 / 21.5 |
| Ioan 1 (3) | 2,236,690 | 2,724,115 | 1.22 | 225k / 362k | 21.4 / 20.6 |
| Andrei 30% (4) | 2,161,774 | 1,657,280 | 0.77 | 283k / 142k | 19.0 / 21.1 |
| Andrei 5% (5) | 2,019,823 | 1,487,823 | 0.74 | 256k / 142k | 19.7 / 21.6 |
| Stefan 1 (6) | 1,950,846 | 1,914,326 | 0.98 | 273k / 235k | 19.8 / 20.0 |
| Andrei 20% (8) | 1,797,938 | 1,217,996 | 0.68 | 211k / 100k | 19.1 / 20.9 |
| Octabot 4 (9) | 1,683,295 | 1,458,945 | 0.87 | 360k / 306k | 21.7 / 23.1 |
| Octabot 3 (10) | 1,644,139 | 1,432,221 | 0.87 | 355k / 263k | 21.7 / 23.4 |
| Stefan 2 (11) | 1,429,089 | 1,476,096 | 1.03 | 234k / 212k | 19.6 / 20.0 |
| Diana 3 (12) | 1,270,715 | 1,196,793 | 0.94 | 151k / 145k | 19.4 / 19.8 |
| Diana 1 (13) | 1,202,082 | 1,256,097 | 1.04 | 148k / 154k | 19.3 / 19.7 |
| Ioan 2 (14) | 1,119,853 | 1,431,041 | 1.28 | 225k / 219k | 20.4 / 20.5 |
| Q Jumper (16) | 592,383 | 583,657 | 0.99 | 253k / 286k | 21.8 / 21.8 |
| Echipa 13 (17) | 575,227 | 380,094 | 0.66 | 225k / 158k | 21.9 / 27.5 |
| Rival Leader (18) | 279,064 | 318,603 | 1.14 | 80k / 148k | 25.9 / 25.7 |
| Sniper (19) | 115,111 | 279,820 | 2.43 | 78k / 126k | 29.5 / 28.7 |
| Echipa 14 (20) | 24,280 | 152,540 | 6.28 | 29k / 111k | 33.4 / 30.3 |

Top-four residuals: 0.92, 0.77, 1.22, 0.77 (**not good enough**); median of all clones 0.96, mean absolute
log-residual 0.304. The two seats of our own bots are played by SpiceBot `adaptive` (1.10 and 1.10 of the real
scores of Byte M3 Pro and Byte M3 Pro 2). One 60-tick smoke duel of `--field real20 --map sunday40` ran with
no error and no rejected action (earlier session, numbers not kept).

Cause of the Andrei residual, found by tracing the first 26 ticks (`--trace "Andrei 30%" --until 26`) against
`probe_early.py` on the export: the clone is far slower in the start-up (real cash at tick 14: 33,384; clone:
6,181). Three defects of the shared shop code (`_RealTeam.playing_actions` / `_supply`):
1. the first store takes the whole budget (the real bot splits its cash between its stores in proportion to
   what each lacks: both stores sell from tick 2);
2. the clones pile orders on the cheapest supplier every tick: every clone sees the same free room (the
   simulator hands all teams one snapshot per tick) and claims it, the losers' contracts stay queued, cash is
   locked, and the cancel after `patience` ticks costs 20% of the prepayment (the clone had 196-246 units per
   tick queued against 40-120 active in ticks 7-10; the real team had 6 never-activated contracts in the whole
   game);
3. rolling a 5-tick contract while cash is short shrinks it (122 units renewed as 68).

### Implemented but not measured

- The auction behaviour of the 18 game-12 clones (ladder, sealed late bids, reactors): no distribution run
  against the real auction yet (closing prices by round, spend and customers per kind, stores left unbid).
- The mapping of real time to slices (last three slices = last 750/500/250 ms of a 10 s round).
- `arena.apex_bench --cells real` and `arena.duel --field real20` beyond the smoke run.
- **Not run since the last changes and the merge: the unit suite. No test file
  `tests/unit/test_opponents_realfield.py` exists yet.** `ruff check src arena` was run at the pause: my files
  are clean; 6 findings remain in files I did not change (they came with the merge of `apex-predator`:
  `arena/campaign.py:96`, `arena/live.py:17` and `:409`, `arena/server.py:9` and `:21`,
  `src/spicebot/sim/opponents/challengers.py:621`).

### In progress at the moment of the pause

Reading the full exports of games 7, 13 and 17 to (a) redesign the shared shop of the clones (points 1-3 above
and the per-kind tables below) and (b) write the clones of the kinds that appear in games 7, 13 and 17. No code
of that redesign is written yet: `realfield.py` is as committed in `3fa1d8c` plus the `REAL_TEAMS` table.
The line-ups `real20b`, `real13`, `real17` and their cells **do not exist yet**.

### Next steps, in order

`W=/home/razvan/SpiceRush-wt/apex-realfield/spicebot; PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python; cd $W`

1. Rewrite the shop of `_RealTeam` (see "Design of the shop redesign" below): budget split between the stores,
   own queued units counted against a supplier's free room and a supplier skipped while an order of an earlier
   tick is still queued there, `patience` per kind, renewal that never shrinks below what cash allows by
   choosing a shorter length, per-kind contract-length stages, supplier choice, offer rule, price path.
   Check after each change: `PYTHONPATH=src $PY experiments/realfield/replay.py game12 --seeds 1` and
   `... --only "Andrei 30" --trace "Andrei 30%" --until 30` against
   `python3 -I experiments/realfield/probe_early.py battles/exports/20261206-010602-game12-practice-fixed "Andrei 30%" 30`.
2. Add the kinds of games 7, 13, 17 (table "Who is who" below), extend `REAL_TEAMS` with `game7`, `game13`,
   `game17`, then replay each: `PYTHONPATH=src $PY experiments/realfield/replay.py game13 --seeds 3` (also
   `game7`, `game17`). Target: top-four clones within about 10% of the real score; report all residuals.
3. Line-ups in `arena/duel.py` built from `REAL_TEAMS`: `real20b` (game 7), `real13`, `real17` (15 active
   clones + 3 idle Stefan seats + the focus seat = 19 teams), all in `FIELD_PARAMS` with 10 s rounds; cells
   `real13:practice13:seq`, `real17:practice17:seq`, `real20b:sunday40:seq` added to `REAL` in
   `arena/apex_bench.py`.
4. Auction check (script still to write, `experiments/realfield/auction_check.py`): N games per line-up, per
   kind the spend, the customers at equal ratings and the round of purchase, the closing price by round
   position and store quality, the number of stores without a bid, against `bids.py` / `probe_dense.py` of the
   export. Tune to the data only.
5. Tests `tests/unit/test_opponents_realfield.py` after the pattern of `tests/unit/test_opponents_openai.py`
   (group registered, unique names, one-line descriptions, legal whole games in both auction modes, same seed
   same game), then
   `PYTHONPATH=src $PY -m pytest tests/unit -q -x -p no:cacheprovider` and
   `PYTHONPATH=src /home/razvan/SpiceRush/spicebot/.venv/bin/ruff check src arena`.
6. Confirmation on `realfield-confirm*` seeds (at most 2 workers):
   `PYTHONPATH=src $PY experiments/realfield/replay.py game13 --seeds 5 --seed realfield-confirm` (all four
   games) and
   `PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells real --games 20 --workers 2 --seed realfield-confirm`.
7. Finish this report (validation tables, where a `realfield` clone replaces one of the group `observed`,
   assumptions, mismatches) and commit.

## Commands

```bash
cd /home/razvan/SpiceRush-wt/apex-realfield/spicebot; PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
# our candidate against the real-field cells (today only real20:sunday40:seq exists)
PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells real --games 20 --workers 2 --seed <yours>
# paired duel in a real-field line-up
PYTHONPATH=src $PY -m arena.duel --a '{"kind":"spicebot","strategy":"enhanced_v2"}' --b '{"kind":"spicebot","strategy":"apex_predator"}' --field real20 --map sunday40 --ticks 500 --games 40 --workers 2 --seed <yours>
# shop replay of a real match with the real auction outcome (clone against real team, per seat)
PYTHONPATH=src $PY experiments/realfield/replay.py game12 --seeds 3 [--only "Diana"] [--trace "Andrei 30%" --until 30]
# what the real teams did (M = battles/exports/<match>)
python3 -I experiments/realfield/extract.py $M shop      # stores, cash, score at 100/200/300, price and rating path
python3 -I experiments/realfield/extract.py $M supply    # contracts, cancelled, offer over list, lengths by period, cost
python3 -I experiments/realfield/bids.py $M ["team"]     # per team: quality of the store, bid as % of cash, second, won
python3 -I experiments/realfield/probe_dense.py $M       # one line per round with every accepted bid
python3 -I experiments/realfield/probe_early.py $M "Diana 1" 40   # first 40 ticks of one team
```

Matches: `20261205-234255-game7-practice-fixed` and `20261206-010602-game12-practice-fixed` (map Sunday40),
`20261206-015024-game13-practice-base` (map `practice13`), `20261206-023059-game17-practice-base` (map
`practice17`, 19 teams). All four have 500 ticks, 40 stores, 100,000 starting cash, 10 s sequential rounds.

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

### Who is who across the four games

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
  never bid: treated as breakdowns, not as behaviour to clone (line-up `real17` will carry three idle seats).
- The five of one author stop at ticks 222-231 in game 12 only (crash or kill): cloned for `real20` as it
  happened; in the other games they play to the end.
- Where a `realfield` clone will replace one of the group `observed` (to be confirmed by the replay):
  `house_leader` -> the Andrei ladder clones (the "House" bots at the top of game 7 are Andrei's ladder bots,
  and they sell at 31-35 by time, not at 0.8 of the profit price); `human_leader` -> the Diana and Stefan
  clones; `high_pricer` -> the five as they played in game 7. The group `observed` is left as it is.
