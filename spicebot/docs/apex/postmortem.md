# Post-mortem of `gpt62_apex_v2` and live validation of the final bot

## STATUS AT PAUSE (6 December 2026, about 04:05 EET)

Work was paused on the coordinator's order. This section is the whole state: a later session can
continue from this file and the branch `apex-postmortem` alone. The report proper is NOT written
yet; its material is below and in `docs/apex/postmortem_wip/` (drafts of three sections, my notes,
the raw output of every run quoted here).

Everything I started is stopped: the live match L2 was interrupted (SIGINT to its own PID 420366;
it stopped its 20 bot processes and its Java server, PID 420392); port 8080 is free.

Commands are run from `spicebot/` of the worktree with

    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java
    PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
    G13=battles/exports/20261206-015024-game13-practice-base

### 1. What is finished (code, all committed)

| commit | what |
|---|---|
| `e984808` | `arena/live_runner.py`: stops on SIGINT and SIGTERM as `spicebot run` does (before: no `summary.json`) |
| `c32248c` | `arena/live_runner.py`: an arena opponent is built again for every game (`FreshEachGame`; `ARENA_KEEP_AGENT=1` keeps the old behaviour) + `tests/unit/test_live_runner.py` |
| `98a9a6e` | `runtime/state.py`, `runtime/bot.py`: a new game is noticed even when its lobby was never seen (`played_out`, `in_order`) + 4 unit tests |
| `548c4d6` | `arena/live_runner.py`: the rebuild is logged on a logger that has a handler (`spicebot.arena`) |
| `b59b803` | merge of `apex-predator` (949e05c), as the coordinator's note offered |
| this WIP commit | `arena/apex_live.py` (live validation, series of games), `arena/apex_trace.py` (paired traced games), `tests/unit/test_apex_live.py` (10 tests), `experiments/match_export/apex_{auction_account,shop_ticks,supply_account}.py` (the recorded match), this file, `docs/apex/postmortem_wip/` |

Checks after the merge: `ruff check` passes on my files; my four test files pass (37 tests:
`PYTHONPATH=src $PY -m pytest tests/unit/test_apex_live.py tests/unit/test_live_runner.py tests/unit/test_state.py tests/unit/test_bot_lifecycle.py -q -p no:cacheprovider`).
The WHOLE unit suite was last run BEFORE the merge (only the known opus test failed); it has not
been rerun after the merge.

### 2. The recorded match (game 13, "practice base"): what is measured

Sources: the bot's journal `battles/20261206-013509-gpt62_apex_v2-Byte_M3_Pro/journal/20261206-013509.jsonl`,
its `bot.out`, and the server export `$G13`. The server is the teams' own practice server, not the
organizers'.

#### 2.1 The coordinator's reading, point by point

* "It did not crash; 191 price changes, 217 orders, 2 cancellations, 1 rejected write": correct.
  The one HTTP 400 is the runtime's own probe of the contract-length limit
  (`POST /contracts {"quantityPerTick": 1, "durationTicks": 100001}` at 01:57:12.392), sent on
  purpose. Counters at the end: `actions_rejected 0, deadlines_missed 0, uncertain_writes 0,
  agent_errors 0, strategy_fallbacks 0, resyncs 7`; all 499 ticks seen, tick interval median
  2.001 s, p99 2.153 s, longest 2.356 s; answers after the tick: median 229 ms, p99 473 ms,
  longest 634 ms.
* "Two small stores for 14,310 and 6,826, kept 78,864": correct (rounds 12 and 13). TO ADD: the
  bot did not see rounds 1 to 6. Both our processes lost the server from 01:50:20 to 01:51:33
  (`bot.out` lines 26-34: `identify_failed ... could not connect: ConnectError`,
  `stream_disconnected connection=14 reason="no data for 40s"` at 01:50:33, reconnected 01:51:33.7);
  the auction began at 01:50:24.29; the first auction record in the journal is round id 287
  (round 7) at 01:51:34.057. Other teams bid in rounds 1-6, so the fault was on our side of the
  connection or in the server's proxy; it cannot be told from our records.
* "The top four spent 88 to 92% on one 305-to-351-customer store plus a bargain": correct.
  Diana 1 88,039 + 3,752; Diana 2 88,088 + 3,777; Diana 3 91,358 + 534; Andrei 88,029 + 492.
* "First at tick 60, sixth at 90, ninth at 100, tenth from 120, eleventh at the end": correct
  (rank 2 or 3 at ticks 0-40, 1 at 50 and 60, 2 at 70, 5 at 80, 6 at 90, 9 at 100, 8 at 110, 10 at 120).
