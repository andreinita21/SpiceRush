A typical AI-designed rival will rank stores by population and zone overlap, bid near the deadline with a fixed cash cap, then price near the monopoly optimum or slightly below competitors. It will maintain a small inventory buffer through rolling contracts, but often underestimate prepaid working capital, contract delivery losses, and the long-term damage from stockouts.

The strongest design I would field is **Capital Disciplined Adaptive Trader**. Its priority order is qualification, reliable deliveries, profitable sales, then expansion. The rules do not support a guaranteed winning strategy: unknown populations, capacities, auction order, latency, and rival policies matter too much.

Use these definitions throughout:

- \(H\): expected final playing tick; initially 500.
- \(c_s\): supplier \(s\)’s list price; \(v=\min_s c_s\); \(R=3\,\mathrm{mean}_s(c_s)\).
- \(C_i\): forecast customers per tick at store \(i\), accounting for all owned stores in its zones.
- \(a_i=1.5C_i\), before the server’s rounding.
- \(d_i(p)\): demand computed with the server’s exact two rounding operations.
- A contract of duration \(D\) that activates promptly has effective purchase cost **\(c_sD/(D-1)\) per delivered unit**, before overflow. Queue delays make that worse.
- Every price calculation searches nearby integer prices using the exact demand formula.

### 1. Capital Disciplined Adaptive Trader

**Auction valuation and caps.** Value a store by the *incremental final net worth* it creates, before its auction payment:

\[
V_i= \max_{\text{feasible policy}}\left[
\text{sales receipts}-\text{contract payments}
+v\,\text{terminal stock}+\text{terminal cancellation refunds}
\right].
\]

The forecast must enforce supplier capacity, shelf capacity, and cash availability. For a second store, compute the difference between the two-store and one-store forecasts; overlapping zones can cannibalize the first store.

Use three ownership scenarios: current ownership; half the remaining relevant stores acquired; all remaining relevant stores acquired. Weight their valuations **20%, 50%, 30%**. Assign new competitors rating 3 initially, and constrain total planned purchases to realistically available supply.

Normal bid caps:

\[
B_1=\min(0.55K,\;0.45V_i,\;K-W),\qquad
B_2=\min(0.25K,\;0.35\Delta V_i,\;K-W).
\]

Here \(K\) is current cash and \(W\) is the prepaid cost of the initial **12-tick supply plan**, plus **10% of that cost**. These percentages apply to cash at the time of bidding. Do not buy store two unless its marginal valuation is positive and both stores remain fundable.

Prefer an affordable uncontested zone, then useful multi-zone access. A multi-zone label alone earns no valuation bonus.

**Bid timing.**

- Estimate request latency from routine requests. Target bid arrival **100 ms before deadline**, moving earlier if latency uncertainty requires it.
- At the last available poll, submit  
  \[
  b=\min(B,\;\text{visible best}+\max(1,\lceil0.02B\rceil)).
  \]
  Skip if this cannot exceed the visible best.
- Schedule around the **500 ms attempt cooldown**, including rejected attempts. Never assume another attempt will fit.
- An existing leadership position cannot be defended by raising your own bid; account for this before bidding early.

In **SEQUENTIAL**, maintain a count of remaining lots, unqualified teams, and affordable plausible targets. Preserve optionality while many alternatives remain.

In **ZONE_PARALLEL**, rank potential wins by marginal value and evaluate the actual descending-bid settlement order. Normally submit bids on at most **two lots**, with their combined possible payments no greater than \(K-W\). Submit the more important bid first, allowing at least 500 ms before the next attempt. Fallback is useful when it occurs, but do not assume rivals will become ineligible or that an early-lost lot will be reconsidered.

**Anti-DNQ.** Enter qualification mode when either:

- remaining lots are no more than **unqualified teams + 2**, or
- fewer than **three affordable acceptable targets** remain.

Then accept a modest store, raise the first-store cap to **85% of current cash**, and reduce the bootstrap supply plan to **8 ticks**. On the final attainable opportunity, qualification takes priority over valuation and the bid cap becomes **100% of cash**. That can leave a qualified but unproductive store; it is still preferable to the stated catastrophic DNQ classification. No policy can guarantee qualification if supply of stores, rivals’ bids, or latency prevents it.

**Pricing.** The unconstrained starting point is:

