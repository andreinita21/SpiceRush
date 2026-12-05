A typical AI-designed rival will value stores mostly by population, spend roughly 50–70% of its cash acquiring one, and snipe near the auction deadline. It will price near the static profit optimum or just below the rating penalty threshold, then buy long contracts with a modest stock buffer—often underestimating financing needs, activation delays, and the cost of queued contracts.

**1. My preferred bot: “Adaptive Compounder”**

The objective is to acquire a profitable foothold cheaply, keep cash turning, and make opponents pay for competition. A second store must improve the combined business enough to justify both its purchase price and its working capital.

The numbers below are starting policies, not claims of optimality against every possible map or opponent. In particular, no auction policy can guarantee avoiding DNQ when opponents can outbid it.

**Store valuation and auction**

Let:

- \(H\) = playing ticks remaining.
- \(c_0\) = lowest supplier list price; \(R=3\times\) mean list price.
- \(r_i\) = estimated store rating.
- \(O_z\) = owned stores in zone \(z\), including the proposed acquisition.
- \(N_i=\sum_{z\ni i}\operatorname{round}(P_zr_i/\sum_{j\in O_z}r_j)\).

Use the server’s nested rounding when estimating demand:

\[
q_i(p)=\operatorname{round}\left(\operatorname{round}(1.5N_i)\max(0,1-p/R)\right).
\]

For stores not yet sold, forecast their eventual ownership. **Do not value an early store as a permanent monopoly simply because the other lots have not settled.** Start by assuming approximately \(\min(\text{stores},1.3\times\text{teams})\) stores eventually sell, allocated toward attractive lots; update from actual auction results.

For each candidate, forecast sustainable sales, constrained by shelf capacity, affordable procurement, and estimated accessible supplier capacity. Calculate:

\[
V(S)=H\sum_{i\in S}(p_i-c_{\rm eff})\hat q_i
-\text{startup losses}
-\text{expected terminal losses},
\]

where \(c_{\rm eff}=c_{\rm offer}D/(D-1)\) for promptly activated contracts. Value a second store by **\(V(S\cup\{i\})-V(S)\)**, including customer redistribution at existing stores.

Use three ownership scenarios—light, expected, and heavy competition—with weights **20%, 50%, 30%**. The economic bid ceiling is **25% of the weighted incremental operating value**. This deliberately leaves most expected profit with us and discounts model error.

Normal bid caps:

- **First store:** minimum of economic ceiling, **55% of current cash**, and cash minus startup reserve.
- **Second store:** minimum of economic ceiling, **20% of current cash**, and cash minus operating reserve.
- Startup reserve: **12 ticks of planned procurement plus 2,000 cash**.
- After opening, operating reserve: **8 ticks of planned procurement plus 2,000 cash**, net of already prepaid deliveries.

Set prices during the auction, immediately after acquiring a store, so the opening tick cannot sell goods for free.

**SEQUENTIAL:** Submit one integer bid at approximately **deadline minus 100 ms**, adjusted for measured request latency. Target arrival **60–120 ms before the deadline**; use earlier timing if latency variance makes that unsafe. Bid the last observed leader plus **1**, provided it is within our cap. Keep at least **600 ms** between any earlier attempt and this final attempt.

**ZONE_PARALLEL:** Treat bids as contingent liabilities, despite the server not reserving anything. Enumerate likely settlement outcomes in descending bid order; every affordable combination must leave procurement cash and respect the two-store limit. Normally bid on **at most two lots**, and never rely on fallback to cancel an unwanted affordable second purchase. Price second-choice bids low enough that any pair we might actually win is acceptable.

**Anti-DNQ:** Track the number of unauctioned stores against teams still without a store.

- When remaining stores are at most **1.5 times storeless teams**, raise the first-store percentage cap to **75%** and accept smaller stores.
- When remaining stores are at most storeless teams, raise it to **90%**.
- On the final viable opportunity, permit up to **cash minus 1,000**, provided that buys at least one usable startup contract.
- During this danger phase, place a qualifying bid **1.2 seconds before closing**, then make one final attempt if outbid and cooldown permits. Being current leader prevents raising; an early bid therefore buys participation certainty, not protection against a snipe.

These overrides prioritize classification over profit. They cannot rescue a team whose rivals exhaust all remaining opportunities at higher prices.

**Pricing**

At \(R\approx65.6\) and delivered cost around 20–22, the static unconstrained optimum is approximately **43–44**, not a universal fixed price.

