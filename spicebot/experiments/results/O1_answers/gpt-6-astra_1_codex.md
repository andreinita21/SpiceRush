A typical AI-designed rival will favor large or multi-zone stores, bid late with a fixed cash cap, and price near a simple profit optimum. It will maintain rolling supply contracts, but often underestimate prepaid working capital, activation delays, rating damage from shortages, and the risk of leaving the auction without a store.

**1. Main bot: Adaptive Survivor**

I would enter this bot. Its priorities are **avoid DNQ → secure productive supply → maximize net worth**, with the second store treated as an investment rather than a requirement.

No policy can guarantee winning an auction against arbitrary opponents. Likewise, the two aggressive alternatives below beat the described sniper under identifiable conditions; neither universally dominates it.

**Store valuation and auction budgets.** Let:

- \(H\): playing ticks remaining; initially approximately 500.
- \(v\): lowest supplier list price, used for terminal inventory valuation.
- \(R=3\bar c\): demand intercept.
- \(a_i=1.5\sum_{z\in i}P_z/n_z\): approximate store demand coefficient at equal ratings.
- \(n_z\): forecast number of owned stores in zone \(z\), including the proposed purchase.

Forecast each other unsold store as eventually owned with probability

\[
\theta=\min\left(1,\frac{N_{\text{storeless}}+0.25N_{\text{one-store}}}
{\max(1,N_{\text{unsold stores}})}\right).
\]

Use actual ownership plus these fractional future competitors. This values a multi-zone store through its reachable population, without paying a separate “multi-zone premium.”

For valuation, use a conservative effective procurement cost \(c_e=1.06c\), where \(c\) is the likely delivered supplier price. For every integer retail price \(p<R\), estimate

\[
q_i(p)=\min\left[
a_i(1-p/R),\
\frac{\text{shelf}_i}{3},\
0.85S\frac{a_i}{\sum_j a_j}
\right],
\]

where \(S\) is total supplier capacity and the denominator covers forecast operating stores. The capacity allocation is a planning assumption, updated once actual procurement succeeds or fails.

Calculate portfolio operating profit

\[
\Pi=\sum_i q_i(p_i)(p_i-c_e).
\]

For a second store, recompute the whole portfolio: **subtract sales cannibalized from the first store**. My store value is

\[
V_i=0.65(H-4)\left(\Pi_{\text{with }i}-\Pi_{\text{without }i}\right).
\]

Reserve \(W_i=12cq_i+2{,}000\) cash for startup procurement and liquidity. Ordinary bid caps are:

- **First store:** \(\min(V_i,45\%\,C,C-W_i)\).
- **Second store:** \(\min(V_i,20\%\,C,C-W_{\text{portfolio}})\).
- Skip an ordinary purchase with a nonpositive cap.

These are caps, not bids. A 60,000 store is justified only by roughly 60,000 more eventual net worth than the cheaper alternative—not by impressive population alone.

**Bidding mechanics.**

- Maintain server-clock and request-latency estimates. Send the final bid at deadline minus **p99 request latency plus 30 ms**; with 100 ms latency, that is approximately **130 ms before closing**.
- Prefer sending after the predicted final broadcast, but only when the request can still arrive reliably.
- Make no other bid attempt during the preceding **650 ms**. Rejected attempts consume the same cooldown.
- Never submit a raise while already leading.
- Estimate rivals’ closing-bid distributions from previous rounds, normalized by their cash immediately before each auction. Treat unobserved losing bids as unknown, not zero.
- For ordinary purchases, choose the integer bid maximizing
  \[
  \widehat{\Pr}(\text{win at }b)(V_i-b)
  \]
  within the cap and above the visible leader. Initially use a broad uniform rival ceiling model from zero to **60% of their cash**, then replace it with observations.

In **SEQUENTIAL**, continually rerank the remaining stores and update competitors’ remaining slots. Do not wait for a particular ideal store if qualification is becoming scarce.

In **ZONE_PARALLEL**, exploit fallback by maintaining bids on several acceptable stores, but constrain the **sum of the two largest standing bids** to the permitted total auction spend. Every fallback acquisition must be acceptable; a losing bid is still a potential purchase. Once owning one store, limit all remaining exposure to the second-store budget.

**Anti-DNQ.**

Let \(U\) be remaining unsold stores and \(Z\) the number of storeless teams.