* "Profit per tick 2,033, 1,549, 1,082": these are score differences, and the score wobbles with
  the 24-tick prepayment waves (a live contract counts at 80% of what is left of it). The
  operating profit (revenue minus the cost of the units delivered), per tick: ticks 11-20 2,568;
  21-30 2,342; 31-40 2,042; 41-50 1,851; 51-60 1,546; 61-70 1,411; 71-80 1,417; 81-90 1,424;
  91-100 1,450; 101-110 1,129; 111-120 1,153; 121-130 1,333; 131-150 1,437; 151-200 1,574;
  201-300 1,682; 301-400 2,111; 401-500 2,470. So the fall begins at tick 20, not at 50 or 90, and
  the bottom is ticks 101-120.
* "At tick 50 its prices dropped from 33.3 to 27.6 and 35.9 to 29.1": the fall is gradual. Outpost
  42: 43 (tick 6), 38 (10), 35 (16), 33 (20), 31 (26-28), 31-34 (31-36), 30 (43), 29 (47), 28
  (54-66), 27.0-28.0 until 150. Outpost 55: 41 (7), 36 (14-29), 35 (40), 34 (43), 33 (48), 31 (54),
  30 (55-66), 28.0-30.4 until 150.
* "Bot 6 sold at 26.0 all game": correct (unit cost 26.0, margin 0, rank 19; the largest seller of
  the zone, 101 to 210 units per tick, so it weighs most in the sales-weighted average).
* "Unit cost 21.7; leaders 19.9 to 20.2": correct. Recomputed: 21.64 per delivered unit (Diana 1
  19.88, Diana 2 20.02, Andrei 20.39, Byte M3 Pro 2 22.71).

#### 2.2 The auction, round by round (item 1)

    PYTHONPATH=src:. $PY experiments/match_export/apex_auction_account.py $G13 "Byte M3 Pro" gpt62_apex_v2 \
        battles/20261206-013509-gpt62_apex_v2-Byte_M3_Pro/journal/20261206-013509.jsonl 6

The script rebuilds what the plan computed in every round from the world as the bot saw it (the
last argument is the number of rounds it did not see). It reproduces the two real bids within
1.2% (14,136 for 14,310; 6,743 for 6,826), so the account below is the plan's own arithmetic.
The plan sees no game length (`playing_ticks None`) and assumes 500; that was right.

| round | store (customers) | sold for, to | what the plan said |
|---|---|---|---|
| 1-6 | Outpost 7 (173), 5 (338, two zones), 64 (101), 59 (87), 58 (150), 6 (101) | 59,450; 81,067; 534; 351; 36,707; 249 | not seen (connection down) |
| 7, 8, 11 | Outpost 47 (125), 49 (87), 53 (101) | 205; 1; 6,775 | not worth it: value under 0.65 x the P75 of the stores still to come |
| 9 | Outpost 57 (348, two zones) | 91,358 Diana 3 | worth it; cap 72,000 (`cash_share_first` 0.72); the visible bid was already 91,358: no bid |
| 10 | Outpost 56 (351, two zones) | 88,039 Diana 1 | the same: cap 72,000, visible 88,039 |
| 12 | Outpost 42 (167) | 14,310 ours | worth it (it is the P75); final bid = max(visible 6,577 + 5% of the cap, 1.18 x median closing ratio x value) = 14,310. The "market" was the median of the 5 closings seen (205; 1; 91,358; 88,039; 6,775), each divided by the store's value: 1.2% of value |
| 13 | Outpost 55 (87) | 6,826 ours | second store: floor is `second_quality` 0.40 x P75, the store is at 0.49: worth it; final bid 6,826 on a visible bid of 1 |
| 14-40 | 27 stores | | two stores owned: nothing more can be bought |

Passed on after round 13 while holding 78,864: Outpost 70 (281 customers) 77,827; Outpost 46 (346)
88,088; Outpost 54 (237) 76,000; Outpost 69 (305) 88,029; Outpost 48 (261) 65,000; Outpost 68
(333) 21,542 in round 40; four stores got no bid at all (61, 4, 50, 41: 125 to 169 customers).

Why so little, in one sentence each: (a) the first-store cap of 72% is under what a two-zone
store cost here (76,000 to 91,358; the last one 21,542); (b) the second slot was filled in round
13 with the worst class of store because the second-store floor is 0.40 of the P75; (c) the price
rule was fine (it bought at the going rate of unwanted stores) but two slots is the limit, so the
cash it saved could never be used: 78,864 idle.