Estimate the effective sales-weighted zone average, \(\hat A\). Rival prices are hidden: use own unclamped rating changes to infer it when sufficient own telemetry exists, and otherwise use cautious price experiments. For a single-zone store with positive sales and a nonzero price comparison:

\[
\hat A=
\frac{p}
{1-(\Delta r-b)/0.05},
\qquad
b=
\begin{cases}
0.02(f-0.8),&f\ge0.8\\
0.05(f-0.8),&f<0.8
\end{cases}
\]

where \(f=\text{sold}/\text{willing}\). For a multi-zone store, this estimates an effective average under the server’s sales weights, not each zone’s separate price. Reject estimates contaminated by rating clamping or absent comparison sales; smooth valid estimates with **25% new / 75% old**.

Choose desired rating growth:

| Own rating | Desired growth \(g\) | Full-fulfilment price ceiling |
|---|---:|---:|
| Below 2.5 | +0.006/tick | 96% of estimated zone average |
| 2.5–4.3 | +0.001/tick | 106% |
| Above 4.3 | 0/tick | 108% |

The general ceiling is \(p_{\rm rating}=\hat A[1+(b-g)/0.05]\). Use a further **1% haircut** while the estimate is uncertain.

Let \(a\) be sustainable units available per tick, including a controlled drawdown of inventory. Define:

\[
p_{\rm margin}=(R+c_{\rm eff})/2,\qquad
p_{\rm clear}=R\left(1-\frac{a}{1.5N}\right).
\]

Set the integer price approximately to:

\[
p=\left\lceil
\max\left(c_{\rm eff}+1,\ p_{\rm clear},\
\min(p_{\rm margin},p_{\rm rating})\right)
\right\rceil.
\]

Thus supply shortage overrides the rating ceiling: raising price can be less damaging than repeated stockouts. If persistent competition makes profitable sales incompatible with rating maintenance, reduce procurement instead of buying a permanent loss.

For a genuine monopoly, discard the zone-average ceiling because its comparison term is zero. Change price at most **once every 3 ticks**, except immediately after a supply failure; limit ordinary changes to **2 currency units**.

**Supply and contracts**

Use **12-tick startup contracts**, then **32-tick contracts**, always respecting the actual maximum duration. Longer contracts improve acquisition cost but immobilize cash and make demand mistakes expensive.

- Forecast sales over the next **8 ticks**.
- Target stock of **2 ticks of sales**, capped at **35% of shelf capacity**.
- While below target, procure **105% of forecast sales**.
- At target, procure **100%**.
- Above target, reduce orders enough to return to target over **8 ticks**.
- If the shelf cannot hold two ticks, use the smaller feasible buffer and explicitly check delivery-before-shopping overflow.

Rank suppliers by:

\[
\frac{\text{offered price}\times D}
{\text{expected delivered ticks}}
+\text{expected shortage cost per delivered unit}.
\]

Start at list price. If a necessary order fails to activate at its first expected activation, replace its capacity through another supplier; permit premiums in **1-unit increments**, with a normal ceiling of **8% over list price**. A higher offer does not solve capacity already occupied by active contracts.

Split uncertain orders into chunks of at most **25% of the supplier’s published capacity**, because whole-order activation makes large requests brittle. Once reliable capacity is established, consolidate to reduce contract count.

Renew early enough that the replacement’s **first delivery follows the old contract’s last delivery**. Account for the two-tick signing delay and the missing delivery inherent in each contract; do not renew mechanically at “duration minus one.”

Do not repeatedly sign overlapping capacity merely because a supplier is cheap. Cancel when:

\[
\text{refund now}+\text{value of freed shelf/cash}
>
\text{expected value of keeping the contract}.
\]

For a queued contract, use its actual cancellation value; the rules do not justify assuming a particular queued-contract refund. Never allow a known hopeless queue position to expire through inattention.

**Last 50 ticks**

Replace the normal duration with the exact delivery horizon needed. If signing at tick \(T\) and wanting deliveries through tick \(E\), use **\(D=E-T\)**, subject to the duration cap; this delivers from \(T+2\) through \(E\).

Reduce the stock target linearly from **2 ticks at 50 remaining to zero at 5 remaining**. Purchase only when expected sales plus terminal inventory value exceed the contract’s full prepaid cost.

Compare keeping each live contract against its cancellation value. Existing stock has terminal value \(c_0\), so do not dump it below \(c_0\) merely to report more revenue. In the final few ticks, optimize immediate margin using inventory’s \(c_0\) opportunity cost; rating has almost no remaining value.

