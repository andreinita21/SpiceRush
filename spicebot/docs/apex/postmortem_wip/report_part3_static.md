## 3. Live validation: `arena/apex_live.py`

### 3.1 What it does

`python -m arena.apex_live` starts the organizers' server on port 8080 (it refuses to run if
something already answers there, writes the PID to `<out>/server/server.pid` and stops the server
it started, by PID), publishes games through the admin API as `arena/live.py` and `arena/lab.py`
do, and runs the focus bot against a field of `arena/duel.py` (`--field`, default `arena20`: 19
rivals) with one process per team and the real runtime (`arena/live_runner.py`). After every game
the server's log is rebuilt and replayed through our rules engine (`arena/xray.py`); a game whose
replay disagrees with the server, or in which more than 2% of the server's ticks were over 1.5
times the tick interval (an overloaded machine), is printed as a problem and should not be counted.

One line per game for the focus bot and for every rival named in `--watch`:

| column | meaning | source |
|---|---|---|
| `rank`, `score`, `st` | place, final score, stores | the server's results |
| `rej` | orders, cancels and prices the server refused or that failed in transport | journal `action` records with outcome `rejected` or `failed` |
| `dl` | actions not sent because the tick deadline had passed | outcome `deadline` |
| `bid` | decisive bids refused as late (`ROUND_EXPIRED`, `NO_OPEN_ROUND`, `ROUND_CLOSED`, `DEADLINE`) or of unknown outcome | journal `bid` records |
| `late` | answers that arrived more than one tick interval after their tick event | journal `tick` and `action` times |
| `unsn` | playing ticks 1..N-1 for which the bot wrote no `tick` record | journal |
| `fb`, `exc` | calls answered by the baseline fallback; exceptions in the strategy | log events `strategy_failed_using_fallback`; `agent_actions_failed`, `agent_bid_failed` |
| `unc` | writes of unknown outcome (the server may or may not have applied them) | outcome `uncertain` |
| `429` | HTTP 429 answers | journal `write` records |
| `signed`, `live` | contracts signed in the game, most queued-or-active at once (limits 5,000 and 256) | the server's log |
| `lag p99` | ms from the tick event to the server's answer, 99th percentile | journal |
| `dec ms` | longest decision of the process so far | counters |
| `recon` | stream connections opened during the game | journal |

`<- ...` after a line lists the findings of that game: any counter above that is not zero, more
than 80% of a contract limit, no store, a game first seen after its lobby, and after `--restart-at`
a supply more than 1.3 times what it was (ordered twice) or a profit per tick below 0.8 of what it
was. For a series a second kind of line follows, `series, <team>: game K: ...`, for every counter
that is higher in game K than in game 1, an answer time (p99) more than 1.5 times and 20 ms above
game 1's, no store, or a game the process never discovered. The last line, `TOTAL {...}`, sums the
focus bot's counters over all games; everything is also in `<out>/matches/<match>.json` and
`<out>/report.json` (default `<out>` = `var/arena/apex/live/<tag>`).

Options that matter:

* `--rounds N --keep`: a series. N consecutive games on the same server, every bot process left
  running (`ARENA_FOREVER=1`), every game with the same name and map as on the practice server, so
  a bot learns of the next game only from its lobby. `--lobby-s S` is the time between publishing
  game 2.. and starting its auction (default 6 s; 0 makes every bot miss the lobby).
* `--restart-at T [--down-s S]`: SIGKILL the focus process at tick T of game 1, start it again
  after S seconds (E10).
* `--stall-at T[,T..] --stall-s S`: SIGSTOP the server for S seconds at those ticks of game 1.
* `--stream-lifetime-s S`: the server closes every stream S seconds after it opened.
* `--watch NAME[,NAME]` and `--path 0,20,...`: the same line for rivals, and their path (score,
  cash, contracts live, units per tick contracted, orders and cancels since the previous row,
  stock, units sold, units wanted, price / rating per store) at those ticks.
* `--format sunday-seq | generated-par | default-seq`, `--ticks`, `--tick-ms`, `--round-s`
  (auction round; 10 on the practice server), `--matches`.

### 3.2 Commands for the finished bot

    cd /home/razvan/SpiceRush-wt/apex-postmortem/spicebot      # or the worktree that holds the final bot
    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java
    PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
    BOT='{"kind":"spicebot","strategy":"apex_predator"}'

    # A. the competition: three rounds, one process, practice map (about 20 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq \
        --rounds 3 --keep --ticks 500 --tick-ms 500 --tag final-check-A
    # B. real time: one game with 2 s ticks and 10 s auction rounds (about 25 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq \
        --ticks 500 --tick-ms 2000 --round-s 10 --tag final-check-B
    # C. parallel auction on a generated map, with the process killed at tick 120 (about 6 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format generated-par \
        --ticks 500 --tick-ms 500 --restart-at 120 --tag final-check-C
    # D. the organizers' Default map (about 5 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format default-seq \
        --ticks 500 --tick-ms 500 --tag final-check-D
    # E. faults: every stream closed after 60 s, the server frozen for 2.5 s at ticks 95 and 300
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq \
        --ticks 500 --tick-ms 500 --stream-lifetime-s 60 --stall-at 95,300 --tag final-check-E
    # F. a lobby nobody sees (the auction starts as soon as the game is published)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq \
        --rounds 2 --keep --lobby-s 0 --ticks 100 --tick-ms 500 --tag final-check-F

The exit code is 1 when a match could not be played. Pass: `TOTAL` shows zero for `rejected`,
`deadlines_missed`, `late_bids`, `fallbacks`, `exceptions`, `http_429`, `series_findings` and
`invalid_games`; `late_actions`, `ticks_unseen` and `uncertain_writes` zero outside runs C and E.
Only one such run at a time on a machine (one server, port 8080); nobody else may start a server
while it runs.
