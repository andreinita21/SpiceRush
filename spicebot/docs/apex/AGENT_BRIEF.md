# apex_predator: common brief for every agent

You are one of several agents working in parallel, each in its own git worktree, on one goal:
**`apex_predator`, a new SpiceBot strategy that must win SpiceRush matches against any field,
on any map, in either auction type.** It will be played in real competition matches and is being
used to judge the quality of our research, so correctness and honest measurement matter more than
speed. Read this whole file before you start; your own task comes in the message that sent you here.

## 1. The game in one page

Full rules with sources: `spicebot/docs/GAME_RULES.md` (Romanian; formulas are language-free).
Read it. The essentials:

- ~20 teams, each starts with 100,000. **Auction** first (each store sold once, first price,
  at most 2 stores per team, either one round at a time `SEQUENTIAL` or zone lots `ZONE_PARALLEL`),
  then **~500 playing ticks**. Score = cash + stock x cheapest list price + refund value of live
  contracts. A team with no store is DNQ and ranks below every team with a store.
- Demand per store per tick: `customers = round(pop x rating / sum of ratings of owned stores in the zone)`,
  `pool = round(1.5 x customers)`, `willing = round(pool x max(0, 1 - price / R))` with
  `R = 3 x mean supplier list price` (about 62 on the practice map), `sold = min(willing, stock)`.
- Rating per store per tick (starts 3.0, range 0.5 to 5.0):
  `+0.02 x (sold/willing - 0.8)` if that gap is >= 0 (max +0.004), `0.05 x gap` if negative (min -0.04),
  plus `0.05 x (zoneAvg - price) / zoneAvg` where `zoneAvg` is the sales-weighted mean price of the
  stores that sold in the zone this tick (needs at least two sellers).
- Contracts: pay `offer x qty x duration` up front; `offer >= list price`; duration at most 10% of
  the game (50 ticks); a contract signed at tick T delivers at T+2..T+D (**D-1 deliveries for D paid**)
  if it activates at once. Suppliers have a capacity per tick; a contract activates only if all of it
  fits; queued contracts are served **highest offer first, then oldest first**; an ACTIVE contract is
  never displaced. Cancelling refunds 80% of the unused ticks, counted from *activation*
  (a QUEUED contract counts all its ticks; one that reaches its end tick while queued is lost whole).
- Rivals' prices, stocks and contracts are hidden. Public every tick: every team's score, cash and
  revenue; every store's rating and owner; every supplier's list price, capacity and used capacity.

## 2. What we already know (facts, with where they come from)

Real matches (the teams' unofficial practice server, map "Sunday40": 40 stores, 14 zones, 7 suppliers
at 18, 18, 21, 21, 21, 21, 24; 20 teams, SEQUENTIAL, 10 s rounds, 500 ticks of 2 s). Exports and
analyses are in `spicebot/battles/` (`*/server_export/*.csv`, `analysis_E42.md`, `analysis_E43.md`,
`report.md`) and in `spicebot/docs/EXPERIMENTS.md`, sections E40 to E43. Read E41 to E43.

- `enhanced_v2` finished 5th of 20 (1.74M; winner 2.53M) and 7th (1.84M; winner 2.77M).
  `adaptive` 14th and 15th. No real match of `enhanced_v3` is on file yet; the team reports it is
  better than v2 in their own runs.
- The leaders' profit *rate* keeps rising and ours does not. Game 12, credits per tick in ticks
  100-200 / 200-300 / 300-400 / 400-500: winner 3,234 / 5,069 / 7,832 / 8,808; places 2-4 about
  3,600 / 4,200 / 5,500 / 6,300; `enhanced_v2` 3,293 / 3,364 / 4,366 / 4,590.
- Where the gap to the leaders comes from, largest first:
  1. **Portfolio (auction).** Customers at equal ratings: us 371 and 390; leaders 430 to 500.
     Prices in the real auctions vary a hundredfold per customer: the first rounds close at
     750 to 1,500, the middle at 45,000 to 85,000, and late rounds give away stores as good as any
     (283 customers for 15,515 in round 37; 258 for 20,106 in round 26). We spent a slot on a
     127-customer store in round 4 (1,516) and paid 55,490 for a 244-customer store in round 19
     when 38,596 would have won it. Slots are worth far more than cash: a customer earns about
     5,000 credits over a game, the whole budget is 100,000.
  2. **Supply cost.** Us 20.7 to 21.4 per delivered unit, leaders 18.9 to 19.8. They take 80 to 100%
     of their goods from the two 18-credit suppliers at an offer of 19 on 50-tick contracts; those
     suppliers are 90%+ full from tick 3 for the whole game. We get 62 to 66% there and pay 22 at
     21-credit suppliers that are never full (a premium that buys nothing).
  3. **Rating.** Leaders sell at 27 to 34 until their rating reaches 5.0 (ticks 300 to 400), then
     move to 39 to 40. We raise the price from tick 150 (34, 37, 40 to 42) and stop at rating 3.7 to 4.3,
     so in the last 200 ticks we hold a smaller share of each zone. The team's simulator test of a
     larger `rating_weight` did not help (E43), so the fix is not "weigh rating more".
  4. **Start-up.** With 12,700 left after the auction we signed 3 to 4 tick contracts for 60 ticks
     (42 to 65% of paid ticks delivered) and had 159,000 at tick 100 against 268,000 to 386,000 for the
     leaders, one of whom started with 5,100.
  5. Teams that stop supplying fall to rating 0.5 and their customers go to their zone-mates in
     proportion to rating (five such teams in game 12).