**Opponent modelling**

Maintain per-team estimates of auction aggressiveness, available purchasing cash, store customer share, and likely procurement appetite. Update these from public cash, ownership, closing prices, and observed bidding; public cash changes are clues, not unique evidence of contracts because sales also change cash.

Use **20-tick trends**, not single observations. When competitors appear cash-starved, test a **1-unit price increase**; when our rating falls despite full fulfilment, lower the estimated competitive price and respond. Predict supply congestion from aggregate demand and our own activation experience without assuming hidden rival contracts are visible.

**2. Aggressive alternative: “Capacity Fortress”**

**Core idea:** Buy a serviceable store cheaply and acquire reliable supplier capacity immediately. Active contracts cannot be displaced, so an early, financed supply position can beat a sniper who wins an expensive store and subsequently queues for stock.

Concrete rules:

- Target **one store**, preferring strong population per expected purchase price and sufficient shelves.
- Normal first-store cap **30% of cash**; second-store cap **0%**.
- Place a modest opening bid **2 seconds before closing** and snipe any necessary increase near **100 ms**. Apply the same anti-DNQ escalation as above.
- Start with **50-tick contracts**, capped by the server’s actual duration limit.
- Commit at most **65% of post-auction cash** initially; retain **10% of post-auction cash** as emergency liquidity.
- Lock only capacity the store can profitably sell: planned procurement cannot exceed **103% of sustainable sales**, and inventory target is **3 ticks**, capped at **40% of shelves**.
- Split across **two suppliers** when practical. Offer up to **6% above list**, using valid integer prices, only where activation evidence suggests this helps.
- Renew with delivery continuity. Do not expect a renewal to inherit the active contract’s priority.
- Price at the margin optimum, capped near **106% of estimated zone average**; use **98%** while rating is below **2.5**.
- Stop extending long commitments with **50 ticks remaining**; compare cancellations against remaining sales and salvage value.

This beats a careful sniper when procurement access is the binding constraint. It fails if it buys excess capacity or mistakes early activation for a permanent entitlement.

**3. Aggressive alternative: “Zone Pincer”**

**Core idea:** Acquire two stores sharing a valuable zone. Two initial ratings of 3 give the pair a combined rating weight of 6, and coordinated pricing can pressure a lone rival’s rating while retaining customers across both stores.

Concrete rules:

- Target **two overlapping stores**; prefer a pair where at least **60% of their combined forecast customers** come from shared zones.
- First-store normal cap **40% of cash**; second-store cap **35% of remaining cash**.
- Require the pair to preserve **12 ticks of combined procurement plus 3,000 cash**. Value the pair jointly, including cannibalization; never add two standalone valuations.
- In sequential auctions, bid for the first store only if at least **two plausible partners remain**, unless it is independently worthwhile.
- In parallel auctions, bid for the intended pair using mixed timing and explicitly simulate descending-price settlement. Avoid unrelated backup bids that could consume the second slot.
- Open at **94% of estimated competitive zone average**, subject to price exceeding effective procurement cost by at least **2**.
- Maintain that pressure for at most **60 ticks**. Continue only while combined operating profit remains positive and customer share improves.
- End the pressure phase early when both ratings exceed **4.0**, or our estimated combined customer share reaches **75%**.
- Then move toward the margin optimum with a **106% zone-average ceiling**. Re-enter pressure only after an estimated share loss of **10 percentage points** over **20 ticks**.
- Use **20-tick contracts**, a **2.5-tick stock target**, and procurement of **108% of expected sales while filling the buffer**, then **100%**.
- Normally pay at most **4% above supplier list**. Supply both stores reliably before extending the price campaign.
- During the final **30 ticks**, stop spending for rating growth; optimize each store’s remaining margin and inventory salvage.

The advantage is customer-weight concentration and coordinated pressure. A cheap price alone does not accelerate ratings when only our stores sell at the same price; the attack needs competing sales at higher prices, and the pair must earn enough to pay for its extra store.

