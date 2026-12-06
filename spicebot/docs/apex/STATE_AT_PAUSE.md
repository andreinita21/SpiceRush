# apex_predator: state at the pause of 6 December 2026, 04:10

Work on `apex_predator` was paused at the user's request. Everything is committed locally;
nothing of this work has been pushed (only the merge of the OpenAI bots into `arena`, d8d34a6,
was pushed earlier, as asked). This file says where everything is and how to continue.
The common brief for the agents is `/home/razvan/SpiceRush-wt/APEX_BRIEF.md`.

## 1. What the user asked for

- Build `apex_predator`: a new SpiceBot strategy, "cutting edge", competition-ready and meant to be
  unbeatable in any circumstances; it will be used to judge the research. Base and main arm to beat:
  `enhanced_v3` (`enhanced_v2` is the second reference). Research the mathematics and pure algorithms
  first, tune afterwards. Simulations must include the arena's new models (Opus and OpenAI bots).
  Use as many subagents as needed; take any decision and as much time as needed.
- "There is a battles md with live matches data: interpret and use that as well"
  (`spicebot/battles/README.md`, full exports in `spicebot/battles/exports/`).
- Standing constraints: leave `opus-alpha` alone; do not run tests on the Mac mini while the user's
  own runs are going (they were, with 8 workers); the user's name, e-mail and project details are
  private in requests to outside services; commit and push only what was asked.

## 2. Branches and worktrees (all local)

| Branch | Worktree | What it holds |
|---|---|---|
| `apex-predator` | `/home/razvan/SpiceRush` | The integration branch: skeleton, tools, fixes, the merge of `origin/openai-arena` (d8a2759) with the live-match exports. Head at the pause: the commit that adds this file. |
| `apex-auction` | `/home/razvan/SpiceRush-wt/apex-auction` | Sequential auction module (`strategy/apex/auction.py`). |
| `apex-parallel` | `/home/razvan/SpiceRush-wt/apex-parallel` | ZONE_PARALLEL auction module (`strategy/apex/parallel.py`). |
| `apex-supply` | `/home/razvan/SpiceRush-wt/apex-supply` | Supply module (`strategy/apex/supply.py`). |
| `apex-pricing` | `/home/razvan/SpiceRush-wt/apex-pricing` | Pricing module (`strategy/apex/pricing.py`). |
| `apex-realfield` | `/home/razvan/SpiceRush-wt/apex-realfield` | Clones of the real practice-server teams (group `realfield`), maps of games 13 and 17, forensics. |
| `apex-postmortem` | `/home/razvan/SpiceRush-wt/apex-postmortem` | Why `gpt62_apex_v2` fell behind in its real match; live validation script. |
| `apex-redteam` | `/home/razvan/SpiceRush-wt/apex-redteam` | Opponents written to beat or hurt our bot (group `hostile`). |
| (detached) | `/home/razvan/SpiceRush-wt/apex-eval` | For evaluation runs at a fixed commit, so that edits in the main checkout cannot break a run in progress (that happened once: a merge changed `config/defaults.toml` under a running benchmark). |

Run anything in a worktree with
`cd <worktree>/spicebot && PYTHONPATH=src /home/razvan/SpiceRush/spicebot/.venv/bin/python -m ...`
(the main checkout uses `.venv/bin/python` directly).

Each agent's report starts with a section **STATUS AT PAUSE**: `spicebot/docs/apex/<module>.md` in its
worktree. Read that first; it has the numbers, the commands and the next steps.

## 3. What exists on `apex-predator`

- `src/spicebot/strategy/apex_predator.py`, `strategy/apex/{auction,parallel,pricing,supply}.py`:
  the skeleton. `ApexPredatorAgent(AuctionMixin, ParallelMixin, PricingMixin, SupplyMixin, EnhancedV3Agent)`;
  keys in `[strategy.apex_predator]` with the prefixes `auction_`, `parallel_`, `pricing_`, `supply_`;
  with every switch off it plays exactly like `enhanced_v3` (tested in `tests/unit/test_apex_predator.py`).
- Measurement tools in `spicebot/arena/`:
  - `apex_bench.py`: paired duels of two arms on the same games over cells `field:map:auction[@scenario]`;
    sets `quick`, `full`, `robust` (hidden settings), `sizes` (8, 12, 30 teams), `copies` (several of us).
  - `apex_league.py`: the whole standings of a field (`arena`, `openai`, `strong`, `real`).
  - `apex_series.py`: three rounds with the same agent object, as in the competition.
  - `apex_timing.py`: the time of every decision of one seat (`enhanced_v3`: 6 to 9 ms a tick).
