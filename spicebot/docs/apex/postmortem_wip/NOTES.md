# Post-mortem agent: fact log (survives context compaction). Updated 03:30.

## State of the worktree (/home/razvan/SpiceRush-wt/apex-postmortem, branch apex-postmortem, HEAD 6d0da73, nothing committed yet)
Uncommitted, planned commits:
 c1 arena/live_runner.py: SIGINT/SIGTERM -> bot.stop so summary.json is written (c1 content staged from scratch file /tmp/claude-1000/s/884759033213/scratchpad/live_runner_c1.py via git hash-object + update-index --cacheinfo)
 c2 arena/live_runner.py FreshEachGame (opponent rebuilt per game; ARENA_KEEP_AGENT=1 keeps) + tests/unit/test_live_runner.py
 c3 runtime: new game detected when its lobby was never seen (state.py played_out + in_order; bot.py _poll_state(in_order=True) from housekeeping/watchdog, _refresh_identity in _new_game) + tests in test_state.py (3) and test_bot_lifecycle.py (1; fails on old runtime: generation 0)
 c4 arena/apex_live.py + arena/apex_trace.py + tests/unit/test_apex_live.py (10 tests)
 c5 docs/apex/postmortem.md
ruff: `ruff check src arena` has 5 pre-existing errors (arena/campaign.py, live.py, server.py), none in my files.
unit suite: running (log /tmp/claude-1000/s/884759033213/scratchpad/out/unit_suite_1.log)

## Simulator facts (gpt62_apex_v2)
- pm-trace seeds 1..12 arena20 focus: ranks 18,12,5,14,6,6,5,10,7,4,4,3 (mean 7.8); seed 1 = start-up cash deadlock.
- apex_series kept(B) vs fresh(A), seed postmortem-series, 6 series x 3 rounds (/tmp/.../out/series_gpt62_keep.{log,json}):
  arena20: r1 identical 6/6; r2 rank A 8.83 B 6.17, score B/A-1 +0.172+-0.190, identical 1/6; r3 A 4.33 B 4.17 +0.036+-0.081 identical 1/6
  pricewar19: r1 identical 6/6; r2 A 12.33 B 8.17 identical 0/6; r3 A 8.50 B 7.00 identical 0/6
  => kept object differs from fresh in 23/24 later-round games but is NOT worse (if anything better). No rejections/errors.
- Collapses (score < 700k with 2 stores): fresh: arena20 s1r1 (3,575 rank 18); pricewar19 s1r2 (611,972 rank 18), s5r2 (186,572 rank 18), s5r3 (17,229 rank 20); kept: pricewar19 s4r2 (26,497 rank 20). => 4/36 fresh games (11%), 1/24 kept later rounds.
- Traces of 3 collapses (scratch trace_series_game.py; logs out/trace_collapse_{a,b}.log): all the same: paid 88% at auction, starts with ~12k, first contract(s) QUEUED (0 active units), cancelled after 3 ticks at 20% loss, repeats 3-5 times, cash ~4.5k by tick 15-20, then no order for 100-450 ticks (380, 119, 446 idle ticks). Starts at tick 0-20, NOT tick 90.
- Kept object 15-game series (scratch kept_series.py, seed postmortem-kept, arena20; log out/kept_series_arena20.log): ~310 orders/game; _submitted allowance 4,000 (challengers.py:343 _allow_new_orders, :408) expected crossed in game ~12-13 -> READ THE LOG for the tick and what follows.
- gpt62 params: cash_share_first .72, next .90, value_share .95, total_spend_cap .90, reserve 3 ticks + 8000, final bid = max(high+5% limit, 1.18 x median(closing/value) x value), shadow (1.0,100), startup 4 / steady 24 ticks, roll False, premium_by_util ((.65,0),(.85,1),(9.9,2)), stuck_premium 3, chunk_share .12, stock_ticks .35, max_cash_share .95.
- legal_duration (base.py:205) returns None when obs.max_contract_duration is None -> no orders. Live: None unless the duration probe at _begin_playing succeeds (bot.py:736; not retried). Baseline uses `or cfg.min_duration`.
- _storeless_rivals uses obs.standings (practice server lists 24-27 teams, 20 play).

## Real practice server records (spicebot/battles/*/bot.out)
- streams closed "by server" for all clients at the same instants around lobby/after games (e.g. 01:01:30, 01:04:13, 01:05:39 in lobby; 9-16 s or exactly 5 min after game end), each followed by 1-3 "open refused: HTTP 502" for 0.5-15 s. No mid-game stream close in the four runs. Longest stream seen 28 min 50 s.
- PLAYING 1000 s for 500 ticks; auction 400 s; lobby from discovery to auction 2-6 min.
- adaptive run 00:24: 7 order_uncertain, 7 price_failed, 4 cancel_failed in bursts.

## Live runs (apex_live), outputs under spicebot/var/arena/apex/live/<run>
- smoke1 (2 games x 40 ticks, kept): all counters 0; works. Focus skeleton got 1 store in game 2 (outbid by 0.67% repeatedly: a twin with slightly more cash).
- L1 postmortem-L1: running (log out/L1.log)
- TODO L2 (2000 ms, round 10 s), L3 generated-par --restart-at 120, L4 default-seq, L5 stream-lifetime/stall with gpt62 focus, L6 pricewar19 gpt62 focus kept (ARENA_KEEP_AGENT=1), L7 --lobby-s 0 (missed lobby) before/after runtime fix.