- When \(U\le1.5Z+2\), enter acquisition mode: first-store cap rises to **85% of current cash**, and choose a bid targeting **99% estimated win probability**, subject to that cap.
- In this mode, submit a serious bid approximately **2 seconds before closing**, preserving time to respond if overtaken. Do not place a token bid that merely makes us an unraisable leader.
- On the final viable opportunity, the cap becomes **100% of cash**, overriding profitability and working-capital requirements.
- In parallel rounds, enforce the aggregate spending constraint even in emergencies.

Given the classification rule, a qualified cash-poor round is preferable to DNQ.

**Pricing.**

Set a positive price immediately upon ownership, before any possible sale. For an unconstrained store,

\[
p_{\text{economic}}=\frac{R+c_e}{2}.
\]

For example, \(R=65.6\), supplier price 20, and a fresh 50-tick contract give \(c_e=20(50/49)=20.41\), hence an economic price near **43**.

Do not assume rival prices or zone averages are public. Infer the effective zone price from our own rating changes on ticks with positive sales, leftover stock, and an unclamped rating:

\[
A_t=\frac{p_t}{1-(\Delta r_t-0.004)/0.05}.
\]

For multiple zones, this is the sales-weighted harmonic effective average relevant to the rating equation. A zone with no price comparison contributes a zero price penalty. Smooth valid estimates with **25% new observation / 75% previous estimate**; do not invert a clamped rating change.

Define

\[
k(r)=
\begin{cases}
0.97,&r<2.5\\
1.02,&2.5\le r<4\\
1.06,&r\ge4.
\end{cases}
\]

Let \(p_{\text{clear}}\) be the lowest integer price whose predicted willing demand fits the inventory available for that shopping tick. Using the server’s rounding rules, choose

\[
p=
\max\left[
\lceil c_e+1\rceil,\
p_{\text{clear}},\
\min\left(\operatorname{round}(p_{\text{economic}}),\lfloor k(r)A_t\rfloor\right)
\right].
\]

Thus the normal competitive targets are **3% below, 2% above, or 6% above** the inferred average. At full fulfilment, their approximate rating changes are respectively **+0.0055, +0.003, and +0.001 per tick**.

The stock-clearing floor overrides the rating target during shortages. Repeated overrides trigger procurement changes; they are evidence that the planned sales rate is infeasible.

For a store whose zones have no other owned stores, omit the competitive-price cap. Its own price creates no relative-price penalty.

**Supply and contracts.**

- Target inventory after shopping: **three ticks of expected sales**.
- Forecast sales from willingness at the intended price, rather than blindly extrapolating stockout-limited sales.
- Order **105% of forecast sales** while below the buffer; return to **100%** when filled.
- Initially use at most **three suppliers**, with contract chunks no larger than **25% of a supplier’s capacity**. Small chunks reduce whole-quantity activation failures.
- Rank suppliers by
  \[
  c_{\text{effective}}=
  \frac{\text{offered price}\times D}
       {\text{expected deliveries before expiry}},
  \]
  incorporating observed queue delays. List price alone is insufficient.
- Prefer duration **50** once funded. During startup, choose the longest duration between **10 and 50** whose batch prepayment uses at most **70% of liquid cash**. If even ten ticks is unaffordable, reduce quantity and reprice.
- Offer list price initially where activation appears likely. For contested openings, use **list +1**, escalating to at most **list +2** only when margin supports it.
- A premium buys queue priority, not displacement of active contracts.
- Start renewal **two ticks before the old contract’s last expected delivery**. Allow for uncertain capacity-release ordering; the three-tick inventory buffer covers the transition.
- If a new contract remains queued for **two ticks**, cancel and reassess quantity, supplier and premium. Treat uncertain queued-contract refunds conservatively until actually received.
- Keep normally **12 or fewer live contracts**. Reserve renewal money as sales arrive instead of treating all receipts as spendable profit.

Cancel an active contract when its **incremental value of future deliveries** is below its cancellation refund. Do not count the refund as pure profit: the live contract already contributes cancellation value to net worth.

**Last 50 ticks.**

Cap each new contract’s duration at the remaining match horizon. Evaluate its full payment against expected sales proceeds, terminal inventory value, and any terminal cancellation value; explicitly count activation delay and lost deliveries.

During the last **10 ticks**, drop rating maintenance and optimize liquidation subject to inventory’s score value. With linear demand, the approximate price is

\[
p_{\text{end}}=
\max\left[p_{\text{clear}},\frac{R+v}{2}\right],
\]

checking adjacent integers with the exact demand rounding. Do not dump goods below \(v\).

Never buy duration 1. With two ticks left, a duration-2 contract can still be worthwhile, but its single delivery must justify paying for **two** delivery quantities. With fewer than two ticks left, sign nothing.