- Wiring: registry, arena catalog, button and preset in the arena page, `arena/remote.py` strategy list,
  `arena/README.md`.
- Two fixes found on the way:
  - `6d0da73` (`strategy/baseline.py`): the evidence of a lost supplier queue was carried from one round
    into the next when the same bot process plays several rounds; `enhanced_v3` then paid list + 5 from
    tick 0. Measured: about -3% of score in rounds 2 and 3 on Sunday40 with the arena field, nothing
    measurable on generated maps (`experiments/results/apex/stale_evidence_series.txt`).
    The user was told; whether to bring it to `arena` is their decision.
  - `474dcb3` (`sim/auction.py`): in games with hidden settings the simulated auction showed bots the true
    settings; now it shows their beliefs, as a real server does.
- Reference measurements: `spicebot/experiments/results/apex/` (baseline league, the series above, the
  first cells of the robustness baseline).

## 4. What the measurements and the live matches say so far

- Baseline to beat (arena field, 30 games a cell, `enhanced_v3` place and wins): Sunday40 sequential
  3.80 and 20%; generated map with ZONE_PARALLEL 8.67 and 10% (the weakest format: opus-gamma,
  opus-panther, opus-geno and kelly_bidder are ahead); Default sequential 2.90 and 43%.
  Full tables: `experiments/results/apex/baseline_league.md`.