The outage did not cause it. With full sight (`experiments/auction_replay.py --export $G13 --seats
"Byte M3 Pro" --trace "Byte M3 Pro" --spec '{"kind":"opponent","name":"gpt62_apex_v2"}'`) the plan
buys Outpost 7 for 63,050 in round 1 (no closing yet: it bids the visible bid + 5% of the cap)
and Outpost 64 for 14,160: 274 customers for 77,210, a worse deal.

#### 2.3 The two shops, ticks 2 to 500 (item 1)

    $PY -I experiments/match_export/apex_shop_ticks.py $G13 "Byte M3 Pro"                 # windows + decomposition
    $PY -I experiments/match_export/apex_shop_ticks.py $G13 "Byte M3 Pro" --ticks 2-66    # tick by tick, with rivals

Output saved in `docs/apex/postmortem_wip/out/shops_apex.txt` (and `shops_leaders.txt` for Diana 1,
Diana 2, Andrei). A contract delivers on ticks START+1..END (checked: stock + delivered - sold is
the next stock on all 295 ticks that have both snapshots, both shops, no mismatch), so a 24-tick
contract is paid for 24 ticks and delivers 23 times.

Both shops together (customers; price; zone average weighted by sales, which is what the rating
formula uses; price against it; units per tick; cost of a delivered unit; profit per tick):

| ticks | customers | price | zone avg | vs avg | units | unit cost | profit/tick |
|---|---|---|---|---|---|---|---|
| 11-20 | 260.9 | 35.73 | 33.30 | +7.3% | 174.0 | 21.04 | 2,568 |
| 21-30 | 264.6 | 34.46 | 32.79 | +5.1% | 175.0 | 21.07 | 2,342 |
| 31-40 | 264.0 | 33.59 | 32.22 | +4.2% | 188.8 | 22.27 | 2,042 |
| 41-50 | 263.8 | 31.13 | 30.62 | +1.7% | 203.3 | 22.17 | 1,851 |
| 51-60 | 262.4 | 29.44 | 29.46 | -0.1% | 209.2 | 21.85 | 1,546 |
| 61-90 | 263.4 | 28.52 | 28.82 | -1.1% | 219.4 | 22.06 | 1,417 |
| 91-120 | 263.3 | 27.70 | 28.10 | -1.4% | 224.7 | 22.08 | 1,244 |
| 121-150 | 264.7 | 27.68 | 28.19 | -1.8% | 226.4 | 21.56 | 1,402 |
| 151-300 | 265.5 | 29.30 | 28.79 | +1.8% | 216.9 | 21.68 | 1,646 |
| 301-500 | 280.0 | 32.75 | 31.99 | +2.4% | 203.5 | 21.33 | 2,290 |

Service was 100% in every window; ratings rose from 3.00 to 3.35 by tick 120 (4.57 at the end).

The fall in numbers (profit = customers x units per customer x (price - cost of a delivered unit)):

* ticks 31-40 to 91-120: 264.0 x 0.715 x (33.59 - 22.27) = 2,138 falls to 263.3 x 0.854 x
  (27.70 - 22.08) = 1,262: -875 per tick = price on the same units -1,109, units added by the
  lower price +198, unit cost +42 (it fell by 0.19), customers -6. So the price it followed down
  is 104% of the fall, the unit cost -5%, lost share 1%.
* from the peak, ticks 11-20 to 101-120: 2,556 falls to 1,190: -1,366 = price -1,485, units added
  +330, unit cost -232 (21.04 to 22.05), customers +21. Price 85%, unit cost 17%, share -2%.

There was no lost share: 259 to 265 customers throughout, because all four stores of each zone
gained rating in step.

Why the price fell: in the plan `price = min(optimiser, ceiling)`, and the ceiling is
`ceiling_table = ((2.5, 0.96), (3.5, 1.00), (4.5, 1.04), ...)` times the zone average the plan
infers from its own rating changes: with a rating between 2.5 and 3.5 the price may not exceed the
zone average. From tick 45 on the price IS the zone average (-0.3% to -2.8% until tick 150; +1.9%
to +3.8% once the ratings passed 3.5, at about ticks 140 and 160). The zone averages fell because Diana 2 cut
from 56 (tick 31) to 48, 40, 36, 31 (tick 42), 28 (tick 46), 27 (tick 61) in Tribe 3, where Bot 6
sat at 26.0 from tick 2; and in Tribe 17 Bot 1 cut from 44 (tick 33) to 31 (tick 50) and Echipa 13
from 34 to 31 (tick 54).