## Hypotheses for "failed after tick 90"
A start-up cash deadlock (bot plan): reproduced, 11% of games in sim, but from tick 0-20.
H-allowance: kept object stops ordering after 4,000 contracts over all games (~12 games) -> our launcher (forever=1) -> fixed by FreshEachGame. Fits "mid-game stop" at an arbitrary tick.
H-stale-mirror: contracts event later than 250 ms grace -> duplicate order wave (runtime guard allows 1-tick-old mirror; bot.py _act). Test: scratch stale_mirror.py (simulator), TODO.
H-stall: server stalls -> uncertain writes.
H-stream: mid-game stream close + 502s; orders withheld while blind; non-rolling 24-tick supply runs out.
H-probe: duration probe fails -> never orders (from tick 0).
H-missed-lobby: fixed in runtime; from tick 0.
Ruled out: contract limits in one game (peak 21 live, <=370/game), rate limits (<=4 orders/tick), decision time (2 ms; 9 ms live max), ticks_left logic.

## 03:40 kept 15-game series result (out/kept_series_arena20.log, seed postmortem-kept, arena20, one gpt62_apex_v2 object)
games 0-12 normal: ranks 12,8,5,12,7,3,3,14,11,5,8,18,10 (game 8 slow start idle 47; game 11 start-up deadlock idle 361, score 288,408)
game 13 (14th): _submitted hits 4000 at tick 351 = last order; score 882,103 at tick 400 and still 882,103 at 499; rank 17 (also a start deadlock 201 idle ticks at the beginning)
game 14 (15th): 0 orders, 500 idle ticks, score 11,897 (= cash after auction), rank 19.
=> H-allowance reproduced: a kept object stops ordering for good after 4,000 orders (~13 games). Strongest candidate that is in our code; fixed by FreshEachGame.
Report drafts: scratch report_part3_static.md, report_audit_static.md

## 03:45 COORDINATOR NOTE 2 (course correction, must address before completing)
The record of the real match is now on file (read in place, read-only):
 /home/razvan/SpiceRush/spicebot/battles/20261206-013509-gpt62_apex_v2-Byte_M3_Pro/ (report.md, report.json, bot.out, meta.json, analysis_E44.md, journal?)
 full server export: /home/razvan/SpiceRush/spicebot/battles/exports/20261206-015024-game13-practice-base/ (db/*.csv, teams_by_tick.csv, stores_by_tick.csv, world.json)
 gpt62_blackout_v2 = "Byte M3 Pro 2": battles/20261206-014103-gpt62_blackout_v2-Byte_M3_Pro_2/
 other exports: games 7, 12, 17 (battles/README.md); team's tables experiments/results/E44_practice_game13.md; scripts experiments/match_export/; `git merge apex-predator` (949e05c) brings all into my worktree.
Coordinator's reading (verify): no crash; 191 prices, 217 orders, 2 cancels, 1 rejected write. New map 40 stores/20 teams, 4 unbid; bought two small stores (167 and 87 customers for 14,310 and 6,826), kept 78,864; top four spent 88-92% on one 305-351-customer store plus a bargain (444-520 customers). First at tick 60 (180,072, unspent cash counts), 6th at 90, 9th at 100, 10th from 120, 11th at end (1,024,010; winner 2,532,588). Profit/tick 2,033 (30-60), 1,549 (60-90), 1,082 (90-120), <2,000 until 300; leaders 3,000 -> 7,400. At tick 50 prices dropped 33.3->27.6 and 35.9->29.1 as Diana bots in its zones went to ~28; zone-mate "Bot 6" sold at 26.0 all game; unit cost 21.7 (offer 20.5 on list 18.55, 24-tick contracts), leaders 19.9-20.2.
NEEDED (replaces Part 1 reproduction; Parts 2 and 3 stand; keep what I found):
 1. precise account from journal+export: why it bid so little (caps, store values, final-bid rule round by round; stores passed on and what they went for); each of its two shops ticks 40-130 (price, zone avg, rating, stock, sales, margin); fall in profit decomposed: price followed down / unit cost / lost share.
 2. same for gpt62_blackout_v2 (13th: 338 customers for 84,171, unit cost 22.7).
 3. lesson list for apex_predator, each with number + module (auction, parallel, supply, pricing); check each against enhanced_v3's code (would v3 make the same mistake?); use experiments/auction_replay.py --export battles/exports/20261206-015024-game13-practice-base/ for the auction part.
 4. runtime defects in the journal (the one rejected write, late ticks, a reconnect, the second game "in progress" in report.md with no data): report with lines.
Status at 03:45: commits e984808 (signals), c32248c (FreshEachGame), 98a9a6e (runtime missed lobby). L1 done (focus ranks 1,3,4; games 2,3 all-zero counters; game 1 overloaded: 2 rej, 3 unc, 1 late; gpt62 watched ranks 4,14,3, no errors, fresh object confirmed by 4-tick first contracts). L2 running (task bqjwzginx, log out/L2.log). Trace dev jobs running (out/trace_dev_arena20.log, out/trace_dev_openai2.log). Unit suite: only the known opus test fails. live_runner logger renamed to spicebot.arena (uncommitted).