\[
p_{\mathrm{econ}}=\frac{R+c_{\mathrm{eff}}}{2}.
\]

Also impose a supply constraint: do not advertise demand above sustainable deliveries plus an intentional inventory drawdown. Approximately,

\[
p_{\mathrm{supply}}=R\left(1-\frac{q_{\mathrm{available}}}{a_i}\right).
\]

In a contested zone, use:

\[
p_i=\max\left(p_{\mathrm{supply}},
\min(p_{\mathrm{econ}},\;m(r_i)\widehat A_i)\right),
\]

where \(\widehat A_i\) estimates the relevant sales-weighted zone average and:

| Own rating | \(m(r)\) |
|---|---:|
| Below 2.5 | 0.97 |
| 2.5–4.2 | 1.02 |
| Above 4.2 | 1.04 |

For a store with no other sellers in its zones, omit the zone-average restriction. If the restriction would make sales unprofitable, choose the profitable supply-feasible price and accept rating loss.

Prices and zone averages are hidden, so \(\widehat A\) is an estimate, never a directly observed input. For a single-zone store, when at least two stores sold, the rating equation gives:

\[
\widehat A=
\frac{p}{1+(\Delta r-b)/0.05},
\]

where \(b\) is the fulfilment contribution. For a multi-zone store, the same inversion estimates the applicable sales-weighted harmonic average. Reject invalid estimates and smooth valid ones with **20% new / 80% old**; initialize at \(p_{\mathrm{econ}}\). If the necessary own-store telemetry is unavailable, retain the prior instead of inventing observations.

**Supply and contracts.**

- Set prices during the auction, before any stock can sell for free.
- Bootstrap with **duration 12**, then use **duration 32**, bounded by the server’s duration maximum.
- Target deliveries equal to forecast sales. Hold an inventory buffer of **15% of two ticks’ expected sales**, bounded by free shelf space; do not over-order by 15% forever.
- Split supply into **four approximately equal cohorts** where quantities permit. Never issue a chunk larger than the supplier’s estimated remaining capacity: whole-contract admission makes oversized requests brittle.
- Rank suppliers by expected delivered cost, including queue delay and missed deliveries. Start at list price.
- After an activation failure, switch to another supplier or offer **list + 1**. Use **list + 2** only when expected contribution remains positive and a stockout is imminent. Avoid escalating bids against capacity already occupied by active contracts.
- Inspect activation every tick. A contract still queued after **two activation opportunities** is a failed allocation: cancel and reallocate unless capacity release is specifically expected next tick. Do not allow it to sit until worthless expiry.
- Renew each cohort at **one tick before its last scheduled delivery**, with quantities adjusted for current stock and forecast sales. Verify actual activation and delivery dates rather than assuming renewal succeeded.
- Cancel active contracts only for sustained excess supply, changed store economics, or a favorable refund comparison. Routine cancellation destroys capital.

A supply shortage overrides the attractive price target: raise price to reduce willing demand before repeatedly taking stockouts.

**Last 50 ticks.** Shorten every new contract to at most \(H-T\). At **25 ticks remaining**, stop investing in rating growth and gradually relax the zone-average price ceiling; at **10 remaining**, remove it.

For the final selling opportunity, maximize:

\[
(p-v)\min(S,d_i(p)),
\]

because unsold inventory retains value \(v\). With abundant inventory, this yields roughly \((R+v)/2\); with scarce inventory, charge more. Do not liquidate below \(v\).

Evaluate late purchases using their actual remaining deliveries. Duration 2 costs two unit-payments for one delivery; duration 1 is never useful. Cancel a live contract when its refund exceeds the forecast incremental sales receipts plus terminal stock value from keeping it, accounting for shelf overflow. Never buy terminal stock merely to inflate inventory: its acquisition cost is at least its scoring value.

**Opponent modelling.** Track qualification, stores, cash changes, auction payments, observed closing prices, and any visible ratings. Maintain two separate estimates: willingness to pay for stores and ability to fund supply. Cash changes during play combine receipts, purchases, and refunds; do not treat them as a direct revelation of rival prices or quantities.

### 2. Aggressive alternative: Capacity Fortress

**Core idea:** acquire a cheap, productive foothold and commit working capital to supplier capacity before better-funded auction spenders can secure it. Higher offers cannot displace active contracts, so early activation can create a durable advantage against a careful sniper.