The leaders sold at the same prices in that phase. Diana 1, both shops: price 56.8 (ticks 2-10),
51.4 (11-30), 34.8 (31-60), 28.3 (61-90), 27.3 (91-150), 29.3 (151-300), 36.9 (301-500); against
its zone averages +41%, +37%, +8.5%, -3.9%, -5.0%, -4.9%, -1.7%, +4.1%; customers 520, 486, 460,
504, 541, 563, 615, 612; profit per tick 1,962; 2,543; 3,794; 3,224; 3,392; 3,647; 4,635; 6,705.
So the price war of ticks 60-150 was led by the leaders themselves (4 to 9% under their zone
averages, to win back the rating they spent at the start); what set them apart is twice the
customers, a cheaper unit (below), faster customer growth, and a price of 36-38 in the last 200
ticks where ours stayed at 31.5 in Outpost 42 (ceiling 1.04 x average; Diana 2 next door 36.5).

Other facts of the shops:

* First sale at tick 6 and 7. The first two orders (tick 1, offer = list price 18 at Drill 5)
  stayed in the queue 3 ticks and were cancelled at tick 4 for a loss of 5,602; the new ones at
  21, 20 and 19 for 24 ticks left 1,431 in cash at tick 5 (24 ticks prepaid for 148 units a tick
  cost 71,832). The leaders sold from tick 2.
* Supply gaps when the first 24-tick wave ended: ticks 29-30 in Outpost 42 (46 units delivered
  instead of 142; the plan raised its price to 51-53; rating -0.042 in two ticks) and tick 53 in
  Outpost 55. On ticks 29-30 the profit was 1,640 and 1,463, more than the 1,297 of tick 28 at
  price 31: the price of 31 was already a sacrifice of a fifth of the current profit for rating.
* In ticks 11-30 our 261 customers earned 2,455 a tick, as much as Diana 1's 486 (2,543), who had
  no cash and sold 0.20 units per customer at 51. That is the head start that made us first at
  tick 50-60, and all of it came from the unspent cash.

#### 2.4 Supply (item 1 and lesson)

    $PY -I experiments/match_export/apex_supply_account.py $G13 "Byte M3 Pro;Byte M3 Pro 2;Diana 1;Diana 2;Andrei"
    $PY -I experiments/match_export/apex_supply_account.py battles/exports/20261206-010602-game12-practice-fixed "Byte M3 Pro;Diana 2"

Output in `docs/apex/postmortem_wip/out/supply_g13.txt` and `supply_g12.txt`.

| team | net paid per delivered unit | offer | list | premium | contract length | rolled | lost on queued cancels |
|---|---|---|---|---|---|---|---|
| Byte M3 Pro (gpt62_apex_v2) | 21.64 | 20.5 | 18.55 | +1.8 to +2.2 | 24 all game | never | 5,602 |
| Byte M3 Pro 2 (gpt62_blackout_v2) | 22.71 | 21.4 | 18.6 | +2.5 to +3.0 | 5 until tick 60, 13 until 150, then 36 | never | 1,764 |
| Diana 1 | 19.88 | 18.85 | 18.45 | +0.2 to +0.44 | 5, 9, 19, 42, 49 by phase | every long contract | 131,580 |
| Diana 2 | 20.02 | 18.87 | 18.45 | +0.1 to +0.39 | 5, 8, 19, 40, 49 | every long contract | 140,431 |
| Andrei | 20.39 | 19.8 | 19.5 | 0 to +1.3 | 5, 7, 14, 45, 50 | every contract | 11,407 |

"Rolled" = cancelled one tick before the end: the refund clock starts at activation, so it
returns 0.8 x 2 ticks for one delivery given up; a 50-tick contract then costs 1.008 of its offer
per delivered unit, a plain 24-tick one 24/23 = 1.043.
Our 21.64 against Diana 1's 19.88 is +1.76 on 103,973 units = 183,000 credits (18% of our final
score). In game 12 `enhanced_v2` (live, as Byte M3 Pro) paid 20.78 against Diana 2's 19.34: the
same premium (+1.0), but only 31 to 64% of its units from the cheapest supplier (Diana 93-100%).

#### 2.5 `gpt62_blackout_v2` in the same game (item 2)

    PYTHONPATH=src:. $PY experiments/match_export/apex_auction_account.py $G13 "Byte M3 Pro 2" gpt62_blackout_v2 \
        battles/20261206-014103-gpt62_blackout_v2-Byte_M3_Pro_2/journal/20261206-014103.jsonl 6

Output in `docs/apex/postmortem_wip/out/auction_blackout.txt`; the rebuilt final bids match the
real ones (56,800 and 69,737 exactly; 14,305 for 14,434).