**Opponent modelling.** Track qualification urgency, remaining slots, normalized auction spend, bid timing, and which lots rivals pursue. Cash movements reveal liquidity and net spending, but do **not** uniquely identify procurement quantities, supplier choices, or retail prices. Infer competition’s pricing pressure through our own rating response, and supplier congestion through our own activation history.

**2. Aggressive alternative: Budget Breaker**

**Core idea:** obtain an exceptionally productive store by bidding just above the careful sniper’s hard ceiling, early enough that the sniper cannot win it at the deadline.

For a target store, bid

\[
b=\left\lfloor0.60\max_j C_j\right\rfloor+1,
\]

over eligible competitors, subject to **65% of our cash** and adequate startup funding. With everyone at 100,000, that means **60,001**. Submit approximately **1 second after the round opens**.

This attack only makes economic sense when the premium store’s projected extra profit over a likely cheap alternative exceeds the extra acquisition cost by **10,000**. Favor a high-population store that is the **only store serving its zone**, or whose competing stores are already unavailable. Do not mechanically spend 60,001 on an ordinary store.

Concrete operating rules:

- Target **one store**; second-store cap **10% of remaining cash**, only for a clearly profitable purchase.
- Preserve at least **12 ticks of procurement cost** after the ordinary first purchase.
- In parallel auctions, make the large jump on **one lot only**. Backup bids must fit the remaining aggregate budget.
- In exclusive zones, price at \((R+c_e)/2\); do not waste money cultivating relative rating.
- If competition appears, target **4% above** inferred zone average while rating is at least 3; target the average below 3.
- Hold **two ticks of inventory**.
- Use **20-tick startup contracts**, then **50**, with list-price procurement and at most **+1** for a contested opening.
- Apply Adaptive Survivor’s qualification emergency and terminal-value logic.

**Why it can beat the sniper:** a 60%-capped opponent cannot defeat 60,001 while still holding 100,000. The win comes from purchasing a materially better income stream, not from making the opponent lose an auction for its own sake.

**3. Aggressive alternative: Capacity Raider**

**Core idea:** buy a cheap store with substantial shelves, then use preserved cash to capture supplier capacity at activation boundaries and sell aggressively while rivals struggle to obtain supply.

Ordinary acquisition caps are **30% of cash for store one** and **10% for store two**. Favor cheap stores with enough reachable demand to sell the output, rather than buying a prestigious location.

At an observed or inferred supplier opening:

- Offer **list +2**, capped at **110% of list**.
- Target up to **75% of that supplier’s capacity**, submitted in chunks of at most **15% of its capacity**.
- Commit at most **80% of liquid cash** to the initial procurement batch.
- Prefer **50-tick contracts**, with a **20-tick minimum** when cash limits duration. Reduce quantity if necessary.
- Do not buy throughput that cannot be sold or stored. For each proposed batch, enforce
  \[
  (D-1)q\le
  \text{forecast sales during its delivery window}
  +\text{free shelf capacity}.
  \]
- Count no displacement benefit against already-active rival contracts.
- Stop paying the premium when two consecutive procurement batches activate promptly at list price.

Retail pricing targets **92% of inferred zone average** for the first **100 ticks**, or while rating is below **4.5**, with a floor of effective procurement cost **+2**. Thereafter target **102%** of average, capped by the economic optimum. The stock-clearing price remains an overriding floor: do not promise cheap goods that the captured capacity cannot fulfil.

At full fulfilment, an 8% discount produces approximately **+0.008 rating per tick**, versus +0.004 at the average. That can build customer share while competitors’ shortages erode theirs.

Hold **four ticks of inventory**. Acquire a second store only if it can profitably sell already-obtainable throughput; subtract cannibalization.

During the last 50 ticks, stop buying capacity for denial alone. Buy surplus for terminal inventory only if its retained value and strategic benefit exceed the payment loss. Even at the cheapest supplier, a fresh 50-tick contract whose entire output is retained loses one paid delivery’s cost: **50 quantities paid, at most 49 received**.

**Why it can beat the sniper:** auction cash savings fund longer, earlier supply commitments. The attack works when the raider captures otherwise-contested openings and has enough demand to monetize them; it fails if the sniper has already locked in sufficient active supply.