Concrete rules:

- Target **one store**. Normal cap **30% of cash**, second store disabled.
- Prefer the highest forecast operating profit per auction dollar, subject to shelf capacity sufficient for a full delivery.
- Make an early bid of **5% of cash** on a qualifying cheap lot; if displaced, make one final bid up to the cap. This sacrifices some auction concealment to pursue cheap ownership.
- Preserve at least **65% of starting cash** for initial supply and liquidity.
- Sign **50-tick contracts**, or the server maximum if lower, at **list + 1**, immediately when allowed and only if activation can occur during play.
- Purchase enough capacity for sales at **\(1.02\widehat A\)** in contested zones, or the economic optimum in uncontested zones. Do not purchase idle capacity just to deny rivals.
- Spread requests across suppliers in chunks no larger than **10% of each supplier’s capacity**; prefer suppliers where this creates a high probability of immediate whole-chunk admission.
- Commit at most **80% of post-auction cash** initially. Keep the remainder for correcting failed allocations.
- Target a buffer of **25% of two ticks’ sales**.
- Renew at **two ticks before the last delivery**. Cancel a renewal that cannot activate promptly; do not let an expiring queued replacement silently consume capital.

Its edge is strongest when competitors spend heavily at auction and then discover that cheap capacity is already active. Its weakness is committing capital to the wrong sales forecast; the first bot adapts more easily.

Use the same qualification trigger as the main bot, with an emergency **85%** cap and a final-opportunity **100%** cap.

### 3. Aggressive alternative: Rating Raider

**Core idea:** buy access to a contested customer pool cheaply, fund a sustained fulfilment and price advantage, then monetize the resulting customer share. This specifically attacks a sniper that prices just above the zone average and maintains only tight supply.

Concrete rules:

- Target **one store initially**, preferably multi-zone with substantial contested population and adequate shelves.
- Normal first-store cap **40% of cash**; second-store cap **15%**, purchased only after reserving the full raid budget.
- Reserve a **60-tick operating forecast** before bidding. The raid must remain contribution-positive at its attack price.
- During the first **60 playing ticks**, price at  
  \[
  p=\max(\lceil1.10c_{\mathrm{eff}}\rceil,\;\lfloor0.90\widehat A\rfloor).
  \]
- Extend the attack in **20-tick blocks**, up to tick **120**, while rating is below **4.2**, supply is reliable, and the forecast remains profitable.
- Attack only when confirmed supply can cover at least **98% of forecast willing demand**. Otherwise raise price to the supply-feasible level immediately.
- Use **24-tick contracts**, initially **list + 1**. Permit **list + 2** only to prevent an imminent stockout during a profitable attack.
- Target a buffer of **40% of two ticks’ expected sales**, with deliveries equal to sales after that buffer is built.
- Once rating reaches **4.2**, price at **\(1.02\widehat A\)**. Resume a **20-tick** attack at \(0.95\widehat A\) if rating falls below **3.5**, provided supply and margin tests still pass.
- Stop initiating attacks with **50 ticks remaining**; harvest accumulated share and use the main bot’s terminal policy.

At full fulfilment, a price 10% below the *actual* zone average gains about **0.009 rating per tick**, versus **0.003** at 2% above it. Those gains accumulate slowly, so this is a sustained campaign, not a five-tick promotion; its advantage disappears if it cannot fund the additional demand.

Use the same anti-DNQ escalation as the main bot. It can beat a careful sniper through customer-share growth, but a price war or constrained supply can defeat it.