* It missed the same six rounds (same outage).
* First-store cap 60,000. It bid in the open (+1.5% steps) on every two-zone store, up to 46,244
  to 54,392, and its final call was only the visible bid + 3% of the cap (47,361 to 56,800). Those
  stores closed at 76,000 to 91,358. It could never have won one.
* It bought Outpost 66 (169 customers) for 14,434 in round 29. Then its rule "one store and at
  most 35% of the lots left: bid the full cap" fired, at round 33 instead of 27 because its count
  of closed rounds was six short after the outage: 69,742 on Outpost 60 (lost to 70,000 by 258),
  then 69,737 for Outpost 9 (170 customers, one zone) in round 34 against Bot 4's 65,000.
  The same class of store then went for 22,500 (round 38, same zone) and 21,542 (round 39); the
  two-zone Outpost 68 (333 customers) went for 21,542 in round 40; Outpost 41 (160 customers) got
  no bid in round 35.
* Result: 338 customers for 84,171 = 249 per customer (apex 83, Diana 1 177), 15,829 in cash.
* Supply: 5-tick contracts until tick 60 cost 25.7 to 26.3 per delivered unit (5 paid, 4
  delivered), 23.1 until tick 150, 21.9 to 22.2 after; premium +2.5 to +3.0. Whole game 22.71,
  +2.83 over Diana 1 on 136,919 units = 387,000 credits.
