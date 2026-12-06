A typical AI-designed rival will value stores mainly by population, try to buy one or two cheaply, and price near the static monopoly optimum or just below the rating penalty threshold. It will use long contracts from cheap suppliers, but often mishandle prepaid working capital, activation delays, parallel-auction fallback, and the value of inventory at the finish.

**My main bot: Adaptive Merchant.** Its priorities are admission, reliable supply, then profitable market share. The rules do not imply a universally winning strategy without knowing populations, capacities, and opponents; the following is the policy I would enter.

Use these definitions:

- \(H=500\), replaced by the actual match length; \(h=H-t\).
- \(c_0=\) lowest supplier list price; \(R=3\times\) mean list price.
- \(C=\) current cash; \(K_i=\) store shelf capacity.
- \(N_i=\) predicted customers across the store’s zones.
- \(d_i(p)=\) willingness calculated with the server’s nested rounding, separately for each zone.
- \(a=\) offered supplier price. An immediately activated duration-\(D\) contract has effective delivered cost **\(aD/(D-1)\)**, before overflow. At \(D=50\), that is \(1.0204a\).

### 1. Adaptive Merchant

**Auction valuation and caps**

Estimate competition at the *end* of the auction, not merely current ownership. Let \(U\) be teams without a store, \(O\) teams with one, and \(L\) remaining stores. Initially assign each unallocated store ownership probability

\[
\pi=\min\left(1,\frac{U+0.25O}{L}\right).
\]

For each candidate, estimate its customers using existing competitors plus \(\pi\) times remaining competing stores, initially assigning everyone rating 3. Recalculate both of our stores when evaluating a second purchase: overlapping zones create cannibalization.

Estimate sustainable operating profit \(\Pi(S)\) for portfolio \(S\), using the pricing and supply rules below, shelf limits, and affordable contracts. Define:

\[
V_i=0.70H\,[\Pi(S\cup\{i\})-\Pi(S)].
\]

That 30% haircut covers uncertain competition and supply. No resale value enters the calculation.

Normal bid caps:

\[
B_1=\min(0.55C,\ 0.35V_i,\ C-W),
\]

\[
B_2=\min(0.20C,\ 0.25V_i,\ C-W),
\]

where \(W=\max(8{,}000,\ 8\sum_i a_iq_i)\) is working capital for roughly eight paid supply ticks. If a candidate cannot support a sensible startup at this reserve, reduce its planned throughput and revalue it.

Prefer **high population per expected competing rating point**, with multi-zone coverage as a useful diversification benefit. A large shelf matters when it enables a buffer; empty capacity has no intrinsic value.

**Timing and auction format**

- **SEQUENTIAL:** Normally submit one bid at our cap, scheduled at deadline minus \(\max(80\text{ ms}, RTT_{99}+30\text{ ms})\). Treat it as invisible only if the expected arrival actually falls after the last observed broadcast poll.
- Use the **full willingness-to-pay cap**, rather than visible best plus one, when expecting simultaneous snipers. An extra dollar over stale information is not protection.
- **ZONE_PARALLEL:** Build bids as a portfolio before submitting them. For every pair of our outstanding bids, require either:
  1. their sum exceeds \(C\), so cash makes winning both impossible; or
  2. both stores are desirable together and their combined price leaves the required working capital.
- A useful conditional single-store basket is several bids **strictly above \(C/2\)** on acceptable stores. Any one win makes every other bid unaffordable. This is only sensible when each store individually justifies that price.
- Include earlier bids that could still win through fallback in these checks. Never treat being outbid as equivalent to having withdrawn.

**Anti-DNQ**

As long as we have no store:

- If \(L\le1.5U+2\), raise the normal cash ceiling from **55% to 75%**.
- If \(L\le U+2\), raise it to **95%**, and prioritize admission over the ordinary valuation discount.
- In this emergency phase, begin bidding **2 seconds before closing**, retaining time for cooldown and a retry. Keep at least **5% of cash** for a small initial supply program.
- Do not pass an acceptable store in the emergency phase merely to pursue a better later store.

This substantially reduces DNQ risk; no finite bid cap or timing policy can guarantee admission against arbitrary competitors.

**Pricing**

For adequately stocked stores, the static starting point is

\[
p_M=\frac{R+c_{\mathrm{eff}}}{2}.
\]

For example, \(R=65.6\), \(a=20\), and \(D=50\) give \(p_M\approx43\).

The rating equation gives a much more useful competitive control law. With full fulfilment, a desired rating gain \(g\) requires approximately

\[
p=A(1.08-20g),
\]

where \(A\) is the relevant sales-weighted zone average. Set

\[
g=\operatorname{clip}\left(\frac{4.5-r}{100},0,0.012\right).
\]