[
  {
    "name": "Adaptive Compounder",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 55,
    "second_store_max_bid_pct_of_cash": 20,
    "bid_timing": "last_moment_snipe",
    "valuation": "Cap at 25% of scenario-weighted incremental remaining operating profit; ownership scenarios weighted 20/50/30; include cannibalization, financing, contract delivery losses and terminal salvage.",
    "prefers": "multi_zone",
    "parallel_plan": "Bid on at most 2 lots; simulate descending-bid settlement; every affordable winning combination must preserve startup procurement cash.",
    "anti_dnq": "First-store cap rises to 75% when remaining stores <= 1.5 times storeless teams, 90% when <= storeless teams, and cash minus 1000 on final viable opportunity; danger-phase bid at 1200 ms remaining.",
    "price_rule": "ceil(max(effective_cost+1, R*(1-available_units/(1.5*customers)), min((R+effective_cost)/2, rating_ceiling))); normal updates every 3 ticks, maximum 2 currency units.",
    "price_vs_zone_avg_pct": 106,
    "rating_play": "Target growth 0.006 below rating 2.5, 0.001 through 4.3, and 0 above 4.3; full-fulfilment ceilings 96%, 106%, 108%; monopoly ignores comparison ceiling.",
    "contract_duration_ticks": 32,
    "roll_contracts": true,
    "supplier_choice": "Lowest expected delivered cost including activation risk; uncertain chunks <=25% of supplier capacity; startup duration 12.",
    "supplier_premium": "Start at list; increase by 1 currency unit only when useful; normal ceiling 8% over list.",
    "buffer_vs_expected_sales_pct": 200,
    "endgame": "Taper buffer from 2 ticks at 50 remaining to 0 at 5; match duration to final delivery; compare keeping contracts against cancellation; value unsold stock at lowest list price.",
    "edge": "Preserves working capital, prices from inferred competition, and explicitly accounts for missing contract deliveries and DNQ risk."
  },
  {
    "name": "Capacity Fortress",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 30,
    "second_store_max_bid_pct_of_cash": 0,
    "bid_timing": "mixed",
    "valuation": "Standalone sustainable operating profit with supplier access and shelf constraints; auction spend capped at 30% normally.",
    "prefers": "cheap",
    "parallel_plan": "Choose one primary lot; avoid multiple affordable wins; use backup lots only when settlement remains acceptable.",
    "anti_dnq": "Escalate first-store cap to 75%, then 90%, then cash minus 1000 using remaining-store thresholds; early danger-phase participation.",
    "price_rule": "Margin optimum capped at 106% of estimated zone average; 98% while rating <2.5; raise price when sustainable supply cannot fulfil demand.",
    "price_vs_zone_avg_pct": 106,
    "rating_play": "Use reliable fulfilment to sustain ratings; rebuild below 2.5 with a 98% competitive-price ceiling.",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Acquire sustainable active capacity immediately; preferably 2 suppliers; initial commitments <=65% of post-auction cash; no speculative excess capacity.",
    "supplier_premium": "Up to 6% over list, using integer offers, where activation evidence supports it.",
    "buffer_vs_expected_sales_pct": 300,
    "endgame": "Stop extending 50-tick commitments at 50 remaining; shorten to remaining delivery horizon; cancel when refund exceeds remaining economic value.",
    "edge": "Secures active supply before cash-poor auction winners compete for remaining capacity."
  },
  {
    "name": "Zone Pincer",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 40,
    "second_store_max_bid_pct_of_cash": 35,
    "bid_timing": "mixed",
    "valuation": "Joint incremental pair value including cannibalization; prefer >=60% of combined forecast customers in shared zones; preserve 12 procurement ticks plus 3000 cash.",
    "prefers": "largest_population",
    "parallel_plan": "Bid for an overlapping pair; simulate descending-bid settlement; avoid unrelated bids that could occupy the second slot.",
    "anti_dnq": "If pair acquisition becomes unlikely, buy an independently viable single store; apply 75%, 90%, then cash-minus-1000 first-store escalation.",
    "price_rule": "Pressure at max(effective_cost+2, 94% of estimated zone average) for <=60 ticks while profitable and gaining share; then margin optimum capped at 106%.",
    "price_vs_zone_avg_pct": 94,
    "rating_play": "Stop pressure when both ratings >=4.0 or combined share >=75%; reconsider after a 10-percentage-point share loss over 20 ticks.",
    "contract_duration_ticks": 20,
    "roll_contracts": true,
    "supplier_choice": "Reliable capacity for both stores before price pressure; procure 108% of forecast sales while filling buffer, then 100%.",
    "supplier_premium": "Normally at most 4% over list.",
    "buffer_vs_expected_sales_pct": 250,
    "endgame": "End rating investment at 30 remaining; optimize remaining margins, exact delivery horizons, cancellation values and stock salvage.",
    "edge": "Concentrates two stores' rating weights in shared zones and uses coordinated profitable price pressure against a lone incumbent."
  }
]