- In the simulator, `enhanced_v3` (a supplier premium that rises after a lost queue) beats
  `enhanced_v2` by +13 to +27% score where cheap suppliers are contested and loses about 2% where
  they are not (E41, E42).
- `enhanced_v2` loses ZONE_PARALLEL auctions to a field in which everyone wants two stores and
  pays 75 to 90% of the budget (E40 round 2, E41).
- A game is 11 to 18 CPU-seconds in the simulator (500 ticks, 20 teams).

Treat the list above as measurements. Anything else you read in this brief or in your task that
sounds like a plan or an idea is a **hypothesis**: test it, try to break it, and report what the
measurement says even when it disagrees with the hypothesis.

## 2b. Since this brief was first written (6 December, 04:00)

The work was paused once and is now resumed by new agents. What the first round of agents found,
module by module, and what the four live practice matches with full exports say, is in
`spicebot/docs/apex/STATE_AT_PAUSE.md` (sections 4 and 6): read it. The integration branch
`apex-predator` now holds the paused work of all seven branches, merged (commit 8394d31 and later).

- **`"modules"` in a spec:** `{"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}`
  keeps only the listed modules (every on/off switch of the others is off); `"modules": []` is
  `enhanced_v3`. `"set"` is applied after it. Use it to measure one module alone (`"modules":[yours]`
  against `enhanced_v3`) and its marginal worth inside the whole bot (the defaults against
  `"modules"` = all but yours). Both numbers matter; the second decides the integration.
- **Two arms to beat:** `enhanced_v3` (the base) and, from the first integration on, the
  integrated `apex_predator` without your change.
- **Tests on the integrated branch:** a test of yours that compares against `enhanced_v3` must
  switch the other modules off (`"modules"`, or `switched_off()` in `tests/unit/test_apex_predator.py`),
  because their defaults may be on.

## 3. The code

Your worktree is a full checkout of the repo on its own branch. The Python project is `spicebot/`.

| Path (under `spicebot/`) | What |
|---|---|
| `src/spicebot/strategy/baseline.py`, `adaptive.py`, `enhanced_v2.py`, `enhanced_v3.py` | The strategy stack: shop (prices, contracts) in baseline + adaptive, auction in enhanced_v2, supplier premium in v3 |
| `src/spicebot/strategy/apex_predator.py`, `strategy/apex/{supply,pricing,auction,parallel}.py` | The new strategy: `ApexPredatorAgent(AuctionMixin, ParallelMixin, PricingMixin, SupplyMixin, EnhancedV3Agent)`; the four modules are empty mixins waiting for their owners |
| `config/defaults.toml` `[strategy.apex_predator]` | Its settings (it also inherits every key of baseline, adaptive, enhanced_v2, enhanced_v3) |
| `src/spicebot/core/model.py` | `Observation` and the actions: all a strategy may see and do |
| `src/spicebot/rules/engine.py`, `rules/formulas.py` | The exact port of the server's tick, verified against the Java server |
| `src/spicebot/strategy/forecast.py`, `estimator.py` | Demand helpers; the estimator of the hidden demand settings |
| `src/spicebot/sim/` | Simulator: `auction.py` (auction model, see `docs/SIMULATION.md`), `game.py`, `opponents/` |
| `arena/duel.py`, `arena/apex_bench.py`, `arena/fastsim.py`, `arena/core.py` | Paired duels, the benchmark matrix, one fast game, agent specs |
| `arena/live.py`, `arena/remote.py`, `arena/xray.py` | Matches through the real Java server (`game-server/`), locally or remote |
| `docs/` | `GAME_RULES.md`, `STRATEGY.md`, `BOT_MODELS.md`, `EXPERIMENTS.md`, `SIMULATION.md`, `FINANCIAL_STRATEGY.md`, `OPUS_BOTS.md` |
| `tests/unit/` | 1,200+ tests; `test_hardcoding_audit.py` rejects unexplained numbers in strategy code |

Running things from your worktree `W` (there is one shared virtualenv, in the main checkout):

```bash
cd W/spicebot
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
PYTHONPATH=src $PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells quick --games 20 --workers 4 --seed <yours>
PYTHONPATH=src $PY -m arena.duel --a '{"kind":"spicebot","strategy":"enhanced_v3"}' --b '{"kind":"spicebot","strategy":"apex_predator","set":{"supply_x":true}}' --field openai2 --map sunday40 --ticks 500 --games 40 --workers 4 --seed <yours>
PYTHONPATH=src $PY -m pytest tests/unit -q -x -p no:cacheprovider
PYTHONPATH=src /home/razvan/SpiceRush/spicebot/.venv/bin/ruff check src arena
```