Thus the competitive price ceiling is:

| Our rating | Desired gain/tick | Price ceiling versus zone average |
|---|---:|---:|
| 3.0 | 0.012 | 84% |
| 4.0 | 0.005 | 98% |
| 4.5 or higher | 0 | 108% |

These are ceilings, not mandatory discounts. Ignore this ceiling where fewer than two stores sell and the competitive price term is absent.

Let \(p_F\) be the lowest integer price whose predicted willingness fits both current available inventory and sustainable supply, including permitted buffer drawdown. Then choose the better neighboring integer around

\[
p=\max\left(p_F,\ c_{\mathrm{eff}}+2,\ \min(p_M,p_{\mathrm{rating}})\right).
\]

Evaluate actual rounded demand when choosing the integer. Supply feasibility overrides the rating target: promising cheap goods that cannot be delivered destroys rating faster than modestly expensive goods.

**How to estimate the hidden zone average**

Do not assume rival prices are observable. On an unclipped rating update, subtract the fulfilment contribution \(f\) from the observed rating change:

\[
\widehat A_{\mathrm{eff}}
=\frac{p}{1-(\Delta r-f)/0.05}.
\]

For a multi-zone store, this estimates a sales-weighted **harmonic effective average**, sufficient for the aggregate price term. Reject observations affected by rating clamps or an absent competitive term; smooth valid estimates with **EWMA weight 0.25**.

If customer counts or rival ratings are not exposed, fit demand from our own fully stocked sales observations. Treat stockout observations as censored lower bounds, not measurements of total demand.

**Supply and contracts**

- Set prices immediately upon acquiring a store, before play can sell goods for zero.
- Target recurring deliveries equal to predicted sales, **not sales plus a permanent percentage surplus**.
- Hold an after-shopping safety buffer
  \[
  B=\min(q,\max(0,K-q)),
  \]
  meaning up to **one tick of sales**. Restore a buffer shortfall over **10 ticks**.
- Use **50-tick contracts once affordable**. At startup choose
  \[
  D=\min\left(50,h,\left\lfloor\frac{0.65C}{\sum_i a_iq_i}\right\rfloor\right).
  \]
  Prefer \(D\ge6\); if that is unaffordable, reduce throughput and raise price. Never buy duration 1.
- Split meaningful demand into roughly **five tranches**. Stagger renewals as working capital permits, rather than making the entire supply book expire together.
- Schedule replacements against actual activation and expiry observations. A replacement must account for the two-tick signing-to-first-delivery delay and whether the old contract still occupies capacity during activation.
- Diversify substantial demand across **two suppliers**, preferably with no supplier providing more than **60%**.

Choose suppliers by expected cost **per usable delivered unit**, including queue delay and overflow, not list price alone. Start at list price; after an observed priority loss, increase by **1 per unit**. Normally stop at **list +3** or **65% of our selling price**, whichever is lower.

A higher offer cannot displace active capacity. If capacity is occupied, change supplier, wait for a known release, or reduce demand.

Do not let unsuccessful queues rot. If a contract misses its expected activation tick and there is no credible release within the next **two ticks**, cancel it using the actual quoted refund and reassess.

Do not routinely cancel active contracts to chase small price changes. Compare the value of retaining future deliveries and terminal cancellation value against the immediate refund and replacement cost; the 20% cancellation haircut is real.

**Last 50 ticks**

- Reduce the inventory buffer linearly from one tick at \(h=50\) to zero at \(h=10\).
- Blend the rating price ceiling toward the profit price with weight
  \[
  \lambda=\operatorname{clip}((h-10)/40,0,1).
  \]
  At ten ticks remaining, stop paying for rating recovery.
- Normally restrict new duration to \(D\le h\). Approve any late contract only if expected sales revenue, terminal inventory value, and terminal cancellation value exceed its entire prepaid cost.
- At \(h=2\), a duration-2 contract can still be worthwhile: it buys at most one delivery for **\(2a\) per unit**. At \(h<2\), sign nothing.
- At the final tick, choose the integer price maximizing
  \[
  (p-c_0)\min(I,d(p)).
  \]
  Remaining inventory already scores \(c_0\); dumping below that price destroys value.
- Do not mechanically cancel everything at the finish. Live cancellation value already counts toward score.

**Opponent modelling**

Maintain per-team estimates of first/second-store bid caps, bidding latency, tendency to buy two stores, and zones contested. Use closing prices and public cash to update those estimates, but treat cash changes as mixtures of trading revenue, procurement, and refunds—not exact revelations of contracts.

Use our fulfilment, rating residuals, and supplier acceptance history to estimate competitor pricing pressure and supplier congestion. Increase conservatism when the evidence is weak; do not pretend to reconstruct all hidden rival inventories.