```json
[
  {
    "name": "Adaptive Survivor",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 100,
    "second_store_max_bid_pct_of_cash": 20,
    "bid_timing": "mixed",
    "valuation": "0.65*(H-4)*incremental portfolio operating profit; ordinary first cap 45%; reserve 12*c*q+2000; include future competition and own-store cannibalization",
    "prefers": "none",
    "parallel_plan": "Fallback bids on acceptable lots; sum of two largest standing bids must fit total auction budget; preserve procurement reserve outside qualification emergencies",
    "anti_dnq": "At U<=1.5*Z+2 raise first cap to 85%, target 99% estimated win probability and bid 2 seconds early; final viable opportunity permits 100%",
    "price_rule": "max(ceil(c_eff+1),p_clear,min(round((R+c_eff)/2),floor(k*A))); k=0.97 below rating 2.5, 1.02 from 2.5 to 4, 1.06 at 4+; omit A cap in exclusive zones",
    "price_vs_zone_avg_pct": [97, 102, 106],
    "rating_play": "Prioritize full fulfilment; infer effective average from unclamped fully stocked rating changes; smooth with alpha 0.25",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Lowest expected cost per actual delivery; at most 3 suppliers; chunks <=25% of supplier capacity; cancel and reassess after 2 queued ticks",
    "supplier_premium": "0 initially; +1 for contested openings; maximum +2 when profitable",
    "buffer_vs_expected_sales_pct": 300,
    "endgame": "From H=50 cap duration at H and value exact deliveries; last 10 ticks ignore rating and price near max(p_clear,(R+v)/2); never duration 1; no new contracts at H<2",
    "edge": "Qualification insurance, cash-aware procurement, inferred competitive pricing, and marginal portfolio valuation"
  },
  {
    "name": "Budget Breaker",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 100,
    "second_store_max_bid_pct_of_cash": 10,
    "bid_timing": "early_jump",
    "valuation": "Require target's projected profit advantage over cheap alternative to exceed extra auction cost by 10000; ordinary first cap 65%; preserve 12 ticks of procurement",
    "prefers": "uncontested_zone",
    "parallel_plan": "One primary jump at floor(0.60*maximum eligible rival cash)+1; backup exposure must fit remaining aggregate budget",
    "anti_dnq": "Same scarcity trigger as Adaptive Survivor; emergency cap 85%; final viable opportunity cap 100%",
    "price_rule": "Exclusive zones: round((R+c_eff)/2), raised if necessary to clear available stock; competitive zones: target 1.04*A at rating>=3 and A below 3, subject to economic cap and cost/stock floors",
    "price_vs_zone_avg_pct": [100, 104],
    "rating_play": "Exploit absence of relative-price penalty in exclusive zones; maintain full fulfilment; defend rating when competition arrives",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Reliable low-effective-cost suppliers; startup duration 20 then 50; renew 2 ticks before expected final delivery",
    "supplier_premium": "0 normally; maximum +1",
    "buffer_vs_expected_sales_pct": 200,
    "endgame": "Cap duration at remaining horizon; evaluate actual deliveries and terminal inventory; last 10 ticks use inventory opportunity cost v",
    "edge": "A 60001 opening bid defeats a hard 60%-of-100000 ceiling on an economically exceptional store"
  },
  {
    "name": "Capacity Raider",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 100,
    "second_store_max_bid_pct_of_cash": 10,
    "bid_timing": "mixed",
    "valuation": "Ordinary first cap 30%; prioritize cheap acquisition, usable shelves and demand sufficient to monetize captured throughput; second-store value includes cannibalization",
    "prefers": "cheap",
    "parallel_plan": "Broad inexpensive fallback bids with two-largest-bids budget constraint; retain cash for first procurement batch",
    "anti_dnq": "Same scarcity trigger as Adaptive Survivor; emergency cap 85%; final viable opportunity cap 100%",
    "price_rule": "Target 0.92*A for first 100 ticks or while rating<4.5; thereafter min(1.02*A,(R+c_eff)/2); always apply c_eff+2 and stock-clearing floors",
    "price_vs_zone_avg_pct": [92, 102],
    "rating_play": "Use fully supplied discounts to gain approximately 0.008 rating per tick at 8% below effective average",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Contest activation openings; target <=75% of a supplier in chunks <=15%; initial procurement <=80% of cash; duration 20-50; output must fit forecast sales plus shelves",
    "supplier_premium": "+2 capped at 110% of list; revert to list after 2 consecutive promptly activating list-price batches",
    "buffer_vs_expected_sales_pct": 400,
    "endgame": "At H<=50 stop denial-only purchases; require profitable sales or terminal retention; last 10 ticks price using inventory value v; never pay for unusable overflow",
    "edge": "Preserved auction cash secures active capacity and supports rating-building sales before rivals can obtain replacement supply"
  }
]
```