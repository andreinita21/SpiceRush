## 1. Why `gpt62_apex_v2` failed after tick 90

### 1.1 What runs on a real server

`arena/remote.py` starts `python -m arena.live_runner '{"kind":"opponent","name":"gpt62_apex_v2"}'`
with `SPICEBOT_PROFILE=production`, a journal, the instance lock and, unless the launch was
`once`, `ARENA_FOREVER=1`: the process plays every game the server runs until somebody stops it.
`live_runner` builds the agent once (`arena/core.py build_agent(..., live=True)`: the opponent
inside `FallbackAgent`, which answers a call with the baseline when the opponent raises) and
hands it to `LiveBot`. Per tick the bot waits for the tick, market and contracts events (at most
`event_grace_ms` = 250 ms for the last two), builds an `Observation` from its mirror
(`runtime/state.py`), calls `actions()` and sends everything at once with a deadline of 0.6 tick.

The opponent is `Gpt62ApexV2` (`sim/opponents/openai_plans.py:1026`) on `_OpenAIPlanV2` (:788) on
`_OpenAIPlan` (:34) on `_Challenger` (`challengers.py`). What it does in play:

* **Supply.** Per store: a target of one tick of expected sales plus a small buffer
  (`stock_ticks = 0.35`); `need = target - what is contracted - surplus`; one contract length for
  the whole need: 4 ticks for the very first contracts (`startup_duration`), 24 after
  (`steady_duration`), the longest length whose full cost at the cheapest list price fits the cash
  it allows itself (`_duration`, :266); if not even 2 ticks of the full need are affordable it
  returns `None` and **orders nothing**. Orders go only into capacity that is free right now
  (`room = sup.free - claimed`, :305), at list price plus 0 to 2 by utilisation, plus 3 at a
  supplier where it has a queued contract. Contracts are not rolled (`roll = False`): supply is
  renewed in waves, about every 24 ticks. A contract still queued after `patience` ticks is
  cancelled (`stale_queued`), which costs 20% of everything prepaid for it.
* **The order allowance.** `_Challenger._allow_new_orders` (`challengers.py:340`) stops all new
  orders when 248 contracts are live or when the object has returned 4,000 orders
  (`self._submitted < TOTAL_CONTRACT_LIMIT * 0.8`). `_submitted` counts every order the plan
  returns (:408), whether or not it became a contract, and is never reset.
* **Price.** With stock: the price that maximises `sold x (price - cost) + lambda x (rating change
  at that price)`, `lambda = min(100, ticks left) x (profit per tick one more rating point would
  bring)` (`_optimised_price`, :970), under a ceiling relative to the zone average it estimates
  from its own rating changes. Without stock: a closing price (62 or 124).
* Nothing in the plan depends on the tick number before the last 100 ticks (`shadow` horizon, the
  rating ceiling dropped 10 ticks before the end, the taper of contract length).

State the object keeps and never resets: `_submitted`, `_queued_since`, `_tick_prices`
(`_Challenger`); `_avg`, `_avg_n`, `_prev` (zone-average estimate per store id); `_ratios`
(closing price / value per store id, the reference of its final bid).

What the plan needs from the runtime and may not get on a real server:

| input | on a real server | effect on this bot |
|---|---|---|
| `obs.max_contract_duration` | `None` until the probe in `_begin_playing` is answered; the probe is one request and is not repeated | `legal_duration` returns `None`: no order for the whole game |
| `obs.contracts` | the mirror may be one tick old when the contracts event arrives later than 250 ms after the tick event (`_act` withholds orders only when it is older than that) | the orders of the previous tick are not in it yet; a plan that orders `need - contracted` orders them again |
| `obs.standings`, `obs.team_count` | every team registered on the server: 24 to 27 on the practice server while 20 play | `_storeless_rivals` counts the absent teams as rivals still without a store; only the anti-DNQ stage of the auction uses it, and only before the first store |
| `obs.ticks_left` | from the inferred game length (low end of the range) | every use is guarded for `None` |
| orders it returned | withheld (stale mirror), skipped as unaffordable, refused, timed out | the plan re-issues them next tick; each re-issue counts against the 4,000 allowance |