### 2. Aggressive alternative: Cap Breaker

**Core idea:** Buy a strategically strong store with a bid a 60%-capped sniper is mathematically unable to beat, then exploit its customer base. This works best when a standout store is worth substantially more than the auction premium.

Concrete rules:

- Target **one top-quartile store** by projected profit, preferably in a lightly contested zone.
- Against identified capped rivals, calculate
  \[
  b=1+\max_j\lfloor0.60C_j\rfloor.
  \]
  With everyone at 100,000, bid **60,001**.
- Submit at **1 second into the round**. This wins against the specified cap without needing to win a latency race.
- Require \(b\le75\%C\), \(b\le50\%V_i\), and sufficient startup capital. Do not make this jump on a mediocre store.
- In parallel auctions, use several qualifying bids above \(C/2\) as an exclusive basket. Every possible winning lot must independently justify the commitment.
- Buy a second store only for **at most 15% of remaining cash**, with positive incremental value.
- Anti-DNQ ceiling: **98%**, activated under the main bot’s scarcity trigger. That last 2% funds a deliberately tiny startup.

Operate at **at most 107% of inferred zone average** when rating is at least 3.5; below 3.5, cap price at **98%**. Also apply the monopoly-price and inventory-feasibility limits.

Bootstrap with **8-tick contracts**, extending to **50** when affordable. Keep a **0.5-tick buffer**; pay up to **list +2**, capped at **65% of selling price**. Use the main bot’s terminal policy.

Its advantage is auction certainty against a known cap and access to unusually productive locations. Its weakness is equally concrete: **60,001 is wasted money if comparable stores later sell cheaply.**

### 3. Aggressive alternative: Capacity Raider

**Core idea:** Spend less on property and more on priority supply, then turn reliable fulfilment and lower prices into rising customer share. This attacks the careful sniper’s operating assumptions rather than its auction timing.

Concrete rules:

- Target **one cheap store with a large shelf**, preferably serving multiple zones.
- Normal first-store cap: **35% of cash** and **30% of \(V_i\)**. Buy no second store.
- Snipe normally; use a **95% emergency admission ceiling** only when scarcity demands it. An emergency expensive win forces a return to the main bot’s conservative supply policy.
- At the first permitted playing opportunity, submit supply offers at **list +3**. Increase to **list +5** after demonstrated priority losses, but never above **70% of the planned selling price**.
- Concentrate purchases on suppliers showing accessible capacity. High bids cannot evict existing active contracts.
- Initially procure approximately **115% of present predicted sales**, but only while building a buffer or supporting a credible increase in sales. Reduce recurring procurement to expected sales once the buffer is full.
- Aim for **50-tick active contracts**, using the same affordability constraint and a minimum **8-tick startup** when feasible.
- Hold up to **two ticks of sales** as a buffer, limited by shelf space. Never buy denial inventory that will simply overflow.

For the first **300 ticks**, while rating is below **4.8**, use

\[
p=\max\left(p_F,\ c_{\mathrm{eff}}+3,\ 
\min\left(p_M,0.88\widehat A_{\mathrm{eff}}\right)\right).
\]

At full fulfilment, actually achieving 88% of the zone average produces approximately **+0.010 rating per tick**. The store’s own sales influence that average, so this is a feedback target, not a guaranteed achievable discount.

At rating 4.8, or after tick 300, switch the competitive ceiling to **106%**. If the stock buffer falls below **0.5 tick**, immediately raise price to restore feasible demand instead of defending the discount.

This can beat a tight sniper by capturing capacity when its contracts lapse and then taking rating share. It loses its special advantage when supply is plentiful or competitors already have long active contracts; in those conditions, stop paying unnecessary premiums.

The JSON’s first-store percentages are **absolute emergency ceilings**; normal caps are specified in `valuation`. Buffer percentages mean safety stock relative to one tick of expected sales, not recurring overordering.