`"set"` in a spec overrides keys of `[strategy.apex_predator]` for that arm, so a switch or a number
can be compared without editing files. `arena/apex_bench.py --help` lists the cells; its docstring
explains the fields. There is no numpy in the bot's environment and none may be added: strategy
code is pure Python (analysis scripts of yours may use anything the standard library has).

## 4. How the work is organised

- **You own one module file** (named in your task) plus your keys in `ApexPredatorConfig` and in
  `[strategy.apex_predator]`. Put your keys under your module's comment line in both places and
  prefix them with the module name (`supply_`, `pricing_`, `auction_`, `parallel_`). Do not edit
  another module's file, the other strategies (`baseline.py`, `adaptive.py`, `enhanced*.py`), the
  rules engine or existing opponents. If you need a hook in a file you do not own, add the smallest
  one possible and say so in your report. Never touch `sim/opponents/opus/alpha.py`.
- **A switch per behaviour.** Each distinct behaviour gets a boolean (or a number whose neutral value
  turns it off) in `[strategy.apex_predator]`. With all of your switches off, the bot must play
  exactly like `enhanced_v3` (check it: `apex_bench` must print +0.00 everywhere). Ship your best
  measured configuration as the default values.
- **No unexplained numbers** in strategy code: every tunable is a setting read from `self.cfg`;
  anything else is a named module constant with a `#:` comment saying why it is what it is. Run
  `tests/unit/test_hardcoding_audit.py`. Config dataclasses carry no defaults in code.
- **Fail safe.** The live bot wraps the strategy so that an exception falls back to the baseline for
  that decision, which is a disaster in slow motion. Guard every new path: on missing data, an
  unknown map, a hidden parameter that differs from the default, or anything unexpected, fall back to
  the `enhanced_v3` decision (`super()`), never to a guess. A decision must take well under 100 ms
  of pure Python on average and never more than about a second (ticks are 2 s on the real server).
- **Only what a team can see.** Use `Observation` only. No peeking at simulator internals.
- **Robust, not tuned to one field.** The real field is unknown. Prefer decisions derived from the
  rules (they hold everywhere) over numbers fitted to one line-up. A change must not lose on the
  cells where it has nothing to gain: check `strong19`, `default` and a `par` cell before you call
  something an improvement, and check short (150) and long (800+) games if your logic depends on
  the horizon. Hidden settings may differ from the defaults (`docs/ASSUMPTIONS.md`).
- **Commit to your own branch** (it is checked out in your worktree) in small commits with clear
  messages, ending the message with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  Do not push, do not switch branches, do not touch other worktrees. The only merge you make is
  `git merge apex-predator` into your own branch (at the start, and when the coordinator says the
  integration branch has something new for you).

## 5. Measuring

- The yardstick is the **paired duel**: arm B against arm A in the same seat of the same games.
  Report the paired rank difference and score ratio with their 95% intervals, and the count
  "B better / A better". A difference inside its interval is "no effect measured", not a win.
- **Explore on one seed, confirm on another.** Use seeds that start with your task name
  (`supply-dev`, `supply-confirm`, ...). The final evaluation uses seeds nobody has touched; do not
  use seeds starting with `final`.
- Report the losses too: every cell where your change makes things worse, and every idea you tried
  that did not work, with its numbers. A negative result that is well measured is a deliverable.
- **CPU budget: at most the number of worker processes your task gives you** (`--workers N`), in one
  run at a time. The machine has 16 cores and several agents share it. Do not use the Mac mini
  (`ssh macmini`): the team is running its own experiments there. Long runs: start them in the
  background with their output in a file and wait for the completion notice; do not poll in a loop.
- Do not kill processes you did not start. Never use `pkill -f` with a pattern that could match
  another agent's run (or your own shell): stop your own runs by PID.
- The simulator's tick is exact; its auction is a model, and its opponents are ours, not the real
  teams. Say which of your conclusions depend on that.

## 6. What you hand back

1. Code on your branch: your module, your settings with their measured defaults, unit tests for the
   new behaviour (`tests/unit/test_apex_<module>.py`), the whole unit suite and `ruff check` passing
   (one test is known to fail on this branch and is not yours:
   `test_opponents_opus.py::test_complete_games_without_a_rejected_action_or_an_exception[11-blind-parallel]`).
2. A report in `spicebot/docs/apex/<module>.md` (English): the model or mathematics you used and
   what it predicts; the algorithm as implemented; every measurement with its command, seed and
   numbers; what did not work; the risks and the circumstances in which the module should be
   switched off; open questions.
3. A final message to the coordinator: what you built, the headline numbers (confirm seeds only),
   what failed, what you are unsure about, and the commit hash. State plainly anything you did not
   finish or did not verify.