```json
[
  {
    "name": "Capital Disciplined Adaptive Trader",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 55,
    "second_store_max_bid_pct_of_cash": 25,
    "bid_timing": "last_moment_snipe",
    "valuation": "Incremental terminal net worth with cash, shelf and supply constraints; ownership scenarios weighted 20/50/30. First bid <=45% of value; second <=35% of marginal value; retain 110% of initial 12-tick contract cost.",
    "prefers": "uncontested_zone",
    "parallel_plan": "At most 2 bids; combined possible payments <= cash minus working-capital reserve; simulate descending-bid settlement; attempts >=500ms apart.",
    "anti_dnq": "Trigger when remaining lots <= unqualified teams+2 or fewer than 3 affordable targets. Emergency first cap 85%, bootstrap duration 8; final attainable opportunity cap 100%.",
    "price_rule": "Integer demand search. Economic target (R+effective_cost)/2; contested ceiling rating-dependent estimated zone average; raise price when supply cannot meet demand.",
    "price_vs_zone_avg_pct": 2,
    "rating_play": "Below 2.5 target -3% versus estimated average; 2.5-4.2 target +2%; above 4.2 target +4%; supply feasibility overrides.",
    "contract_duration_ticks": 32,
    "roll_contracts": true,
    "supplier_choice": "Lowest expected delivered cost; 4 cohorts where feasible; avoid requests exceeding estimated spare capacity; reallocate after 2 failed activation opportunities.",
    "supplier_premium": "Start +0; use +1 after activation failure; maximum +2 for imminent profitable stockout prevention.",
    "buffer_vs_expected_sales_pct": 15,
    "endgame": "Buffer means 15% of 2 ticks' sales. Bound duration by ticks remaining; relax rating ceiling at 25 remaining, remove at 10; terminal price maximizes (p-v)*sales; compare refunds with incremental continuation value.",
    "edge": "Protect qualification and prepaid working capital; infer price pressure from rating changes; price demand down before stockouts."
  },
  {
    "name": "Capacity Fortress",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 30,
    "second_store_max_bid_pct_of_cash": 0,
    "bid_timing": "mixed",
    "valuation": "Forecast operating profit per auction dollar; retain at least 65% of starting cash; early qualifying bid 5% of cash, final bid capped at 30%.",
    "prefers": "cheap",
    "parallel_plan": "Select 1 primary lot; avoid competing live commitments; exploit fallback only without relying on it.",
    "anti_dnq": "Same scarcity trigger; emergency cap 85%; final attainable opportunity cap 100%; shorten bootstrap contracts if cash-constrained.",
    "price_rule": "Contested target 1.02 times estimated zone average, subject to profitable margin and available supply; uncontested target (R+effective_cost)/2.",
    "price_vs_zone_avg_pct": 2,
    "rating_play": "Maintain near-full fulfilment and modest positive rating drift; avoid increasing demand beyond secured capacity.",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Secure prompt activation across suppliers; each chunk <=10% of supplier capacity; initial commitment <=80% of post-auction cash.",
    "supplier_premium": "List +1 for initial and renewal contracts.",
    "buffer_vs_expected_sales_pct": 25,
    "endgame": "Buffer means 25% of 2 ticks' sales. Renew 2 ticks before last delivery; shorten contracts to remaining horizon; cancel failed renewals promptly; use terminal stock opportunity value and refund comparison.",
    "edge": "Early long-lived active capacity cannot be displaced by later premium offers."
  },
  {
    "name": "Rating Raider",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 40,
    "second_store_max_bid_pct_of_cash": 15,
    "bid_timing": "last_moment_snipe",
    "valuation": "Value incremental customer-share growth under a profitable 60-tick raid; reserve raid funding before first or second purchase.",
    "prefers": "multi_zone",
    "parallel_plan": "Bid on 1 primary store; add a second only if combined payments preserve the 60-tick raid funding forecast.",
    "anti_dnq": "Same scarcity trigger; emergency cap 85%; final attainable opportunity cap 100%; abandon raid spending if needed to qualify.",
    "price_rule": "Attack price max(ceil(1.10*effective_cost), floor(0.90*estimated_zone_average)); require supply for >=98% of demand; maintain at 1.02 times estimated average after rating 4.2.",
    "price_vs_zone_avg_pct": -10,
    "rating_play": "Attack 60 ticks; extend in 20-tick blocks to tick 120 while rating <4.2 and profitable. Below rating 3.5, restart 20 ticks at -5%.",
    "contract_duration_ticks": 24,
    "roll_contracts": true,
    "supplier_choice": "Prioritize reliable confirmed capacity sufficient for attack demand; stagger renewals and reallocate failed queues after 2 opportunities.",
    "supplier_premium": "Normally list +1; maximum +2 to prevent an imminent profitable attack stockout.",
    "buffer_vs_expected_sales_pct": 40,
    "endgame": "Buffer means 40% of 2 ticks' sales. No new rating attacks with <=50 ticks remaining; harvest share; shorten contracts; optimize final sales against stock value v and cancellation refunds.",
    "edge": "Sustained profitable underpricing and full fulfilment build customer share against tight-supply rivals."
  }
]
```