[
  {
    "name": "Adaptive Merchant",
    "stores_targeted": "1 mandatory; 2 only with profitable incremental value",
    "first_store_max_bid_pct_of_cash": 95,
    "second_store_max_bid_pct_of_cash": 20,
    "bid_timing": "mixed",
    "valuation": "V=0.70*H*incremental sustainable operating profit per tick. Normal first cap=min(55% cash,35% V,cash-W); second=min(20% cash,25% V,cash-W). W=max(8000,8*offered-price-weighted daily supply cost).",
    "prefers": "uncontested_zone",
    "parallel_plan": "Check every possible winning pair: combined bids must exceed cash or leave working capital and form a profitable portfolio. Conditional single-store baskets require each bid >50% cash.",
    "anti_dnq": "With no store, increase ceiling to 75% when remaining stores<=1.5*storeless teams+2; to 95% when remaining stores<=storeless teams+2. Start emergency bidding 2000 ms before close.",
    "price_rule": "g=clip((4.5-rating)/100,0,0.012); p=max(feasible-demand price,effective cost+2,min((R+effective cost)/2,A*(1.08-20*g))). Evaluate neighboring integers with exact rounded demand.",
    "price_vs_zone_avg_pct": "84 at rating 3; 98 at rating 4; 108 at rating>=4.5, subject to cost, demand and monopoly-price limits",
    "rating_play": "Target 4.5; infer effective zone average from unclipped rating residuals with EWMA weight 0.25.",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Lowest expected cost per usable delivered unit; two suppliers where practical; maximum 60% dependence on one; five staggered tranches.",
    "supplier_premium": "Start +0; increase by 1 after priority losses; normal cap min(list+3,65% of selling price).",
    "buffer_vs_expected_sales_pct": 100,
    "endgame": "Reduce buffer over final 50 ticks; eliminate rating-recovery pricing by final 10; normally D<=ticks remaining; sign only positive terminal-value contracts; final price maximizes (p-c0)*sales.",
    "edge": "Admission protection, cash-aware supply, hidden-price inference, and exact terminal valuation."
  },
  {
    "name": "Cap Breaker",
    "stores_targeted": "1 premium store; optional cheap second",
    "first_store_max_bid_pct_of_cash": 98,
    "second_store_max_bid_pct_of_cash": 15,
    "bid_timing": "early_jump",
    "valuation": "On a top-quartile store, bid 1+max floor(60% of identified capped rivals' cash); require <=75% own cash, <=50% V, and adequate startup capital. At equal starting cash, bid 60001.",
    "prefers": "uncontested_zone",
    "parallel_plan": "Use individually justified bids above 50% cash as a mutually exclusive first-store basket; audit fallback eligibility.",
    "anti_dnq": "Use 98% ceiling under remaining-stores<=storeless-teams+2 scarcity; preserve 2% cash for small initial contracts.",
    "price_rule": "Use min(monopoly price,107% inferred average) at rating>=3.5; use 98% average below 3.5; enforce supply feasibility and effective-cost+2 floor.",
    "price_vs_zone_avg_pct": "107 normally; 98 below rating 3.5",
    "rating_play": "Preserve initial rating cheaply; recover only below 3.5.",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Bootstrap with 8-tick contracts, extend to 50 when affordable; choose accessible low-cost capacity.",
    "supplier_premium": "Up to list+2, never above 65% of selling price.",
    "buffer_vs_expected_sales_pct": 50,
    "endgame": "Apply Adaptive Merchant's final-50-tick buffer reduction, terminal-value procurement test, and salvage-aware final pricing.",
    "edge": "A 60001 opening bid beats a strict 60000 sniper cap without relying on deadline latency."
  },
  {
    "name": "Capacity Raider",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 95,
    "second_store_max_bid_pct_of_cash": 0,
    "bid_timing": "mixed",
    "valuation": "Normal first cap=min(35% cash,30% V); prefer large shelves and leave capital for supply. Emergency expensive acquisition switches operations to Adaptive Merchant.",
    "prefers": "multi_zone",
    "parallel_plan": "Bid on one selected lot; preserve procurement cash instead of risking multiple wins.",
    "anti_dnq": "Raise first-store ceiling to 95% when remaining stores<=storeless teams+2; begin bidding 2000 ms before close.",
    "price_rule": "Until tick 300 and rating 4.8, p=max(feasible-demand price,effective cost+3,min(monopoly price,88% inferred average)); afterward use 106% average ceiling. Raise price immediately if buffer<0.5 tick.",
    "price_vs_zone_avg_pct": "88 during expansion; 106 during harvest",
    "rating_play": "Target 4.8; an achieved 88% average price with full fulfilment yields approximately +0.010 rating per tick.",
    "contract_duration_ticks": 50,
    "roll_contracts": true,
    "supplier_choice": "Secure accessible capacity at the first playing opportunity; bootstrap with at least 8 ticks when affordable, extend to 50; target capacity releases without assuming active contracts can be displaced.",
    "supplier_premium": "Start list+3; escalate to list+5 after priority losses; absolute ceiling 70% of planned selling price.",
    "buffer_vs_expected_sales_pct": 200,
    "endgame": "Stop expansion by tick 300; remove unnecessary premiums when capacity is plentiful; run down buffer over final 50 ticks and apply terminal-value procurement and pricing.",
    "edge": "Converts early capital and priority supply into reliable fulfilment, rising rating, and customer share."
  }
]