- Four live practice matches with complete exports (games 7 and 12 on Sunday40, 13 and 17 on two new maps):
  - Final score is close to (customers bought at the auction) x (profit per customer). Winners:
    474 x 5,284 (game 7), 432 x 6,388 (12), 520 x 4,852 (13), 681 x 4,633 (17). `enhanced_v2`:
    390 x 4,436 (5th) and 371 x 4,845 (7th).
  - The leaders spend 75 to 92% of the budget. In game 13 the top four paid 88 to 91 thousand for one top
    store and took a second for 500 to 3,800 in a quiet round; they began with about 8,000 in cash and were
    making 3,000 a tick within 60 ticks. Cash kept is worth its face value only.
  - Bargains in every match (333 customers for 21,542 in the last round of game 13; 238 customers for 147 in
    round 1 of game 17; ten stores unsold there). A store whose zone neighbours stay unsold counts far
    more customers (515 instead of 300 for the winner's store in game 17).
  - Shop: the leaders average a price of 32 to 33, pay 19 to 20 a unit (often list price, 50-tick contracts
    rolled from about tick 60), mostly end at rating 5. We paid 20.9 to 21.6 and ended at 4.0 to 4.2.
    Diana 2 in game 12 sold 453 units per customer against our 338: customers gained through rating.
  - `gpt62_apex_v2` in game 13 did not crash: it bought 254 customers for 21,136, kept 78,864, was first
    at tick 60 on that cash and 11th at the end; its profit per tick halved between ticks 60 and 120 when it
    followed its zones down to a price of about 28 with a unit cost of 21.7.
- Priorities that follow: the auction portfolio first, then rating share and supply cost.

## 5. How to continue

1. Read each agent's STATUS AT PAUSE (section 2) and section 6 below.
2. Resume the agents. In the same Claude Code session they can be continued with their context intact
   (SendMessage to the agent, "resume"); in a new session start a fresh agent per worktree with the brief,
   the original task (the prompts are in the transcript
   `/home/razvan/.claude/projects/-home-razvan/bd841f8d-a44e-4ca6-896d-329f21189710.jsonl`) and
   "continue from STATUS AT PAUSE in your report". CPU: the laptop has 16 cores; seven agents at up to
   4 workers each oversubscribed it (load 21). Give each at most 2 workers, or run them in two waves.
3. Integrate: merge `apex-realfield` first (maps, clones, the `real` cells), then the four modules into
   `apex-predator`; put each module's overrides into `MEANT` in `tests/unit/test_apex_predator.py`;
   resolve interactions; choose defaults. Then turn the red team's attackers on the integrated bot.
4. Evaluate in `/home/razvan/SpiceRush-wt/apex-eval` at the commit under test, on seeds starting with
   `final` (never used so far): `apex_bench --cells full,robust,sizes,copies` and the `real` cells against
   `enhanced_v3` and `enhanced_v2`; `apex_league` on `arena`, `openai`, `strong`, `real`;
   `apex_series` (kept object against fresh ones must be identical; then against `enhanced_v3`);
   `apex_timing --budget-ms 150`; the live validation on the local Java server (post-mortem agent's script).
5. Deliver: `spicebot/docs/APEX_PREDATOR.md`, the arena README line (already there), the report to the user,
   and their decision on pushing `apex-predator` and on bringing the fixes to `arena`.

Ideas not started yet: carrying knowledge from one competition round to the next (the agents were asked
to list what is worth carrying and to keep it in separate attributes); a file in `var/` so that it survives a
restart of the bot.

## 6. State of each branch at the pause

Each entry: the commit, what is done, what is not. The full account, with seeds and commands, is the
STATUS AT PAUSE section of the report named.

### `apex-parallel` at 06ba7b6 (`spicebot/docs/apex/parallel.md`)
- Written: a planner for ZONE_PARALLEL (lot schedule from the map, rival prices learned from closed rounds,
  one sealed bid per lot weighed against later lots). No whole game played with it yet: no score or rank.
- Auction only, 60 auctions a field, seed `parallel-dev`, customers planner against `enhanced_v3`:
  strong19 545 / 570, pricewar19 626 / 637, openai2 467 / 433 (all inside the 95% interval),
  v3copies5 527 / 375 (planner better in 47 of 60). No auction without a store, no error.
  Judging every lot as if it were the last gives 289 to 466 customers against 467 to 626 with the plan.
- From the live exports: a customer was worth 4,400 to 5,100 credits over 500 ticks, starting cash no more
  than face value; the spend rule uses those values. `kelly_bidder` wins on generated maps because late
  lots are cheap for everyone (65 to 121 credits a customer against 127 to 211). The FALLBACK rule decided
  0 to 0.5% of sold rounds, so gemini-carbon's seed bids cannot be worth much through it.
- Not done: its 16 unit tests have never been run; arena20 cells, 2-stores-per-team and Default maps,
  decision time, scenarios, confirm seeds; `cash0.py` (do simulated shops grow too slowly from little
  cash?) written, never run. All `parallel_` defaults are provisional.
- Note: `arena/maps/practice13.json` and `practice17.json` there are untracked copies from the real-field
  worktree, left uncommitted on purpose (they come with `apex-realfield`).

### `apex-supply` at 1d2d274 (`spicebot/docs/apex/supply.md`)
- Works: five switchable behaviours, 19 unit tests pass. Exploration seeds only: all on against
  `enhanced_v3` +6.0% +/- 1.6% of score over 24 paired games (seed `supply-dev1`, four Sunday40 cells,
  +5.1% to +6.5% each); the generated and Default cells of that run failed for a harness reason.
- The premium depends on the field (seed `supply-dev2`, 4 games a cell): removing it costs 13.2% on
  pricewar19:sunday40 and gains 3.4% on strong19:sunday40; the rule that lowers it is too weak.
- Real matches: suppliers that never filled served every list-price request at once. At the full ones the
  share served at the first queue step was 24-77% at +0, 76-98% at +1, 90-97% at +2, about 100% at +3
  (`enhanced_v3` pays +3 on half its units). A request that misses its first step is served at the next
  one 25-60% of the time at +0 and 61-84% at +1. Pieces of 1-5 units get in 87-97% of the time at list
  price, against 50-66% for 13-20 units. Leaders cancel 81-95% of contracts a tick before the end and
  re-sign about a third at the same supplier in the same decision; overhead 1.6-3.0% (2.6-6.3% in game 13).
- Start-up replay in the leaders' seats: its length rule is 2-21% ahead of the leaders' 5/10/25/50
  schedule at tick 30 and 15-105% ahead of `enhanced_v3`'s rule.
- In progress: a redesign from the real queues (offer by expected saving, orders split into pieces,
  waiting by learned queue hazard, contested prior by price tier, own share cap): designed, not started.
- Not done: confirm seeds, scenarios, copies, timing, the two new maps; unit suite and ruff not re-run
  after the merge.

### `apex-pricing` at 2d44ec0 (`spicebot/docs/apex/pricing.md`)
- Three behaviours, all OFF by default (so the branch still plays like `enhanced_v3`). Nothing confirmed.
- A solver bug was fixed late (the plan's sweep alternated between two paths, 7% under its own optimum);
  every earlier plan number came from the broken solver.
- Laboratory (scripted zones, fixed solver): the plan gains +1.1% to +8.0% of store profit against
  `enhanced_v3` in every field; with the exact reading added it loses 4.8% in one field (the 20%
  discount guard is too loose under a true reading; not fixed).
- Full simulator, seed `pricing-dev`, 6 paired games: pricewar19:sunday40:seq -0.2% +/- 2.9%: no effect
  measured; arena20 and openai2 did not finish.
- Real matches (`arena/apex_pricing_real.py`): our rules engine reproduces every sale and rating of all four
  exports (71,500 store-ticks, three maps). The zone average read from our own rating change is exact on
  29,012 readings; a fully served one-zone rival's price is exact on 33,116. The `price` column of
  `stores_by_tick.csv` is wrong on up to 5% of rows: use `db/price_changes.csv`.
- Replay of our two game-13 seats with rivals frozen: `enhanced_v3` +2.8% / +1.9% over as played, the plan
  with exact reading +14.9% / +7.4%. Next to "Bot 6" `enhanced_v3` ends at rating 1.80.
- Where the gap to the winners is: mostly store size and unit cost; at equal cost our pricing is within
  +2% to -8% of most top teams.
- Not done: `pricing_top_reading` never executed with the switch on; scenarios, copies, 150/800 ticks,
  timing, series; the best-path search in real seats was stopped before output.

### `apex-postmortem` at e24de03 (`spicebot/docs/apex/postmortem.md`)
- Game 13 confirmed: `gpt62_apex_v2` did not crash. Its first-store cap of 72% was below what two-zone
  stores cost there (76,000 to 91,358); it filled the second slot in round 13 with an 87-customer store and
  could not use the remaining 78,864. Both of our bots missed rounds 1 to 6 (connection down for 73 s); a
  replay with full sight says that did not cause the result.
- The fall in profit (2,138 to 1,262 a tick, ticks 31-40 to 91-120): price 104% of it, unit cost -5%, lost
  share 1%. The plan caps its price at the zone average and the leaders drove that average to about 28;
  the fall was gradual from tick 20. Unit cost 21.64 against 19.88 (about 183,000 credits) from a +1.9
  premium and 24-tick contracts that are not rolled.
- `gpt62_blackout_v2`: cap 60%, never near a two-zone store, then 69,737 for a 170-customer store.
- `enhanced_v3` replayed in that auction: 342 to 426 customers for 80,753; it wins no two-zone store in
  rounds 2 to 28 (ceiling 70% with two slots free) and overpays single-zone stores 2 to 3.7 times.
- Runtime: nothing wrong in the apex journal. In blackout's journal 52 bids got HTTP 429 because early bids
  waiting on the cooldown are sent together (`runtime/bot.py` `_bid`): reported, not fixed.
- `gpt62_apex_v2` beats v3 on no headline; it buys 93-97% at the cheapest supplier (v3 66-67%) and gains
  more rating from price in mid-game.
- Not done: the live baseline is 3 of 4 short matches and none at 2,000 ms; series of consecutive games
  with one bot process not run; the report proper is not written.

### `apex-redteam` at f82e0d8 (`spicebot/docs/apex/redteam.md`)
- Eight attackers built (plain control, sniper, raider, shill, denier coalition of 2/3/4, dumper, predator,
  blinker); a ZONE_PARALLEL flooder and a mirror control are planned only. Nothing confirmed: every number
  is from `redteam-dev*` seeds with 4 to 8 games an arm.
- The only thing that hurts `enhanced_v3` so far is the zone attack: on Sunday40 sequential at 300 ticks two
  dumpers cost -8.3% +/- 6.4%, the predator -10.1% +/- 4.7% (rank +2.8); one dumper -31% +/- 23% with two of
  six games where we ended with one store (unexplained).
- No damage found from the sniper, the coalition of four or the supply trap; no path to DNQ found yet
  (the Default map and ZONE_PARALLEL cells were cut off by the pause); no exploiter outranks us yet.
- Real matches: "Bot 6" is a real dumper but cost its neighbours only 2-7% of profit per customer-tick; the
  whole real field sells at 27-30 in mid-game against 38-41 in our arena; Diana 1-3 are three independent
  copies, not a cartel; top stores sell at 78-93% of budget, above our 67.9k first-store ceiling.

### `apex-auction` at 4127ff1 (`spicebot/docs/apex/auction.md`)
- The module exists and runs without errors, but no configuration of it is validated: the committed default
  is `auction_lookahead = false` (it bids exactly like `enhanced_v3`); only `auction_playing_teams` is on.
- In the code: a `RivalModel` kept apart from the agent (comparable sales, what each rival paid, late bids),
  a price distribution per store, the chance of winning per bid, a forecast of rivals' spending, and a
  Bellman recursion over (free slots, cash) along sampled orders of the stores to come, with first-store
  protection as a forced purchase. Fail-safe to `enhanced_v3`'s bid on any error or thin evidence.
- Best candidate so far, "shading only" (`auction_lookahead = true`, `auction_selection = false`): the stores
  and ceilings of `enhanced_v3` with the bid lowered by a model of late rival bids. On the four real
  auctions: the same customers for about 11,000 credits less; on the first simulator cell it loses stores
  (1.85 against 1.95): not acceptable yet. The full plan (`auction_selection = true`) is WORSE than
  `enhanced_v3` on three of the four real auctions and on generated maps: do not switch it on as it is.
- What cash is worth to OUR shop in the simulator (cash changed after the auction, same stores):
  +10,000 gives +1.5%, +20,000 gives +2.75%, but -10,000 gives -24% +/- 16% and -20,000 gives -57%:
  games die when cash reaches 0. A credit is worth 7 to 11 with 6-10 thousand left, about 1 from 30-35
  thousand up. The real leaders start with 8,000 and thrive: the difference is the start-up of the shop
  (supply), not the auction. THIS IS THE KEY INTERACTION FOR THE INTEGRATION: the auction can only go to
  about 90% of the budget, as the real leaders do, once the supply module's start-up works from 8,000.
- Regression in the simulator: a customer is worth 3,400 to 5,100 credits of score over 500 ticks.
- From the four real matches (a sub-analysis, spot-checked on game 13 only): a customer is worth 4,400 to
  5,000 credits of score (pooled regression 4,669 +/- 437, 71 team results). Teams that start under 12,000
  sell about half the others' volume for ten ticks and catch up by tick 60; the loss due to cash is about
  5,000 by tick 60 and 40,000 by tick 100. A credit of starting cash is worth about 1.2 to 1.4 overall, more
  for the first credits under about 18,000, close to 1 beyond. Lowest starts that still made the top four:
  5,116, 9,839, 8,108 and 15,695; Octabot at 7,000 was cash-starved and Stefan 2 at 533 placed no order
  until tick 222. Values to try on resume: `auction_capital_ticks` about 1.3, `auction_capital_worth` about 6.
- Tests pass with four marked xfail (written for an earlier shape of the module); probes in
  `experiments/apex_auction/` (`bench.py`, `alab.py` auction-only lab, `rreplay.py` on the four real
  auctions through the team's `experiments/auction_replay.py`, `portfolio.py` = the leaders' rule).
  `old_server_export_replay.py` is superseded and must be deleted before hand-back.
- Not done: confirm seeds, scenarios, sizes, copies, timing; the measurement of cash against score from
  `teams_by_tick.csv` of the four matches was running at the pause.

### `apex-realfield` at 4ec0762 (`spicebot/docs/apex/realfield.md`)
- Unfinished. Exist: 18 clones of the game-12 teams, the line-up `real20`, the cell `real20:sunday40:seq`,
  the maps `practice13` and `practice17` (registered for `--map` and the cell check), a shop-replay harness
  with the real auction outcome (`experiments/realfield/replay.py`, game 12 only).
- Only measurement (one dev seed): clone / real final score for the top four of game 12 is 0.92 (Diana 2),
  0.77 (Andrei 70%), 1.22 (Ioan 1), 0.77 (Andrei 30%); median of all clones 0.96. Not good enough. Cause
  found for the Andrei gap: the clones' shared shop gives the first store the whole budget, piles orders on
  the cheapest supplier (queued, then cancelled at a 20% loss) and shrinks short contracts on renewal.
  The redesign is described in the report, not written.
- Forensics written for all four games: who is who (the "House", "Bot N" and Greek-letter teams are the
  same bots renamed: Nutmeg/Clove/Anise House are Andrei's bots; Erikobot bids like Octabot), auction and
  shop rules per kind, start-up, end of game, places 1-4 against 5-10.
- Preliminary answer: the top four hold one top store plus a near-free second, buy only from the cheapest
  suppliers on rolled contracts (18.7 to 20.4 a unit) and sell low early (27 to 31), rising toward the end:
  4,770 to 8,320 profit a tick in ticks 300-500 against 2,960 to 5,690 for places 5-10.
- Not done: clones of games 7, 13 and 17, line-ups `real20b` / `real13` / `real17`, tests, confirm seeds.

### Across the branches
- `tests/unit/test_apex_predator.py` (`MEANT`) was edited on `apex-auction`, `apex-parallel` and
  `apex-pricing`, one line each for its own module: keep all of them when merging.
- No unit suite was re-run on any agent branch after the merge of `apex-predator` 949e05c; six `ruff`
  findings in `arena/campaign.py`, `arena/live.py`, `arena/server.py` and `sim/opponents/challengers.py`
  came with the team's merge and are not ours.
- No agent has used a confirm seed yet: every number above is exploratory.