* Prices (the team's E44 table, not yet recomputed by me): Outpost 9 28.9 (ticks 2-50), 26.8
  (51-150), 27.4 (151-300), 32.7 (301-500) next to Bot 6 at 26.0, Stefan 2 at 28.5-31.4 and
  Diana 3; Outpost 66 34.3, 27.6, 27.5, 34.7. Its plan prices at 0.92 x the zone average until
  tick 120 (`attack`) and then at most 1.00 x until rating 4.2. Mean price 30.0, margin 7.19.
* NOT DONE: its shop tables by window (command: `$PY -I experiments/match_export/apex_shop_ticks.py
  $G13 "Byte M3 Pro 2"`), and its profit decomposition.

#### 2.6 Would `enhanced_v3` have done the same? (item 3, auction part done)

    PYTHONPATH=src $PY experiments/auction_replay.py --export $G13 --seats "Byte M3 Pro" --trace "Byte M3 Pro" \
        --spec '{"kind":"opponent","name":"gpt62_apex_v2"}' --spec '{"kind":"spicebot","strategy":"enhanced_v3"}' \
        --spec '{"kind":"spicebot","strategy":"apex_predator"}' --spec '{"kind":"spicebot","strategy":"enhanced_v2"}'
    (the same with --seats "Byte M3 Pro 2" and the blackout spec; and with no --seats for all 20 seats)

| seat | strategy | stores | paid | customers (replay's count) | bought |
|---|---|---|---|---|---|
| Byte M3 Pro | (real) | 2 | 21,136 | 254 | Outpost 42, 55 |
| Byte M3 Pro | gpt62_apex_v2, full sight | 2 | 77,210 | 273.6 | Outpost 7 (63,050), 64 (14,160) |
| Byte M3 Pro | enhanced_v3 = enhanced_v2 = apex_predator skeleton | 2 | 80,753 | 426.2 | Outpost 63 (27,765, round 17), 66 (52,988, round 29) |
| Byte M3 Pro 2 | (real) | 2 | 84,171 | 338.5 | Outpost 66, 9 |
| Byte M3 Pro 2 | gpt62_blackout_v2, full sight | 2 | 84,524 | 307.7 | Outpost 72 (27,500), 66 (57,024) |
| Byte M3 Pro 2 | enhanced_v3 | 2 | 87,376 | 433.9 | Outpost 63 (27,765), 48 (59,611, two zones) |
| all 20 in turn | real teams | 1.80 | 61,857 | 335.1 | |
| all 20 in turn | gpt62_apex_v2 | 2.00 | 76,988 | 276.4 | |
| all 20 in turn | gpt62_blackout_v2 | 2.00 | 82,100 | 353.4 | |
| all 20 in turn | enhanced_v3 = apex_predator | 2.00 | 82,946 | 411.6 | |

The replay is a model (rivals' recorded bids, displaced rivals come back later): its customer
count uses its own final ownership; at the real occupancy v3's two stores in the first seat have
173 + 169 = 342 customers.
Reading: v3 does not stop at 21,000 and buys about half as many customers again as gpt62. But it
makes two mistakes of the same family: (a) no two-zone store in rounds 2 to 28 (they closed at
76,000 to 91,358; v3's ceiling with two slots free is `split_high` 0.70 of spendable cash, about
65,000); (b) it pays 27,765 and 52,988 for single-zone stores that the rivals' last bids valued
at 14,149 and 14,434 (its price to beat is `market_markup` 1.1 x the dearest recent closing, and
the recent closings were two-zone stores), where the leaders paid 492 to 3,777 for their second
store. The leaders' recipe, one two-zone store for 88-91% of the cash and then a leftover for
under 4%, is outside v3's rules.

NOT DONE for item 3: the check of v3's PRICING and SUPPLY code against the zones of this game
(would it follow the zone average down; what it charges in the last 200 ticks; its premium and
contract length on a real server). What I have: in the simulator v3's unit cost is 21.5-21.6
(premium 1.66-1.73 on a list of 19.0, rolled, 42 ticks by units), no better than gpt62's real
21.64; v3 ends at 40.7-41.2 (0.99 of its rivals) in the simulator, so it does raise its price at
the end.

#### 2.7 Lesson list for `apex_predator` (draft; numbers above)

1. AUCTION: buy customers, not savings. 254 customers for 21,136 with 78,864 idle, against 444 to
   520 for 88-92% of the cash. A start customer earned 3,721 (us) to 4,852 (Diana 1) over the
   game; a two-zone store at 88,000 costs about 250 per customer. Of the final gap to Diana 1
   (1,508,578), her customers at our profit per customer would close 919,000 (61%); our customers
   at her profit per customer 287,000. v3: buys 342 to 426, still no two-zone store.
2. AUCTION: the first-slot ceiling must reach about 92% of the cash for a two-zone store (twice
   the customers of the others) when cheap stores are plentiful for the second slot (here 13 of
   40 stores closed under 7,000 and 4 got no bid). v3: ceiling 70% with two slots free: same miss.
3. AUCTION: never fill the last slot early with the worst class (87 customers in round 13 of 40,
   27 rounds and 6 two-zone stores still to come). v3: its patience rule (`patient_share`,
   `similar`) was not checked against this case.
4. AUCTION: price the second store by its own class: v3 pays 2 to 3.7 times the rivals' last bid
   for single-zone stores after dear two-zone stores have closed.
5. AUCTION / RUNTIME: count rounds from the world (stores with an owner), not from the events
   seen: after the 69-second outage `rounds_closed` ran six short and blackout's endgame rule
   fired six rounds late; the closing-price memory missed six samples.
6. SUPPLY: 21.64 against 19.88 per unit = 183,000 credits. Offer list +0 to +0.5 at the two
   cheapest suppliers and wait in the queue rather than pay +2; grow contracts to the maximum by
   tick 60 and roll them (cancel one tick before the end). v3: rolls, but pays +1.7 (simulator)
   and bought only 31-64% at the cheapest supplier in the real game 12.
7. SUPPLY: the first ticks: an offer at list price waited 3 ticks and cost 5,602 to cancel; first
   sale at tick 6. And no gap at renewal (ticks 29-30, 53).
8. PRICING: expect the price war of ticks 45-150 (zone averages 27.7 to 29.4 with a profit price
   of 42): the leaders start it. Following AT the average (the plan's ceiling) kept the share
   (259-265 customers) and cost 911 of 2,138 per tick; the leaders went 4-9% under the average
   and grew from 460 to 615 customers. Whether to follow, lead or hold needs the pricing module's
   own test; my rough arithmetic (one rating point is worth about 40 customers in a 667 zone)
   puts the best price at tick 50 near 30, rising to 38 by tick 400, so 27-28 was 2 to 3 too low.
   v3: not checked.
9. PRICING: the end. A ceiling tied to the zone average held Outpost 42 at 31.5 in ticks 301-500
   (Diana 2 next door 36.5, profit price 42.8): roughly 500 a tick lost over the last 100 ticks.
   v3 raises its price at the end in the simulator (40.7-41.2).
10. PRICING / SUPPLY: with cash to spare, full supply from the first ticks pays (2,455 a tick on
    261 customers in ticks 11-30, as much as Diana 1 on 486).

#### 2.8 Runtime defects in the two journals (item 4)

* The one rejected write is the length probe: by design.
* No late tick, no missed tick, no reconnect during PLAYING, in either journal.
* The outage at the auction's start (2.1): the bot recovered alone, but the runtime fills
  `closed_rounds` from events only, so the six rounds it missed are missing from `rounds_closed`
  and `closing_prices` for the rest of the auction (`runtime/state.py`, `observation()`). A gap,
  not a crash. Not fixed. Whether the API can return past rounds was not checked.
* "Second game in progress" in `report.md`: the launcher's placeholder; the process was started
  with `once: false` and kept waiting. Not a defect.
* DEFECT (blackout's journal, not fixed): 52 bids answered HTTP 429 `BID_RATE_LIMITED` and 51
  `BID_TOO_LOW` out of 146. `LiveBot._bid` (`runtime/bot.py` 620-662) decides the amount, then
  sleeps until the bid cooldown ends and sends the amount decided before the sleep; every auction
  event of an open round starts such a task (`bot.py` 528), so several wake together. Journal:
  01:51:47.152 amount 11,662 -> 400 `BID_TOO_LOW`; 01:51:47.153 amount 6,997 -> 429
  `BID_RATE_LIMITED`, both 117 ms. Only strategies that bid before the final call are hit (apex
  sent 2 bids, both accepted). Suggested fix: at most one early bid waiting per bot, and after the
  wait read the round and ask the agent again.

### 3. Simulator findings made before the record arrived (kept; details in `postmortem_wip/NOTES.md`)

* A kept opponent object differs from a fresh one in 22 of 24 later-round games but is not worse
  on average (`arena.apex_series`, seed `postmortem-series`, 6 series x 3 rounds; arena20 round 2
  rank fresh 8.83 / kept 6.17). Output: `postmortem_wip/out/series_gpt62_keep.{log,json}`.
* A kept `gpt62_apex_v2` object stops ordering for good after about 14 games: `_submitted` is
  never reset and `_allow_new_orders` stops at 4,000 (`challengers.py` 340, 408). 15 games on one
  object, arena20, seed `postmortem-kept`: last order at tick 351 of game 14, no order in game 15
  (score 11,897). Fixed for the arena by `c32248c`. RULED OUT for the recorded match (first game
  of that process, 217 orders). Output: `postmortem_wip/out/kept_series_arena20.log`.
* Start-up cash deadlock of the plan itself (simulator): after paying 88% at the auction, queued
  first contracts are cancelled at a 20% loss 3 to 5 times and nothing is ordered for 119 to 446
  ticks (5 collapses in 48 games). The recorded match shows the mild form (5,602 lost at tick 4).
* Runtime audit of what survives a new game: draft in `postmortem_wip/report_audit_static.md`.
  One defect found and fixed (`98a9a6e`, a missed lobby). Risks left: the length probe is one
  request, never retried; the stale-contracts guard tolerates a mirror one tick old.

### 4. Part 2: what `gpt62_apex_v2` does better than `enhanced_v3` (measured)

    PYTHONPATH=src $PY -m arena.apex_trace --b '{"kind":"opponent","name":"gpt62_apex_v2"}' \
        --cells arena20:sunday40:seq,openai2:sunday40:seq --games 12 --seed postmortem-confirm --workers 2 --out <file>.json

Exploration on seed `postmortem-dev` (before the merge), confirmation on `postmortem-confirm`
(after the merge, with the belief-based auction). Outputs: `postmortem_wip/out/trace_dev_*.log`,
`trace_confirm.log`. Confirmation, 12 paired games each, v3 against gpt62:

| | arena20 v3 | arena20 gpt62 | openai2 v3 | openai2 gpt62 |
|---|---|---|---|---|
| rank | 4.33 | 9.08 | 1.33 | 6.83 |
| score | 1,889,720 | 1,496,596 | 2,269,502 | 1,520,148 |
| customers bought | 380.2 | 338.8 | 406.6 | 340.8 |
| paid | 79,382 | 87,449 | 79,123 | 86,904 |
| unit cost delivered | 21.5 | 22.6 | 21.6 | 34.5 (one collapse) |
| list price of what was ordered | 19.0 | 18.2 | 19.0 | 18.1 |
| share bought at the cheapest supplier | 0.659 | 0.936 | 0.670 | 0.972 |
| premium | 1.66 | 2.09 | 1.73 | 2.06 |
| cancellations (queued) | 234.6 (6.6) | 34.3 (34.3) | 241.0 (9.5) | 40.7 (40.7) |
| contract length by units | 42.3 | 22.6 | 42.6 | 21.2 |
| profit per customer-tick: start, growth, middle, end | 4.78, 8.13, 9.60, 10.7 | 1.99, 7.41, 8.66, 9.63 | 4.91, 8.44, 9.70, 10.5 | 1.30, 6.88, 7.99, 8.64 |
| rating gained from price, ticks 151-400 | -0.366 | +0.292 | +0.328 | +0.619 |

gpt62 is not better than v3 on any headline. Confirmed on both seeds as better: it orders 93-97%
of its units at the cheapest supplier (v3 66-67%; list price 0.8-0.9 lower), and in the middle of
the game its price earns rating where v3's loses or earns less (+0.66 +- 0.30 and +0.29 +- 0.20).
It gives both back: premium +0.3 to +0.4, contracts half as long and not rolled, first sale 2 to
3 ticks later. No evidence that its final-bid rule helps: it pays 56 to 69 more per customer. The
customers bought and the price per customer depend on the simulator's auction model.

### 5. Part 3: live validation (script done; runs partly done)

`arena/apex_live.py` plays a series of games on the local Java server with the bot processes left
running and prints counters per game, "worse than game 1" findings, rank and score. Drafts of the
report section (what each column means, commands A-F for the finished bot):
`postmortem_wip/report_part3_static.md`.

| run | what | result |
|---|---|---|
| `smoke1` | 2 kept games x 40 ticks | every counter zero; focus ranks 3 and 6 |
| `postmortem-L1` | apex_predator skeleton, arena20, practice map sequential, 3 kept games, 500 ticks at 500 ms | ranks 1, 3, 4; scores 2,533,993 / 2,227,150 / 1,886,014; game 1: 2 rejected + 3 uncertain writes + 1 late answer on an overloaded machine (41 of 499 server ticks late: game invalid); games 2 and 3: every counter zero; no counter worse in games 2-3 than in game 1 |
| `postmortem-L2` | one game at 2,000 ms ticks | INTERRUPTED by the pause after about 19 minutes; no result |
| L3 (generated map, ZONE_PARALLEL, restart at tick 120), L4 (Default map) | | NOT RUN |

So the baseline asked for ("at least four matches of 500 ticks at a short tick and one at 2,000 ms")
is 3 of 4 short matches and none at 2,000 ms.

### 6. Implemented but never run

* The live before/after test of the missed-lobby fix (`--rounds 2 --keep --lobby-s 0`; "before"
  needs `PYTHONPATH` on a copy of the runtime as of `548c4d6^^`).
* A fault run of `apex_live` (`--stream-lifetime-s 60 --stall-at 95,300`).
* `postmortem_wip/scripts/stale_mirror.py` (double orders when the contracts mirror is one tick old).

### 7. In progress at the pause, and ideas not started

* L2 (above).
* Idea, not started: a "seat replay" on the export: the engine with the real map and owners, the
  19 rivals replayed from `db/contracts.csv` and `db/price_changes.csv`, our seat played by a
  strategy. It would answer "what would v3 / apex_predator have scored with those two shops" and
  give the pricing and supply modules a bench with real rivals. First step: replay all 20 teams
  open-loop and check that the engine reproduces `db/sales.csv`.

### 8. Next steps, in order

1. `PYTHONPATH=src $PY -m pytest tests/unit -q -p no:cacheprovider` and
   `/home/razvan/SpiceRush/spicebot/.venv/bin/ruff check src arena` (after the merge).
2. Item 2: `$PY -I experiments/match_export/apex_shop_ticks.py $G13 "Byte M3 Pro 2"`.
3. Item 3: read the pricing and supply code of `strategy/enhanced_v3.py` against lessons 6 to 9
   (or build the seat replay of section 7).
4. Live runs, one at a time, port 8080 free before each (the script stops its own server):

        PYTHONPATH=src $PY -m arena.apex_live --focus '{"kind":"spicebot","strategy":"apex_predator"}' --field arena20 \
            --format sunday-seq --matches 1 --ticks 500 --tick-ms 2000 --round-s 10 --watch gpt62_apex_v2 --tag postmortem-L2
        ... --format generated-par --matches 1 --ticks 500 --tick-ms 500 --restart-at 120 --tag postmortem-L3
        ... --format default-seq --matches 1 --ticks 500 --tick-ms 500 --tag postmortem-L4

   Run nothing else on the machine meanwhile (L1's first game was spoiled by load).
5. Write the report proper from this section and the drafts; move this section out.
6. Decide with the coordinator: fix the early-bid defect of 2.8 in the runtime or not.

---

Branch `apex-postmortem`. Measured on this machine on 6 December 2026: in the simulator, on the
organizers' Java server started locally on port 8080 (20 bot processes, the real HTTP + SSE
runtime), and from the record of the real match of game 13.

Seeds: everything uses seeds that start with `postmortem-` (the first exploration used
`pm-trace-*` and `pm-two`; those results are not quoted).
