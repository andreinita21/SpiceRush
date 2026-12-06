# Post-mortem of game 13 and live hardening of the runtime

## STATUS (6 December 2026, 08:00 EET; after the checkpoint)

Branch `apex-postmortem`, worktree `/home/razvan/SpiceRush-wt/apex-postmortem`. Merged `apex-predator`
four times: d076ea8 at the start (fast-forward), e5d892e (`enhanced_v4`) at 04:46 (merge 0205d78),
6ae13b7 = f67af0c + the pricing checkpoint at 06:48 (fast-forward), 8d27910 (realfield, simulator only) at
07:10 (merge 5dcb6a7). All clean.

**After the checkpoint (the coordinator's three tasks):**

1. **Smoke test of `apex_predator` at f67af0c** (4.4): sets A (3 games, one process), C (generated map
   ZONE_PARALLEL, killed at tick 120), D (Default map). No exception, no fallback, no rejected action, no
   HTTP 429, no tick unseen, no uncertain write. Not zero: one price that missed its deadline on an
   overloaded server (S-A game 1, marked invalid), two final bids without an answer during the final-call
   burst (a rival's far higher bid had already landed both times; 2 of 50 final bids), and the restart's
   cancellations (task 2). Ranks 3, 1, 3, 2, 12 (one store on the Default map).
2. **Contracts cancelled after a restart** (3.4b): the cause is not the supply module and not a missing
   field. The fresh object has no demand memory, so the warm-up rule of `adaptive.py:880` (order 0.6 of the
   believed demand before the first sale) fires mid-game; the oversupply trim (`baseline.py:301`) then
   cancels contracts down to about 0.55 of the sales, and the object orders them again a tick later. In the
   simulator a restart at tick 100 costs −1.14% of the score (8 games, 7 lower); with the rule made neutral
   after the restart, +0.08% (4 of 8 lower): the rule is the cause. The supply module adds a smaller loss
   (about 19,000 over 8 restarts): it forgets the queued contracts it was keeping on purpose and the
   suppliers where it pays +3. `enhanced_v3` has the same defect. Nothing to fix in the runtime (holding
   the first decision's cancellations only moves them a tick later).
3. **Final live set prepared** (4.5): `arena/apex_final.py`, `--pair-seed` in `apex_live` (same map, same
   rivals' random choices, same settings for every arm). 16 runs, about 2 h; the paired block rehearsed on
   two cells at HEAD (below, 4.5).

Commands run from `spicebot/` with

    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java
    PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
    G13=battles/exports/20261206-015024-game13-practice-base

**Done (committed)**

| commit | what |
|---|---|
| `fd736db` | runtime: early bids one at a time, decided when they leave, never into the final call (3.1) |
| `3669669` | runtime: rounds missed while the stream is down are closed and counted; `api/sse.py`: the stream is back within 0.5 s of the network (3.2) |
| `09409b9` | runtime: no order while the agent cannot see the orders of the previous decision (3.3, found live) |
| `4fc8bc8` | `apex_live --outage`: the focus bot alone loses the server, as in game 13; journal records `rounds_closed` |
| `e3cc279` | runtime: a reconnected stream closes the REST circuit breaker at once (3.2; one public method added to `api/client.py`) |
| `540a366` | runtime: the end of an auction is recognised after rounds were missed (3.2) |
| `a022b4b` | `apex_live`: supply after a restart measured by the median and by deliveries (a one-tick peak flagged V3C2 wrongly) |
| `5edc9ce` | runtime: the first contracts are sized with the cash left after the last round (3.3b, found live) |
| report commits | this file; `postmortem_wip/report_at_pause.md` (the report as it was at the pause), blackout's shop tables, scripts `sweep_final_call.py`, `field_bids.py` |
| `895187f` | `apex_live --pair-seed` (map and every seat's random generator from one seed; one-line hook `map_seed` in `arena/live.py`, `ARENA_RNG_SEED` in `live_runner`); `arena/apex_restart.py` (a restart in the simulator, old and fresh object on the same observation) |
| `4712d40`, `f4f803c` | `arena/apex_final.py`, the final live set (4.5); scripts `pair_check.py`, `restart_ablation.py`, `restart_diff.py`, `restart_share.py` |
| `00443e4`, `27f67ed` | `apex_restart`: exact refund, focus scores, the control; cancellations around the restart in the JSON |
| `ec1b37f` | `smoke_counters.py`: every counter of the focus processes of a live run |
| `06c8c27` .. | report: 3.4b, 4.4, 4.5, this STATUS; study outputs `postmortem_wip/out/restart_*` |

Tests: `tests/unit/test_runtime_hardening.py` (new, 12 tests, virtual time), `test_sse.py` (+1, one
changed), `test_apex_live.py` (+3: the outage relay, the pair seed, the final set's plan). After the
merges of this morning: the runtime and live-harness files plus `test_apex_predator` and
`test_enhanced_v4` pass (129 tests); the whole unit suite on 0930321 has one failure, the known opus one
(`test_opponents_opus.py::...[11-blind-parallel]`); the three strategy failures listed in the next paragraph are
fixed upstream (`postmortem_wip/out/unit_suite_5.log`). The runtime-related test files pass after the second merge
(`test_runtime_hardening`, `test_bot_lifecycle`, `test_state`, `test_sse`, `test_client`, `test_apex_live`,
`test_live_runner`, plus `test_enhanced_v4`, `test_apex_predator`); `ruff check` passes on my files.

The whole unit suite after the first merge (before my changes): 4 failures, one of them the known one.
The other three are strategy tests on the integration branch, not runtime:
`test_apex_parallel.py::test_a_new_first_lot_is_a_new_auction_even_if_nothing_closed_before`,
`test_apex_parallel.py::test_it_bids_once_per_lot_at_the_final_call_and_within_its_means`,
`test_apex_pricing.py::test_with_the_plan_off_every_decision_is_the_one_of_enhanced_v3`
(`postmortem_wip/out/unit_suite_2.log`). The whole suite again at 6c9d51e and on the final runtime (`5edc9ce`
and later): the same four failures and no other (`postmortem_wip/out/unit_suite_3.log`, `unit_suite_4.log`;
30 s stack dumps in them are slow opponent simulations on a loaded machine, not failures).

**Live runs** (local Java server, port 8080, one at a time; outputs `var/arena/apex/live/<tag>/`; runs
are played from a snapshot of a commit, so that a restart in the middle of a game imports a stable tree)

| tag | what | runtime | state |
|---|---|---|---|
| `postmortem-R1-apex-series` | integrated `apex_predator`, practice map SEQUENTIAL, 2 games, one process, 500 ms | d076ea8 | done (3.3, 3.5) |
| `postmortem-R2-apex-restart100` | the same, process killed at tick 100 | 09409b9 | done (3.4) |
| `postmortem-V3A/V3D/V3B`, `-V3C2` | `enhanced_v3` reference set (V3C failed on my snapshot, rerun as V3C2) | 09409b9 | done (4.2) |
| `postmortem-O1/O2` | game-13 outage, new and old runtime | 540a366 / d076ea8 | done (3.2) |
| `postmortem-V4C/V4D/V4A/V4B` | `enhanced_v4`, the same reference set | 540a366 | done (4.2) |
| `postmortem-B1-blackout-new` | `gpt62_blackout_v2` in focus: the 429 burst live, new runtime (old: game 13's journal) | 540a366 | done (3.1) |
| `postmortem-S-A-f67-series`, `-S-C-f67-par-restart120`, `-S-D-f67-default` | smoke test of `apex_predator` at f67af0c | f67af0c | done (4.4) |
| `postmortem-P1-pair-apex`, `-P2-pair-v3` | the pairing check, 60 ticks | f4f803c | done (4.5) |
| `postmortem-F0-rehearsal` | the final set's paired block, cells `seq1` and `par`, three arms | 06c8c27 | done (4.5): all counters zero |

Everything I started is stopped; ports 8080 and 8081 are free.

**Next:** the final live set (4.5) once the newest `apex-predator` is merged: one command, about 2 h.

---

## 1. Game 13: what happened to our two bots

The teams' practice server, "practice base", a map new to everyone (40 stores, 12 zones, 7 suppliers),
20 teams, SEQUENTIAL auction with 10 s rounds, 500 ticks of 2 s. Sources: the journals and `bot.out`
in `battles/20261206-013509-gpt62_apex_v2-Byte_M3_Pro/` and `battles/20261206-014103-gpt62_blackout_v2-Byte_M3_Pro_2/`,
and the server export `$G13`. Scripts: `experiments/match_export/apex_{auction_account,shop_ticks,supply_account}.py`;
their outputs in `postmortem_wip/out/` (`auction_*.txt`, `shops_*.txt`, `supply_g13.txt`).

| | `gpt62_apex_v2` (Byte M3 Pro) | `gpt62_blackout_v2` (Byte M3 Pro 2) | Diana 1 (winner) |
|---|---|---|---|
| final rank, score | 11th, 1,024,010 | 13th, 1,001,544 | 1st, 2,532,588 |
| stores bought | Outpost 42 (167 cust.) 14,310; Outpost 55 (87) 6,826 | Outpost 66 (169) 14,434; Outpost 9 (170) 69,737 | 351 + 169 for 88,039 + 3,752 |
| paid, cash kept | 21,136; 78,864 idle | 84,171; 15,829 | 91,791; 8,209 |
| cost of a delivered unit | 21.64 | 22.71 | 19.88 |

Both of our processes lost the server from 01:50:20 to 01:51:33 (connect errors; the auction began at
01:50:24) and saw neither the start of the auction nor rounds 1 to 6. Rivals bid in those rounds, so
the fault was on our side of the network. A replay of the auction with full sight says the outage did
not decide either result (1.1, 1.2); what it did to the runtime is in 3.2.

### 1.1 `gpt62_apex_v2`: an auction that bought savings

The plan's own arithmetic, rebuilt round by round from what the bot saw (it reproduces the two real
bids within 1.2%):

| rounds | what the plan said |
|---|---|
| 1-6 | not seen (outage) |
| 7, 8, 11 | store worth less than 0.65 x the 75th percentile of the stores still to come: pass |
| 9, 10 | two-zone stores (348, 351 customers) worth it, but the first-store cap is 72% of the cash (72,000) and the visible bid was already 91,358 and 88,039: no bid |
| 12 | Outpost 42 (167): final bid = max(visible + 5% of cap, 1.18 x the median closing ratio x value) = 14,310, won |
| 13 | second store: floor 0.40 x P75, Outpost 55 (87 customers) at 0.49: 6,826, won |
| 14-40 | two stores owned: done, with 78,864 in hand; it watched 281 to 346-customer stores go for 65,000 to 88,088 and a 333-customer one for 21,542 in the last round |

Three reasons, one per rule: the first-store cap (72%) was below what every two-zone store cost here
(76,000 to 91,358); the second slot went in round 13 of 40 to the worst class of store; and with two
slots the cash saved could not be spent. With full sight (`experiments/auction_replay.py`) the plan buys
274 customers for 77,210: no better.

The shops, both together (`apex_shop_ticks.py $G13 "Byte M3 Pro"`):

| ticks | customers | price | zone avg | units/tick | unit cost | profit/tick |
|---|---|---|---|---|---|---|
| 11-20 | 260.9 | 35.73 | 33.30 | 174.0 | 21.04 | 2,568 |
| 31-40 | 264.0 | 33.59 | 32.22 | 188.8 | 22.27 | 2,042 |
| 51-60 | 262.4 | 29.44 | 29.46 | 209.2 | 21.85 | 1,546 |
| 91-120 | 263.3 | 27.70 | 28.10 | 224.7 | 22.08 | 1,244 |
| 151-300 | 265.5 | 29.30 | 28.79 | 216.9 | 21.68 | 1,646 |
| 301-500 | 280.0 | 32.75 | 31.99 | 203.5 | 21.33 | 2,290 |

The "failure after tick 90" the team saw is the score rank: first at tick 60 on its unspent cash, then
overtaken as the leaders' 450-615 customers paid off. The profit per tick fell from 2,138 (ticks 31-40)
to 1,262 (91-120): the price 104% of the fall, the unit cost -5%, lost share 1%. The plan caps its price
at the zone average below rating 3.5, and the zone averages fell from 33 to 28 because the leaders
(Diana 2, Bot 1, Echipa 13) cut to 27-31 and Bot 6 sold at 26.0 all game. The leaders sold at the same
prices then (Diana 1: 4 to 9% under its zone averages in ticks 61-300); they differed in having twice
the customers, a unit 1.8 cheaper, and a price of 36-38 in the last 200 ticks where ours stayed at 31.5.

Supply: 21.64 a delivered unit against Diana 1's 19.88 = 1.76 on 103,973 units = 183,000 (18% of its
final score): an offer of list + 1.8 to 2.2 on 24-tick contracts never rolled, where the leaders paid
list + 0.1 to 0.4 on contracts grown to 42-50 ticks and rolled (cancelled one tick before the end).

### 1.2 `gpt62_blackout_v2`: never near a two-zone store, then the full cap on a one-zone store

(`apex_auction_account.py $G13 "Byte M3 Pro 2" gpt62_blackout_v2 <journal> 6`; the rebuilt final bids
match the real ones: 56,800 and 69,737 exactly, 14,305 for 14,434.)

* First-store cap 60,000. It bid in the open on every two-zone store, in 1.5% steps, up to 46,244 to
  54,392, and its final call was the visible bid + 3% of the cap (47,361 to 56,800). Those stores closed
  at 76,000 to 91,358: it could never win one.
* Round 29: Outpost 66 (169 customers) for 14,434. Then its rule "one store and at most 35% of the lots
  left: bid the whole cap" fired in round 33 instead of 27, because its count of closed rounds was six
  short after the outage (3.2): 69,742 on Outpost 60 (lost by 258), then 69,737 for Outpost 9 (170
  customers, one zone) in round 34. Stores of that class went for 22,500 and 21,542 in rounds 38-39,
  and the two-zone Outpost 68 (333) for 21,542 in round 40.
* Result: 338 customers for 84,171, 249 a customer (gpt62_apex_v2 83, Diana 1 177).

The shops, both together (`apex_shop_ticks.py $G13 "Byte M3 Pro 2"`, full tables in
`postmortem_wip/out/shops_blackout.txt`):

| ticks | customers | price | zone avg | vs avg | units/tick | unit cost | margin | profit/tick |
|---|---|---|---|---|---|---|---|---|
| 2-10 | 340.7 | 39.19 | 35.45 | +10.5% | 65.7 | 25.87 | 13.32 | 866 |
| 11-20 | 341.2 | 32.81 | 31.55 | +4.0% | 183.3 | 26.21 | 6.60 | 1,181 |
| 21-30 | 343.9 | 30.65 | 31.57 | -2.9% | 228.8 | 27.07 | 3.58 | 791 |
| 31-40 | 345.2 | 30.15 | 31.76 | -5.1% | 234.7 | 27.66 | 2.49 | 513 |
| 41-60 | 344.5 | 28.33 | 29.04 | -2.5% | 259.8 | 25.85 | 2.48 | 642 |
| 61-90 | 345.7 | 27.00 | 28.15 | -4.1% | 300.3 | 24.75 | 2.25 | 676 |
| 91-120 | 350.1 | 27.38 | 27.87 | -1.8% | 301.9 | 23.25 | 4.13 | 1,224 |
| 121-150 | 351.3 | 26.91 | 27.50 | -2.1% | 306.6 | 22.09 | 4.83 | 1,485 |
| 151-200 | 354.3 | 26.76 | 27.18 | -1.5% | 310.5 | 22.10 | 4.67 | 1,418 |
| 201-300 | 358.6 | 27.80 | 28.16 | -1.3% | 305.4 | 22.17 | 5.63 | 1,709 |
| 301-400 | 364.3 | 31.19 | 31.00 | +0.6% | 280.7 | 21.98 | 9.21 | 2,582 |
| 401-500 | 365.0 | 36.74 | 34.49 | +6.5% | 229.2 | 21.90 | 14.84 | 3,370 |

(41-60, 61-90 and 91-120 are means of the script's ten-tick rows; profit per tick is the cash view:
revenue less the cost of the units delivered.) Service was 100% throughout; ratings
3.00 to 3.29 by tick 120, 4.53 at the end.

Reading: blackout's problem in the shop was the unit cost, not the price. Its price followed its
plan, 0.92 x the zone average until tick 120 and then at most the average until rating 4.2, in zones
whose average Bot 6 (26.0) and Stefan 2 held at 27-28. With 5-tick contracts until tick 60 (5 paid, 4
delivered) a unit cost 25.6 to 27.7, so on 300 units a tick it kept 2.2 to 3.6 a unit: 513 to 791 a tick in
ticks 21-90, a third of what `gpt62_apex_v2` made on fewer customers. Its profit per tick then rose
(counted as units sold x margin, 585 in 31-40 to 1,247 in 91-120: unit cost +1,332, price -660) as the
contracts grew to 13 and then 36 ticks; the whole game cost 22.71 a unit, +2.83 over Diana 1 on 136,919
units = 387,000, which is a third of its final score.

### 1.3 Would `enhanced_v3` have done the same? (auction: yes in part; shop: not checked)

`experiments/auction_replay.py --export $G13` with the seat played by other strategies (the rivals'
recorded bids; a model, see `docs/SIMULATION.md`):

| seat | strategy | paid | customers | bought |
|---|---|---|---|---|
| Byte M3 Pro | gpt62_apex_v2 (real) | 21,136 | 254 | Outpost 42, 55 |
| Byte M3 Pro | enhanced_v3 (= apex skeleton at the pause) | 80,753 | 342 at the real occupancy | Outpost 63 (27,765, round 17), 66 (52,988, round 29) |
| Byte M3 Pro 2 | gpt62_blackout_v2 (real) | 84,171 | 338 | Outpost 66, 9 |
| Byte M3 Pro 2 | enhanced_v3 | 87,376 | 434 (replay's count) | Outpost 63, 48 (59,611, two zones) |
| all 20 seats in turn | enhanced_v3 | 82,946 | 411.6 | |
| all 20 seats in turn | gpt62_apex_v2 | 76,988 | 276.4 | |

`enhanced_v3` spends the budget and buys a third more customers, but makes two mistakes of the same
family: no two-zone store in rounds 2-28 (its ceiling with two slots free is `split_high` 0.70 of
spendable cash, about 65,000, under the 76,000-91,358 they went for), and it pays 2 to 3.7 times the
rivals' last bids for one-zone stores (its price to beat is 1.1 x the dearest recent closing, and the
recent closings were the two-zone stores). The integrated `apex_predator` was not replayed here.
Pricing and supply of v3 against these zones: not checked (in the simulator v3 pays 21.5-21.6 a unit
and raises its price at the end to 0.99 of its rivals').

## 2. Lessons for `apex_predator` (each with its number and its module)

1. **Auction: buy customers, not savings.** 254 customers for 21,136 with 78,864 idle, against
   444-520 customers for 88-92% of the cash for the top four. A starting customer earned 3,721 (us)
   to 4,852 (Diana 1) over the game; a two-zone store at 88,000 costs about 250 a customer. Cash kept
   counts at face value only. (auction)
2. **Auction: the first-slot ceiling must reach about 90% of the cash for a two-zone store** when cheap
   stores are plentiful for the second slot (13 of 40 stores closed under 7,000 here; 4 got no bid).
   gpt62: 72%; blackout: 60%; v3: 70% with two slots free. All three missed every two-zone store. (auction)
3. **Auction: never fill the last slot early with the worst class**: 87 customers in round 13 of 40,
   with 27 rounds and six two-zone stores still to come. (auction)
4. **Auction: price the second store by its own class**: v3 pays 2-3.7x the rivals' last bid for
   one-zone stores after dear two-zone stores have closed; the leaders paid 492 to 3,777. (auction)
5. **Auction / runtime: count rounds from the world, not from the frames received.** After the
   outage blackout's count of closed rounds was six short and its endgame rule fired six rounds late
   (69,737 for a store of the class that went for 21,542-22,500 five rounds later). Fixed in the
   runtime for every strategy (3.2). (runtime; auction, parallel)
6. **Supply: offer list + 0 to 0.5 at the cheapest suppliers, grow contracts to the limit, roll them.**
   21.64 (gpt62) and 22.71 (blackout) against 19.88 a unit = 183,000 and 387,000 credits. Short
   contracts are dear: 5 paid for 4 delivered put blackout's unit at 25.6-27.7 until tick 60. (supply)
7. **Supply: the first ticks.** gpt62's first orders at list price waited 3 ticks in the queue and cost
   5,602 to cancel; first sale at tick 6 (leaders: tick 2); a gap at the first renewal (ticks 29-30). (supply)
8. **Pricing: expect the price war of ticks 45-150 and do not follow it below the zone average with a
   dear unit.** Zone averages fell to 27.7-29.4 (leaders 4-9% under them, to buy rating). gpt62 followed
   at the average and kept its share (259-265 customers); blackout sat 1-5% under it with a 26-27 unit and
   earned 2-4 a unit. Whether to follow, lead or hold needs the pricing module's own test. (pricing)
9. **Pricing: the end.** A ceiling tied to the zone average held Outpost 42 at 31.5 in ticks 301-500 next
   to Diana 2 at 36.5 (profit price 42.8): about 500 a tick over the last 100 ticks. (pricing)
10. **Runtime: the network fails.** Both bots lost rounds 1-6 to a 73 s outage; with the runtime of the
    time the stream would have come back up to 15 s after the network did (3.2). (runtime)

## 3. Runtime: what a real match can cost, and what was fixed

Every item has unit tests (`tests/unit/test_runtime_hardening.py`, virtual time: tasks interleave as on
a real event loop, and the server fake applies the server's own bid cooldown, `AuctionBidFilter`,
and bid rules, `AuctionService.placeBid`).

### 3.1 HTTP 429 burst (fixed, `fd736db`)

**What happened.** In blackout's journal 52 of 146 bids met HTTP 429 and 51 were `BID_TOO_LOW`. Every
auction event of an open round started a task that asked the agent, slept out the bid cooldown, and
sent the amount decided before the sleep; the requests of one cooldown woke together, one was admitted,
the others met 429 or were already below the new high bid. The check "an early bid must not block the
final call" was made before the sleep, so a woken bid could start a cooldown that ran past the deadline.

**Can it cost a final call? Yes**, for any strategy that bids before the final call (adaptive's
"at the top" bids and safety-net bids in ZONE_PARALLEL, blackout's open bidding). In game 13 none was
lost: blackout's 4 final bids were accepted, but round 311's left 0.72 s after an admitted early bid
with a cooldown of 0.5 s. In the virtual-time sweep (`postmortem_wip/scripts/sweep_final_call.py`: 100
contested 10 s rounds, a rival raising every 0.05 to 0.77 s, 20 to 100 ms each way, a strategy that
wants to lead early and bids 5,000 more at the final call):

| runtime | final calls lost | HTTP 429 | bids sent |
|---|---|---|---|
| before (`d076ea8`) | 28 of 100 (all skipped: the cooldown ran past the deadline) | 2,013 | 3,466 |
| after (`fd736db`) | 0 of 100 | 0 | 1,453 |

Live, the arena20 field does not exercise it: every seat runs our runtime in its own process, and over
all 20 seats (`postmortem_wip/scripts/field_bids.py`) the predecessor's L1 (3 games, old runtime) had
411 bid requests and 0 HTTP 429, R1 and R2 (3 games, new runtime) 487 and 0: nobody in that field bids
before the final call. The live check is `gpt62_blackout_v2` itself in the focus seat (B1: practice map,
6 s rounds, 30 ticks, new runtime `540a366`): 76 bid requests, 75 accepted, 1 `BID_TOO_LOW`, 0 HTTP 429,
never two requests closer than 0.509 s (cooldown 0.5 s), its one final bid accepted, two stores. The same
bot on the old runtime in game 13 (10 s rounds): 146 bids, 52 HTTP 429, 51 `BID_TOO_LOW`. Not a paired
comparison (other rounds, field and server), but the burst is gone.

**Fix.** One worker sends early bids, one at a time: it waits until a bid can be admitted, then asks the
agent with the state of that moment and makes the final-call check then. A bid still unanswered counts
as a running cooldown from the moment it left (two bids never travel together). Tests: no 429 and gaps
of at least the cooldown between bids at four rival cadences; every early bid above the high bid when
it left; an unanswered bid holds back the next one.

### 3.2 Connection loss (fixed, `3669669`)

**What the runtime did** (game 13, `bot.out` lines 26-34, and the code):

* The stream noticed the dead connection after 40 s of silence (`stale_after_s`), then retried with an
  exponential backoff capped at 15 s and our own open budget (6 a minute, burst 4): after four connect
  errors it waited 12.3, 11.9, 8.5, 7.3 s between tries. The network came back somewhere between
  01:51:21.8 (last connect error of a REST call) and 01:51:33.7 (stream connected): up to 12 s, more
  than one round of 10 s, lost to our own throttle. A connect error never reaches the server, so it costs
  nothing of the server's open budget (12 a minute).
* Without the stream the bot cannot bid at all: no REST endpoint lists auction rounds (checked in the
  server: `GameController`, `AuctionController`); the open round comes only with the stream's
  snapshot on connect (`SnapshotService`). A final call during an outage is lost; nothing can recover it.
* After the reconnect the open round arrives with the snapshot and is played normally: its deadline
  comes from the clock estimate (every HTTP `Date` header feeds it), and taking the round's first frame
  as its opening only adds a loose upper bound to that estimate (harmless).
* **Defect 1: a round that closed while the stream was down stayed open in the bot's state** for the rest
  of the auction (`open_rounds` was pruned only by CLOSED frames). In a SEQUENTIAL auction the strategies
  then see two open rounds: adaptive's and the parallel module's rules for parallel lots apply ("one bid
  fits before the deadline: it goes to the first choice"), and every early bid is held back by the dead
  round's deadline. Game 13 did not trigger it (the outage began before the first round).
* **Defect 2: the count of closed rounds counted CLOSED frames only.** After game 13's outage it was six
  short for the whole auction. Adaptive's first-store protection counts the rounds to come as
  `stores - rounds_closed - open` (`_last_rounds`, `_first_store_at_risk`, `_chances`), so a bot without a
  store would have turned urgent six rounds late, possibly after the last round: the way a lost
  connection could cost the first store. Blackout's own counter showed the effect (1.2).

**Fixes.**
* State (`runtime/state.py`): the server closes every open round before it opens the next, so a round
  whose end is not later than the start of a newly opened round is closed (moved to `missed_rounds`).
  Round ids of a game are created together and opened in id order, so skipped ids are counted: below the
  open round in a sequential auction, below a round known closed in a parallel one (there a lower id may
  be a round of the open lot whose frame has not arrived: counted one lot late, never too many). Stores
  with an owner bound the count from below; the count never decreases within a game (strategies read a
  drop as a new auction). No closing price is invented for missed rounds.
* Runtime (`runtime/bot.py`): when the first round frame of a game arrives after a reconnect, the rounds
  before it are estimated from the time since the lobby was last seen, rounded down with the bare round
  duration as the step, so it can only err towards more rounds closed (earlier urgency, never later).
  With game 13's times it gives 6, the true number.
* Stream (`api/sse.py`, outside my package; the smallest change that does it): an open that never reached
  the server (`ConnectError`, `ConnectTimeout`) takes no token of our open budget and is retried every
  0.5 s. Opens that reach the server (any HTTP answer) are budgeted and backed off as before.
* **Defect 3 (fixed, `e3cc279`): the REST circuit breaker outlived the outage.** Every failed attempt counts,
  so it is open when the network returns and stays open up to `breaker.open_s` (3 s), then admits one
  probe at a time: a final bid due in that window was refused locally ("circuit breaker is open"). A stream
  that connects has reached the server, so the runtime now closes the breaker at once
  (`ApiClient.note_server_reachable`, a one-line public method in `api/client.py`).
* **Defect 4 (fixed, `540a366`): the end of the auction was not recognised after missed rounds**
  (`auction_complete` counted the stores of the CLOSED frames received), so PLAYING was found by the 2 s
  poll, possibly after the first tick, too late to sign the first contracts before it.
* Tests: a round closed unseen leaves `open_rounds` and is counted, SEQUENTIAL; lots closing in any order
  in ZONE_PARALLEL, counted once, a missed lot counted; the count never falls and sold stores bound it;
  game 13's times give 6 rounds missed before the first one seen; an auction seen from its start gives 0;
  45 connect failures are retried at 0.5 s and leave the open budget whole; a reconnected stream lets the
  final bid of a round ending 1 s later through (before: not sent); the end of an auction is recognised
  after rounds were missed.
* Live, the game-13 outage replayed (`apex_live --outage a10:60`: the focus bot alone cut off for 60 s from
  10 s into the auction; practice map SEQUENTIAL, 4 s rounds, 100 ticks of 500 ms; integrated
  `apex_predator`; the whole field on the runtime named; `postmortem_wip/scripts/outage_account.py`). Two
  different games, so the scores are not a paired comparison; the mechanism is visible in both:

| | O1, new runtime (`540a366`) | O2, old runtime (`d076ea8`) |
|---|---|---|
| stream silent noticed | +38.2 s after the cut | +38.3 s |
| stream back after the link | 0.18 s | 8.0 s |
| rounds missed | 13 | 15 |
| round open at the cut, never seen closing | round 3 | round 3 |
| first frame after: rounds closed / open in the bot's state | 16 / 1 (exact) | (field not in the old journal) |
| bids after the outage | rounds 17, 18 at once, then 30, 32, 33, 35: 6 finals, 6 accepted | none on rounds 19-28, then 29, 31, 36-40: 7 finals, 3 accepted |
| count of closed rounds against the truth after the outage | exact on every frame, 40 of 40 at the end | |
| result | rank 2, 2 stores, every counter zero | rank 9, 1 store, 1 final bid lost in the cut (round 3, ReadTimeout) |

  What is certain: the old runtime kept the dead round 3 "open" beside the real one for the rest of the
  auction (no CLOSED frame for it in its journal; `open_rounds` was pruned by nothing else), the new one
  dropped it at the first frame after the reconnect and counted every closed round exactly. What is not
  shown: that the ghost changed a bid in O2. The bot placed no bid on rounds 19-28 there, but it also
  skips long stretches without any outage (R2: no bid on rounds 13-33), so that silence proves nothing by
  itself. The rejoin time (8.0 s against 0.18 s, two rounds of 4 s) is the measured gain.

### 3.3 Overlapping decisions ordered twice (found live in R1, fixed, `09409b9`)

R1 game 1 (integrated `apex_predator`, 500 ms ticks): the orders of tick 0 (sent when PLAYING began,
from a background task) took 425 ms on a loaded server; the decision of tick 1 ran meanwhile, its state
showed none of them (no contracts event did yet), and it sent the same three orders again: one was
accepted twice (Outpost 52, 11 units for 6 ticks), two were refused for want of cash ("Insufficient
balance: need 4902", "need 2850"). These are R1's two rejected actions. Now, while an order is unanswered,
or until the contracts event of the tick after the one in which an order was accepted has arrived, a
decision sends its prices and withholds orders and cancellations (what the runtime already did for a
stale contracts mirror). In the steady state nothing changes: the next decision normally follows the
next contracts event. Test: tick 0's order in flight during tick 1's decision is sent once; the next one
goes out at tick 2.

### 3.3b The first contracts sized with the cash from before the last payment (found live in V4D, fixed, `5edc9ce`)

V4D (`enhanced_v4`, Default map, 24 rounds): the bot won the last round (55,155). The server closes the
last round and starts PLAYING at the same poll; the bot found PLAYING by its state poll before it had
handled that round's CLOSED frame, and `_begin_playing` sent the tick-0 orders sized with the cash from
before the payment: all three refused ("Insufficient balance: need 16,796 / 9,384 / 12,240"; the bot had
2,653 at tick 1). Its first contracts were signed a tick later. Any strategy that wins the last round can
meet this. The balance is now read (`GET /teams/me`) before the tick-0 decision. Test: the cash held before
the last payment would have paid for an order, the server's balance does not: the order is not sent.

### 3.4 Restart in the middle of a game (live: R2)

What the runtime does (code): a process that starts after the lobby (`_saw_pre_playing` false) does not
act at tick 0, reads the world, its stores and their prices over REST, gets contracts with the stream's
snapshot, and withholds orders and cancellations until a contracts event has arrived. The strategy object
is new: whatever it learned during the game starts again from the observation.

Live, `postmortem-R2-apex-restart100` (integrated `apex_predator`, practice map SEQUENTIAL, 500 ms ticks,
the process killed with SIGKILL at tick 100 and started again 3 s later): every counter zero (no
rejected action, no exception, no fallback, no 429), back at tick 109 (9 ticks of 500 ms missed: 3 s down,
1.5 s to start and read the world). The harness's measure, compared with the same measure at the same
ticks in R1's two uninterrupted games:

| game | contracted units, ticks back+3..back+30, median / before | delivered, same ticks / the 28 before the kill | profit per tick, 40 ticks before the kill then back+10..back+50 | ratio |
|---|---|---|---|---|
| R2, `apex_predator`, restarted at 100 (back 109) | 0.97 | 0.87 | 1,072 then 1,410 | 1.32 |
| V3C2, `enhanced_v3`, ZONE_PARALLEL, restarted at 120 (back 129) | 1.06 | 0.93 | 8,137 then 6,612 | 0.81 |
| V4C, `enhanced_v4`, ZONE_PARALLEL, restarted at 120 (back 129) | 1.01 | 0.93 | 3,170 then 3,901 | 1.23 |
| R1 game 1, `apex_predator`, uninterrupted (same ticks as R2) | 0.92 | 0.95 | 3,258 then 3,221 | 0.99 |
| R1 game 2, uninterrupted | 0.86 | 0.95 | 3,342 then 3,593 | 1.08 |

(The harness first measured supply by the maximum and flagged V3C2 as "1.44x, ordered twice": one tick of
re-orders waiting in the queue, 597 between 444 and 444, with deliveries equal to sales, 16,123 against
16,207 over ticks 130-170, nothing wasted. Corrected in `a022b4b`.) Neither bot ordered twice. Both fresh
objects re-planned their supply at once: `enhanced_v3` cancelled 4 of its 12 contracts at tick 129 and
re-ordered over ticks 130-140, and its shelf fell from 319 to 42 by tick 135 without a lost sale; its
profit per tick after the restart was 0.81 of before (one game; the uninterrupted games range 0.99-1.08).

What the new process did in its first ticks (its journal and the server's log): at tick 109 it cancelled 5 of
its 9 live contracts and set its price to 40 (32 before the kill); at tick 110 it set 33 and ordered 37 units
a tick for 50 ticks (35,150), 8 more at tick 111; prices 32-35 afterwards, as before the kill. Two of the
cancellations (contracts 1041 and 1042, signed at tick 60 for 50 ticks) are the normal roll one tick before
the end. The other three (1417, 1486, 1489, signed at ticks 91 and 96, 22 units a tick) were 13 to 18 ticks
old: the new object re-planned the supply it found, at a cost of 20% of what was left of them (about 3,000
to 4,300 depending on whether they were queued or active; the server's log does not say). The price of 40
cost one tick of sales (74 sold instead of 101). The shelf never ran short (stock 346, 273, 221 at ticks
109, 112, 150). Verdict: it continues sensibly; the restart costs about 9 ticks of decisions (prices and
contracts persist meanwhile) and a few thousand credits of re-planning.

This game is a poor reference for anything else: the bot won one store only (rank 16, 716,777), unrelated to
the restart at tick 100. In a field that bids at the final call, 5 of its 8 final bids met `BID_TOO_LOW` (a
rival's higher bid landed first; the bot saw a high bid of 0 each time) and two more were outbid; it won
round 12 (22,894). For the auction module, not the runtime.

### 3.4b Why the restarted bot cancels young contracts (cause found; for the supply and pricing modules)

**Cause.** Not the runtime, and not a missing field: the fresh object sees every contract with the same
fields as the continuing one (`startTick`, `endTick`, `durationTicks`, `status` from the stream, mapped
one to one into `ContractInfo`; the age is `tick - (end_tick - duration)`). What it lacks is the
pricing layer's memory of sales, and without it the warm-up rule for the first supply of a game fires
again in the middle of the game. The chain, in the code at f67af0c:

1. A fresh object has `_demand = None` and `_memo = {}` (`adaptive.py:166-167`). At its first decision
   `_learn_demand` builds a `DemandEstimator` with no observation: there is no memo of the previous tick
   to read the sales against.
2. `baseline.actions` sizes each store's demand with `self._price_plan(obs, store_id, pools, None, unit_cost)`.
   In `AdaptiveAgent._price_plan` (`adaptive.py:880`), `stock is None and self._demand.observations == 0`
   means "nothing has been sold yet": the demand is cut to `initial_supply_share` = 0.6 of the belief
   (`config/defaults.toml:277`). The rule is meant for tick 0.
3. With demand at 0.6 of what the running contracts were sized for, the pipeline exceeds it by about
   two thirds, more than `oversupply_tolerance` (0.30), while the shelf holds more than `buffer_ticks`
   (1) of sales: `too_much` holds, and the trim loop (`baseline.py:288-301`) cancels contracts, the
   smallest and the queued ones first, down to `demand × (1 − reorder_tolerance)`, about 0.55 of the real
   sales. Every extra cancellation in the study below comes from this one line (`baseline.py:301`).
4. The estimator is not identified, so `_exploring()` is true and `_probe` moves the price: 32 → 40 in
   R2, store 81 to 43 in S-C, 33 → 41 in the simulator; that costs a tick of sales.
5. One tick later the memo of the first decision gives the estimator one point, the 0.6 rule no longer
   applies, and the object orders again what it has just cancelled: R2 cancelled 3 young contracts
   (22 units a tick) at tick 109 and ordered 37 + 8 units at ticks 110-111; S-C (f67af0c) cancelled 13
   contracts at tick 130 (aged 15 to 48 ticks, 92 units a tick) and placed 7 orders for 149 units a tick
   at tick 131.

**Evidence** (simulator, `arena/apex_restart.py`: at tick 100 the focus seat is asked by the object that
played so far and by a fresh one on the same observation; every cancellation is traced to the strategy
line that made it). First the ablation, 3 games, practice map SEQUENTIAL, a fresh object given back one
piece of the old object's memory at a time (`postmortem_wip/scripts/restart_ablation.py`; the attributes
that differ between the two objects at the restart: `restart_diff.py`):

| memory given back to the fresh object | cancellations at the restart tick, 3 games |
|---|---|
| nothing (a real restart) | 57 |
| `_demand` (the estimator) | 4 |
| `_memo` (last tick's price and stock: gives the estimator its first point) | 4 |
| `_rival_price` | 57 |
| the supply module's memory (`_supply_*`, `_queue_lost`) | 46 |
| everything that differs | 4 |
| (the continuing object itself) | 4 |

The 4 that remain are `_retire` (`baseline.py:255`, the supply module's roll at the end of a contract),
made by the continuing object too.

Then the full study: 8 games (4 on the practice map SEQUENTIAL, 4 on generated maps ZONE_PARALLEL), seeds
`postmortem-restart/<cell>/g<i>`, restart at tick 100; the cost of a cancellation is what the refund keeps
back, 20% of the ticks left counted from activation (`GAME_RULES.md`, cancellation)
(`postmortem_wip/out/restart_apex2.txt`, `.json`; `restart_v3.txt`; `restart_apex_hold.txt`):

| | cancellations | of which the trim (`baseline.py:301`) | units a tick | median age | cost, 8 games |
|---|---|---|---|---|---|
| `apex_predator`, the continuing object at tick 100 | 8 | 1 | 104 | 24 | 1,994 |
| `apex_predator`, the fresh object at tick 100 | 119 | 112 (13 of them queued) | 1,075 | 19 | 94,662 |
| `apex_predator`, ticks 90-99 (the old object, for scale) | 93 | 6 | | 49 (85 are the roll, 1 tick left) | 13,090 |
| `apex_predator`, ticks 101-110 (the fresh object) | 34 | 7 | | | 34,741 |
| `enhanced_v3`, the fresh object at tick 100 | 75 | 69 | | | 90,501 |
| `apex_predator`, cancellations of the first decision held back by the runtime: ticks 101-110 | 122 | 82 | | | 83,283 (*) |

(*) This run counted an active contract's ticks left from the signing, not from activation (a first version
of the tool): compare it with the same count without the hold, 88,794 at tick 100 + 30,467 after.

So a restart at tick 100 costs `apex_predator` about 12,000 credits of refunds at its first tick and
about 2,700 more over the next ten than the old object would have spent (34,741 against 13,090 for 8
games); `enhanced_v3` the same (the code is shared). In every game the fresh object also moved one store's
price to 40-43 from 29-36 (the probe of step 4).

**What a restart costs in score** (the same 8 games played again without a restart,
`restart_apex_control.txt`; the simulator is deterministic, so the games are identical up to tick 100):
the restarted bot ends 24,383 lower on average (−1.14%), lower in 7 of 8 games (+872 to −66,361). The
refunds above account for about 14,500 of it; the rest follows from the same trim: supply re-bought, some
of it at list price behind rivals that pay more, and a shelf run lower while the estimate settles.

**The causality check** (`postmortem_wip/scripts/restart_share.py`, `restart_apex_share1.txt`): the same 8
restarts with `initial_supply_share` = 1 in the fresh object only (the warm-up rule made neutral after the
restart, untouched at tick 0). Cancellations at the restart tick fall from 119 to 45 (refunds 94,662 to
32,298), those of the next ten ticks from 34,741 to 20,542, and the score is the control's: +1,848 on
average (+0.08%), lower in 4 of 8 games (−14,227 to +19,283), against −24,383 (−1.14%, 7 of 8) with the
rule. The probe price still happens, and costs nothing measurable here. The warm-up rule is the cause.

What the ten ticks after the restart add, and where the supply module's own memory matters
(`postmortem_wip/out/restart_supply.txt`):

* 9 queued contracts cancelled for queue patience (cost 18,830 of the 34,741), all at suppliers 2 and 3
  (the cheap, contested ones). Two kinds. (a) 4 contracts the old object was keeping in the queue on
  purpose (aged 12 to 21 ticks, at supplier 2 of the practice map): every queued contract it held at the
  restart was in `_supply_waiting`, most of them standing requests in `_supply_standing`, and their
  base queue clocks (`_queued_since`) were reset every tick so that the base's `queue_patience_ticks` (2)
  never ran out. The fresh object has neither set; its clock starts at the first sight, and two ticks
  later it cancels them. (b) 5 of its own new orders
  (aged 3 to 7 ticks), at list price (18-19) at the suppliers where the old object had learned to offer +3
  (`SupplyKnowledge.premium`; also `full_since`, `lost`, `_queue_lost`, all empty in the fresh object):
  supplier 2 on the practice map, supplier 3 on generated map g1. They lost the queue and were given up.
  This is the part the supply module can repair from what it finds: a queued contract found at the
  first decision, with its age, says that its supplier was full and that it was meant to wait.
* 7 trims of contracts 5 ticks old (10,882): the fresh object re-orders at tick 101 and trims again while
  its demand estimate settles after the probe.
* Holding the first decision's cancellations in the runtime does not help: the trim fires at the next
  tick instead (82 trims in ticks 101-110; 83,283 against 88,794 + 30,467 without the hold, same count).
  The cause is in the strategy, so is the fix; nothing in the runtime changes.

**What I suggest to the supply and pricing agents** (strategy code; I changed nothing there):

* **Pricing / adaptive layer (the cause, about all of the score lost):** the "nothing sold yet" test of
  `AdaptiveAgent._price_plan` (`adaptive.py:880`) should ask the game, not the object's memory: apply
  `initial_supply_share` only while no contract of that store has delivered yet (no active contract for the
  store, or `obs.tick` before the first delivery), not whenever the estimator is empty. The causality check
  above measures nearly this change (there the warm-up rule is off for the whole life of an object started
  mid-game). `adaptive.py` is shared by `enhanced_v3`, `enhanced_v4` and the apex
  bot, so an override in the apex pricing module is the way if `adaptive.py` stays frozen.
* **Supply module (smaller, about 19,000 over 8 restarts):** at the first decision of a fresh object,
  rebuild from the contracts it finds what it can: a queued contract and its age say that the supplier was
  full and that the contract was meant to wait (`_supply_standing`, `_supply_waiting`, `full_since`),
  so the base's patience should not start running on it at the first sight. The age is in the
  observation: `tick - (end_tick - duration)`.
* The probe price at the first decision (one store at 40-43 for a tick) cost nothing measurable once the
  warm-up rule was neutral; leave it.
* The runtime could instead save the strategy object (a pickle per tick, reloaded by a process that
  starts in the same game) and carry over everything, the rival model and the auction memory included. A
  larger change, with a risk of loading an object from another version of the code; not done, and I do
  not recommend it for the contest: a restart is rare, and with the warm-up fix it costs nothing measurable.

### 3.5 Same object for a second game (live: R1)

R1, 2 games with one process (`--rounds 2 --keep`): game 2 started with its lobby seen, every counter zero,
rank 3, score 2,065,263 (game 1: rank 6, 1,652,989, with the two rejected orders of 3.3 and one uncertain
write); no counter worse in game 2 than in game 1. Game 2's first contracts were 23 ticks long where game
1's were 6, with similar cash after the auction (10,792 and 12,906 at tick 1) and other stores.

Is that the agent object kept from game 1? The runtime keeps only its configured beliefs between games
(constants; it has no estimator). In the simulator a kept `apex_predator` object plays exactly like a
fresh one (`arena.apex_series --a APEX --b APEX --keep b --series 3 --rounds 2 --seed postmortem-series2`,
`postmortem_wip/out/series_apex_keep.log`): practice map SEQUENTIAL, identical games 3 of 3 in round 2
(and 3 of 3 in round 1); generated map ZONE_PARALLEL: identical 3 of 3 in both rounds ("toate jocurile
identice între brațe", 1,085 s). So the different first contracts of
game 2 come from game 2 itself (other stores, demand and cash), not from state left by game 1.

### 3.6 Decision time

The live budget is `playing.decision_fraction` 0.6 of the tick interval for all the actions of a tick,
HTTP included: 1,200 ms at the real 2,000 ms tick (also the Java server's own default), 300 ms at the
arena's local default of 500 ms.

Simulator (`arena.apex_timing`, 3 games per cell, seed `postmortem-timing`, this machine under a load of
about 12 from other agents; `postmortem_wip/out/timing_*.txt`), integrated `apex_predator` (d076ea8, all
modules at their defaults), ms:

| cell | tick decisions | mean | p95 | p99 | max | auction decisions max |
|---|---|---|---|---|---|---|
| arena20, practice map, SEQUENTIAL | 1,620 | 6.57 | 9.15 | 12.64 | 20.95 | 4.67 |
| arena20, generated map, ZONE_PARALLEL | 1,552 | 6.57 | 9.26 | 10.45 | 20.95 | 4.58 |
| arena20, Default map, SEQUENTIAL | 1,572 | 6.05 | 9.31 | 16.38 | 22.97 | 0.73 |

Live (`apex_live`, the bot's own counters and journal): longest decision 33.6 ms (R1, two games) and 21.8 ms
(R2); time from a tick's event to the server's answer to the last action, 99th percentile: 190 ms (R1
game 1, the slow start of 3.3), 107 ms (R1 game 2), 117 ms (R2).

Left of the budget at the 99th percentile of the answer time, over every live run of this session
(table 4.2): at 500 ms ticks the answer p99 was 107 to 265 ms, so 35 to 193 ms are left (the 35 ms in V3A
game 1, a loaded machine); at 2,000 ms ticks (V3B) 220 ms, so about 980 ms are left. The strategy's own
share is at most 34 ms; the rest is HTTP and the server. At the real tick there is room to spare; at the
local 500 ms tick on a busy machine the margin can be thin, which is a property of the test bench.

For comparison, the same runs (same seed and cells) for the two other candidates, tick decisions, ms:

| strategy | mean | p99 | max | auction decisions max |
|---|---|---|---|---|
| `apex_predator` (integrated) | 6.05-6.57 | 10.5-16.4 | 23.0 | 4.7 |
| `enhanced_v3` | 5.02-5.85 | 8.9-11.3 | 21.7 | 6.0 |
| `enhanced_v4` | 5.38-7.24 | 10.4-13.2 | 24.2 | 15.2 |

The integrated bot thinks about as long as `enhanced_v3`; none of the three comes near the budget.

## 4. Live validation: the reference set

`arena/apex_live.py` plays matches on the local Java server, one process per team with the real runtime,
and prints one line per game: rank, score, rejected actions, missed deadlines, late final bids, late
answers, ticks unseen, fallbacks, exceptions, uncertain writes, HTTP 429, contracts, answer time,
decision time, reconnections. What each column means: `postmortem_wip/report_part3_static.md`.

### 4.1 The set (the same commands for every bot)

    BOT='{"kind":"spicebot","strategy":"enhanced_v3"}'      # enhanced_v4, then apex_predator after the checkpoint
    # A. three rounds with one process, practice map SEQUENTIAL, 500 ms ticks (about 18 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq --rounds 3 --keep --ticks 500 --tick-ms 500 --tag <tag>-A
    # C. generated map, ZONE_PARALLEL, process killed at tick 120 (about 6 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format generated-par --ticks 500 --tick-ms 500 --restart-at 120 --tag <tag>-C
    # D. the organizers' Default map, SEQUENTIAL (about 6 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format default-seq --ticks 500 --tick-ms 500 --tag <tag>-D
    # B. real time: 2,000 ms ticks and 10 s auction rounds (about 25 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq --ticks 500 --tick-ms 2000 --round-s 10 --tag <tag>-B
    # O. the outage of game 13: the focus bot alone loses the server for 60 s, 10 s into the auction (about 6 min)
    PYTHONPATH=src $PY -m arena.apex_live --focus "$BOT" --field arena20 --format sunday-seq --ticks 300 --tick-ms 500 --round-s 4 --outage a10:60 --tag <tag>-O

Pass: `TOTAL` shows zero `rejected`, `deadlines_missed`, `late_bids`, `fallbacks`, `exceptions`, `http_429`,
`series_findings`, `invalid_games`; `late_actions`, `ticks_unseen`, `uncertain_writes` zero outside C and O.
A game in which more than 2% of the server's ticks were late (a loaded machine) is marked invalid. Run
nothing else heavy meanwhile; one server at a time (port 8080; `--outage` also uses 8081).

### 4.2 Results

Field `arena20` (19 rivals), local server on this machine (load 6 to 13 from other agents). Counters, in
order: rejected, missed deadlines, late final bids, late answers, ticks unseen, fallbacks, exceptions,
uncertain writes, HTTP 429. "Valid": the replay agrees with the server and at most 2% of ticks were late.

| run | bot | format | game | rank | score | counters | answer p99 ms | longest decision ms | valid |
|---|---|---|---|---|---|---|---|---|---|
| V3A | `enhanced_v3` | practice map SEQ, 500 ms, one process | 1 | 5 | 1,911,196 | all 0 | 265 | 36.3 | yes (1 late tick of 499) |
| V3A | | | 2 | 10 | 1,343,401 | all 0 | 128 | 36.3 | yes (1) |
| V3A | | | 3 | 7 | 1,728,444 | all 0 | 224 | 36.3 | yes (2) |
| V3D | `enhanced_v3` | Default map SEQ, 500 ms | 1 | 1 | 1,034,709 | all 0 | 194 | 34.5 | yes (1) |
| V3C2 | `enhanced_v3` | generated map PAR, 500 ms, killed at tick 120 | 1 | 1 | 3,986,561 | 1 final bid of unknown outcome (first lot, ReadTimeout on a cold server, 4,000 against a winning 72,000) | 188 | 21.4 | yes (1); restart 3.4 |
| V3B | `enhanced_v3` | practice map SEQ, 2,000 ms, 10 s rounds | 1 | 2 | 2,196,699 | all 0 | 220 | 26.5 | yes (0 late) |
| V4A | `enhanced_v4` | practice map SEQ, 500 ms, one process | 1 | 14 | 1,375,362 | all 0 | 160 | 33.6 | yes (1) |
| V4A | | | 2 | 1 | 2,523,946 | all 0 | 102 | 33.6 | yes (0) |
| V4A | | | 3 | 3 | 2,390,238 | all 0 | 121 | 33.6 | yes (1) |
| V4B | `enhanced_v4` | practice map SEQ, 2,000 ms, 10 s rounds | 1 | 17 | 691,314 | all 0 | 150 | 21.4 | yes (0 late); one store only |
| V4D | `enhanced_v4` | Default map SEQ, 500 ms | 1 | 2 | 1,062,364 | 3 rejected: tick-0 orders sized with stale cash (3.3b, runtime, fixed) | 177 | 30.6 | yes (1) |
| V4C | `enhanced_v4` | generated map PAR, 500 ms, killed at tick 120 | 1 | 6 | 1,873,290 | all 0 | 193 | 28.1 | yes (1); restart: profit per tick 3,170 then 3,901 (1.23) |
| R1 | `apex_predator` (d076ea8 runtime) | practice map SEQ, 500 ms, one process | 1 | 6 | 1,652,989 | 2 rejected, 1 uncertain (3.3) | 190 | 33.6 | yes (1) |
| R1 | | | 2 | 3 | 2,065,263 | all 0 | 107 | 33.6 | yes (0) |
| R2 | `apex_predator` | practice map SEQ, 500 ms, restart at 100 | 1 | 16 | 716,777 | all 0 | 117 | 21.8 | yes (1); one store only (3.4) |
| S-A | `apex_predator` f67af0c | practice map SEQ, 500 ms, one process | 1 | 3 | 2,096,751 | 1 missed deadline: a price at tick 18, on an overloaded server (4.4) | 212 | 39.3 | **no** (23 late ticks of 499, longest 1,037 ms) |
| S-A | | | 2 | 1 | 2,110,399 | all 0 | 143 | 39.3 | yes (1) |
| S-A | | | 3 | 3 | 2,315,430 | 1 late final bid (4.4) | 144 | 39.3 | yes (1) |
| S-C | `apex_predator` f67af0c | generated map PAR, 500 ms, killed at tick 120 | 1 | 2 | 2,384,597 | 1 late final bid (first lot; see 4.4) | 159 | 85.9 | yes (1); restart: profit per tick 4,794 then 4,944 (1.03); 13 contracts cancelled at the back tick (3.4b) |
| S-D | `apex_predator` f67af0c | Default map SEQ, 500 ms | 1 | 12 | 530,680 | all 0 | 98 | 36.7 | yes (3); one store only |

V3A and V4A: no counter higher in games 2-3 than in game 1. The `enhanced_v4` runs used the runtime of
`540a366` (before the fix of 3.3b, which is why V4D met it). The `enhanced_v3` runs used the runtime of `09409b9`
(fixes 3.1 and 3.3); the later fixes (3.2 defects 3-4) act only after an outage.

### 4.3 Reading

* Runtime: across the 17 live games of this session before B1 (R1, R2, V3A/B/C2/D, V4A/B/C/D, O1, O2),
  every rejected action and every write of unknown outcome traces to a runtime defect now fixed (3.3 in
  R1, 3.3b in V4D), to a slow local server (R1 game 1's order at tick 4 timed out with 0.3 s of deadline
  during a 1.1 s server tick; V3C2's first lot), or to the outage injected on purpose
  (O2); no exception, no fallback, no missed deadline, no HTTP 429, no tick unseen, in any bot. Both
  `enhanced_v3` and `enhanced_v4` are clean on the counters; so was the integrated `apex_predator` in R1
  game 2, R2, O1.
* Strength: these are one to three games per cell, unpaired, against one field: ranks say nothing
  reliable about which bot is stronger (`enhanced_v3` 5, 10, 7, 1, 1, 2; `enhanced_v4` 14, 1, 3, 2, 6, 17). The live set is a safety check; strength is measured in the simulator's paired duels.

### 4.4 Smoke test of the integrated `apex_predator` at f67af0c (sets A, C, D)

Played from a `git archive` of f67af0c (supply on, parallel planner on), field `arena20`, 500 ms ticks,
06:48-07:18, with one simulator worker of mine running alongside (the restart study of 3.4b) and the other
agents' load. Five games. Every counter, focus processes only (`postmortem_wip/scripts/smoke_counters.py`):

| | S-A (3 games, one process) | S-C (killed at 120: before / after) | S-D |
|---|---|---|---|
| exceptions in the strategy (`agent_errors`), fallbacks to the baseline | 0, 0 | 0, 0 / 0, 0 | 0, 0 |
| Tracebacks, non-JSON lines on stderr | 0 | 0 / 0 | 0 |
| rejected actions | 0 | 0 / 0 | 0 |
| HTTP 400 that are not `BID_TOO_LOW` | 3: the game-length probe (`durationTicks` 100001), by design | 1 (probe) / 1 (probe) | 1 (probe) |
| HTTP 429, budget throttling, breaker opened | 0, 0, 0 | 0 | 0 |
| missed deadlines | 1 (game 1, below) | 0 | 0 |
| late answers, ticks unseen, uncertain writes | 0, 0, 0 | 0 | 0 |
| orders withheld (unseen orders; stale contracts) | 1 (3 orders, tick 18 of game 1); 0 | 0; 0 | 0; 0 |
| final bids: accepted / `BID_TOO_LOW` / no answer | 10 / 18 / 1 | 3 / 4 / 1 | 4 / 9 / 0 |
| decisions, longest decision | 1,589, 39.3 ms | 120 + 370, 85.9 ms (the restarted process) | 513, 36.7 ms |
| answer time p99 (tick event to answer) | 212, 143, 144 ms | 159 ms | 98 ms |
| contracts signed, most live at once | 404 / 417 / 467, 55 | 343, 42 | 102, 12 |
| process CPU, memory | 36 s, 45 MB | 7 s, 54 MB (restarted) | 8 s, 45 MB |
| rank, score | 3 (2,096,751), 1 (2,110,399), 3 (2,315,430) | 2 (2,384,597) | 12 (530,680), one store |

No exception from `apex_predator`, no fallback, no refused order. What is not zero:

* **S-A game 1, tick 18: one price missed the tick deadline**, and the 3 orders of that tick were withheld
  because the contracts event that would show the previous tick's orders had not arrived (the guard of 3.3,
  as designed). The server was late on 23 of the game's 499 ticks (longest 1,037 ms): an overloaded machine;
  the harness marks the game invalid. The price was sent again at the next tick.
* **One final bid without an answer in S-A game 3 and one in S-C** (the first lot of the game): the request
  left at the planned moment (p95 of the measured bid latency + 60 ms before the end), and the server took
  longer than that to answer during the final-call burst of 20 bots: in S-C the server's own log shows
  `BID_TOO_LOW` after 154 ms, 15 ms after the client's deadline. In both rounds a rival's bid far above ours
  had already landed (31,500 against our 29,591; 74,000 against 43,896), so nothing was lost. In the smoke
  set 2 of 50 final bids had no answer (`apex_predator` places no early bid); across this session's live
  runs, every answered bid took at most 77 ms. A residual timing risk of sniping, not a defect; the only knob is `auction.snipe_margin_ms`
  (60), which trades it against showing the bid to rivals earlier. I left it.
* **S-C: the restart cancelled 13 contracts** at the first tick of the new process and ordered 149 units a
  tick again one tick later: 3.4b.

### 4.5 The final live set (prepared: `arena/apex_final.py`)

The integrated bot against `enhanced_v4` and `enhanced_v3` on the same live games, then the safety runs
for the integrated bot alone. 16 runs, about 2 h (120 min by the times measured today), one server at a time:

    git merge <the newest apex-predator>                  # the bot and enhanced_v4 as they are then
    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java
    cd spicebot
    PYTHONPATH=src $PY -m arena.apex_final --tag postmortem-final-live --dry-run       # the plan
    PYTHONPATH=src $PY -m arena.apex_final --tag postmortem-final-live --snapshot <new empty dir>   # ~2 h
    PYTHONPATH=src $PY -m arena.apex_final --tag postmortem-final-live --summary       # the tables again

* **Paired block** (12 runs, about 75 min): cells `seq1` and `seq2` (practice map, SEQUENTIAL), `par`
  (generated map, ZONE_PARALLEL), `default` (the organizers' Default map, SEQUENTIAL), all 500 ticks of
  500 ms, field `arena20`. In a cell every arm plays with the same `--pair-seed` (default
  `postmortem-live/<cell>`): the generated map comes from it, and so does every rival's random generator
  (from the seed and the seat's label, no longer from the API key the server issues anew). The server's
  simulation has no randomness of its own (its only random source draws the API keys), and the server
  settings are the same for every arm. The arm that plays first rotates from cell to cell.
* **Safety block** for the integrated bot (4 runs, about 48 min): two games with one process (A),
  generated map ZONE_PARALLEL killed at tick 120 (C), the game-13 outage (O, `--outage a10:60`), real time
  with 2,000 ms ticks and 10 s rounds (B).
* `--snapshot` plays from a `git archive` of HEAD with the jar and `game-server/src` linked, so that a
  change made meanwhile, or the process restarted in C, cannot mix two versions. `--only` plays a subset
  (names as in `--dry-run`); `--arms apex,v4` drops an arm.

**What "paired" can mean live** (check `postmortem-P1-pair-apex` and `-P2-pair-v3`, the same pair seed,
`apex_predator` then `enhanced_v3` in focus, generated map ZONE_PARALLEL, 60 ticks;
`postmortem_wip/scripts/pair_check.py`): the map is the same (zones, stores, population, supplier
prices) and the same stores come up in the same rounds; the rivals' bids are not the same from the first
lot on (0 of 44 rounds with identical bids): who sees which high bid when depends on live timing and on the
focus bot's own bids, which the rivals answer. So a live pair shares the game, not the course of its
auction; four cells per arm are a sanity check of strength, not a measure (that is the simulator's paired
duels), and the safety counters are the main output.

**Rehearsal** (`postmortem-F0-rehearsal`, HEAD 06c8c27 = f67af0c + the pricing checkpoint + 8d27910,
cells `seq1` and `par`, 07:22-07:57; `apex_final --summary` prints this):

| cell | `apex_predator` | `enhanced_v4` | `enhanced_v3` |
|---|---|---|---|
| `seq1` (practice map, SEQUENTIAL) | #1, 2,475,029, 2 stores | #8, 1,595,448, 2 stores | #2, 2,139,550, 2 stores |
| `par` (generated map, ZONE_PARALLEL) | #3, 2,150,532, 2 stores | #7, 1,761,121, 2 stores | #3, 1,973,021, 2 stores |

Every counter of the six runs is zero (rejected, missed deadlines, late bids, late answers, ticks unseen,
fallbacks, exceptions, uncertain writes, HTTP 429, withheld orders), every game valid (1 to 4 late server
ticks of 499), each run 5.3 to 6.4 minutes. Two games per arm say nothing about strength; they say the
driver, the pairing and the three bots work end to end on this tree.

## 5. What `gpt62_apex_v2` does better than `enhanced_v3` (simulator)

Confirmation seed `postmortem-confirm`, 12 paired games per cell (`arena.apex_trace`; output
`postmortem_wip/out/trace_confirm.log`): gpt62 is better on no headline (rank 9.08 against 4.33 in arena20,
6.83 against 1.33 in openai2). Better and confirmed on both seeds: it orders 93-97% of its units at the
cheapest supplier (v3 66-67%, list price 0.8-0.9 lower), and in mid-game its price earns rating where v3's
loses or earns less (+0.66 +- 0.30 and +0.29 +- 0.20). It gives both back: premium +0.3 to +0.4, contracts
half as long and not rolled, first sale 2-3 ticks later. Details: `postmortem_wip/report_at_pause.md` 4.

## 6. Not done, and what I am unsure of

* The check of `enhanced_v3`'s pricing and supply code against game 13's zones (lessons 6-9).
* The integrated `apex_predator` was not replayed in game 13's auction.
* The count of skipped round ids (3.2) assumes the ids of one game's rounds are consecutive: true on
  this server, which runs one game at a time and creates all its rounds in one transaction. Two auctions
  started at the same instant on one server would interleave ids and make the count too high (the safe
  direction: urgency earlier).
* After a reconnect in the middle of a round, the round's deadline comes from the clock estimate; the
  fallback "the round opened when its first frame arrived" would be too late there. Every HTTP answer's
  `Date` header feeds the estimate, so it exists as soon as one request has succeeded.
* The head estimate of 3.2 needs the lobby to have been seen by this process; a process started in the
  middle of an auction has only the lower bound of the sold stores.
* A restarted process re-plans its supply at once (`apex_predator` R2: 3 young contracts cancelled, about
  3,000-4,300; `enhanced_v3` V3C2: 4 cancelled, profit per tick 0.81 of before). One game each; whether a
  restarted strategy should first adopt the contracts it finds is a question for the supply module, and
  so is keeping strategy state in `var/` across a restart (not started).
* The first lot of an auction on a cold local server answered one final bid after its deadline (V3C2,
  ReadTimeout). The decisive bid leaves `assumed_rtt_ms` (150) + 60 ms before the deadline until three
  bid latencies are measured; on a cold or loaded server that can be short. Not changed.
* The integrated `apex_predator` won one store in R2 (5 of 8 final bids below a rival's), and so did
  `enhanced_v4` in V4B (rank 17); questions for the auction, from one game each.
* A final bid that fails in transport is not retried (one attempt by design); with time left before the
  deadline a second attempt would be possible. Not changed.

Seeds: everything uses seeds that start with `postmortem-`.
