## 4. What survives a new game in the runtime

Read in `runtime/state.py` and `runtime/bot.py`; "kept process" below is a bot that plays the next
game without being restarted (`lifecycle.forever`, which `spicebot run` and `arena/remote.py` use).

| state | on a new game | verdict |
|---|---|---|
| the mirror of the game: phase, tick, game name, map id, auction rules, stores, zones, suppliers, product, stock, prices, contracts, standings, team count, open and closed rounds, auctioned stores, `restricted_rounds_seen` | cleared by `GameState.reset_game` | right |
| contract duration limit and the game length inferred from it (`max_contract_duration`, `playing_ticks`, `playing_ticks_exact`) | cleared (back to the configured override, if any) and probed again in `_begin_playing`; seen in the logs of both games of a kept process (`game_length_inferred` twice) | right. Weak point that is not about new games: the probe is one request, never repeated. If it fails (`duration_probe_failed`, `duration_probe_unexpected`) the limit is unknown for the whole game: the baseline family then orders `min_duration` contracts, every arena opponent orders nothing (`BaseOpponent.legal_duration` returns `None`). Not changed; listed under risks. |
| `me` | kept | right |
| `balance` | kept. In a lobby the server still reports the cash of the game before; the runtime ignores the balance of tick events in LOBBY and reads it again at the first auction event | right when the lobby was seen. When it was not, the first round of the new game was bid with the last game's cash (millions). Fixed with the detection below (`_new_game` now reads the identity when the game is first seen after its lobby). |
| beliefs (`params`): overrides over priors | kept; they are constants of the configuration, the runtime has no estimator | right. Estimators live in the strategies and are theirs to reset. |
| measured tick interval `_tick_interval_s` (smoothing 0.3) | kept | right when every game of a series has the same tick. If the organizer changes it, the first ticks of the next game compute their deadline from the old interval; the old value's weight is 3% after 10 ticks. Left as it is. |
| per-game flags of the bot: `_generation`, round tasks, `_round_first_seen_ms`, `_playing_started`, `_playing_since`, `_saw_pre_playing`, `_pending_tick`, `_decided_tick`, `_contracts_tick`, `_last_tick_at`, `_calibrated`, `_next_identify` | reset by `_new_game` | right, provided the new game is detected (below) |
| `_active_generation`, `_finished_generation`, `_discovered_generation` | not reset; they are compared with the generation, which changes | right |
| counters | run for the life of the process; the journal's `game_finished` record carries the running totals | right, but a reader of a journal must take differences (`apex_live` does) |
| API client: latency per route (last 512), clock offset (last 256 samples), token buckets (recover to nominal), circuit breaker, bid cooldown | kept | right: they describe the server and the network. `_calibrated` is reset, so a new burst of clock samples is taken in every lobby that is seen. |
| stream: connection, reconnect budget, `_quick_closes` | kept | right |
| background tasks of the old game (`_after_round_closed`, supplier refresh) | not cancelled; a late one applies a snapshot that the new game's discovery overwrites | harmless by reading; nothing seen in the runs |
| the strategy object | kept: built once per process | SpiceBot's strategies must forget by themselves (the coordinator's 6d0da73 for `BaselineAgent._queue_lost`). Arena opponents never do: see 1.5, `FreshEachGame`. |
| **detection of the new game** (`GameState._maybe_new_game`) | only a LOBBY seen after a later phase, or a changed game name or map id | **defect**, fixed: see below |

### The defect: a game whose lobby is never seen

The server sends no event when a game is published (`GameStateService.stageState` applies the phase
and broadcasts nothing); a connected bot learns of the lobby from its poll of `GET /game/state`,
every `lifecycle.state_poll_s` = 2 s while it is not PLAYING. The practice server gives every game
the same name (`practice fixed`) and map id (1). If no poll lands in the lobby (a lobby shorter
than the poll, or the server unreachable through it: the four practice records in
`spicebot/battles/` all show `stream_disconnected reason="closed by server"` followed by one to
three `open refused: HTTP 502` around the lobby), the old runtime saw AUCTION or PLAYING with the
same name and map and concluded nothing: it kept the finished game's mirror, `_playing_started`
stayed true and `_decided_tick` stayed at the last tick of the old game, so `_decide` returned for
every tick of the new game. The bot bid with stale state and then did nothing for a whole game.

Fix (`runtime/state.py`, `runtime/bot.py`): the state remembers that the game it holds was seen
FINISHED after at least one tick (`played_out`); an AUCTION or PLAYING phase after that is a new
game when the message cannot be an old one, that is when it is a stream event or the answer to a
poll made by the main loop (`in_order=True`; polls of background tasks are excluded because their
answers can arrive late). The game is then discovered again and the balance read.
Unit tests: `tests/unit/test_state.py` (three) and
`tests/unit/test_bot_lifecycle.py::test_the_next_game_is_played_even_if_its_lobby_was_never_seen`,
which fails on the old runtime (`generation` stays 0). Live evidence: section 3.4, run F.
What the fix does not do: the auction round that is open when the game is discovered is played only
if another event of that round arrives (its task is started by auction events), so the first round
can still be lost; on the practice server a round lasts 10 s and the poll comes within 2 s.
