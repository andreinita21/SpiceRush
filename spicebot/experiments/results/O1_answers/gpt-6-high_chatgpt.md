# **The Spice Rush - Competitive Bot Strategy**

The objective is not simply to maximize store revenue. It is to maximize **final net worth across three rounds**, protect against DNQ, secure reliable supplier capacity, and exploit the rating system to take customers away from competitors.

## **1. What the typical AI-designed rival will do**

Most AI-designed bots will value stores by population and shelf capacity, bid near the auction deadline with a fixed cash percentage, set prices around the theoretical profit optimum, and purchase enough inventory to satisfy expected demand. Stronger implementations will add supplier premiums, renew contracts before expiry, and protect their ratings, but many will underestimate the financial cost of contracts, the strategic value of lowering opponents' ratings, and the risk of losing supply capacity permanently to an early competitor.

## **2. Winning bot: Atlas**

**Core idea:** Buy the highest-value combination of stores at the lowest defensible auction cost, secure supplier capacity before competitors, and dynamically optimize pricing for profit, customer share, and rating.

There are four particularly important mathematical facts.

| Mechanic                                                                       | Consequence                                                                     |
| ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
| A fully supplied store gains only +0.004 rating/tick at a neutral price        | Going from rating 3 to 5 takes 500 ticks                                        |
| A complete stockout costs -0.040 rating/tick, assuming positive willing demand | One stockout costs the equivalent of 10 fully supplied ticks of rating recovery |
| A 50-tick contract pays for 50 deliveries but provides at most 49              | Minimum contractual overhead is 2.04% per delivered unit                        |
| Stores have zero resale value                                                  | Auction spending must be recovered entirely from future operations              |

A fifth important point: **supplier premiums only determine priority among queued contracts. They cannot displace an ACTIVE contract.** Securing capacity at the beginning is therefore substantially more valuable than attempting to outbid an already established rival.

### **2.1 Auction: estimate actual earning power**

Do not rank stores by population alone. Evaluate the expected **incremental profit of the entire portfolio**.

Let:

- \\(H\\) = total playing ticks, normally 500
- \\(P_z\\) = population of zone \\(z\\)
- \\(S_s\\) = shelf capacity of store \\(s\\)
- \\(c_i\\) = supplier \\(i\\)'s list price
- \\(R=3\operatorname{mean}(c_i)\\)
- \\(K_i\\) = supplier \\(i\\)'s capacity per tick
- \\(N\\) = number of competing teams

Estimate the fraction of unauctioned stores likely to be sold:

\\[ f=\operatorname{clip}\left( \frac{2N-\text{stores already owned}} {\max(1,\text{stores remaining})},0.35,1 \right) \\]

For each zone, estimate the number of competing stores as the number already owned by rivals plus \\(f\\) times the unauctioned alternatives. For a first store with an initial rating of 3:

\\[ \hat C_s=\sum\_{z\in Z_s}\frac{P_z}{1+\hat n_z} \\]

Here, \\(\hat n_z\\) excludes the candidate store. This is an estimate of customers per tick, **not** of units sold.

Let \\(q\_{\max}\\) be the smaller of shelf capacity and realistically obtainable supplier throughput. At candidate price \\(p\\):

\\[ q_s(p)=\min\left(q\_{\max}, \operatorname{DemandExact}(p,\hat C_s,R)\right) \\]

`DemandExact` must reproduce both server rounding operations, rather than only applying the continuous approximation.

The theoretical short-run profit-maximizing price is:

\\[ p^\*=\frac{R+c\_{\text{effective}}}{2} \\]

If delivery capacity restricts sales, raise the price to ration demand:

\\[ p\_{\text{capacity}}= R\left(1-\frac{q\_{\max}}{1.5\hat C_s}\right) \\]

\\[ \boxed{p_0=\max(p^\*,p\_{\text{capacity}})} \\]

Evaluate nearby integer prices using exact demand rounding and choose the most profitable.

My initial conservative store valuation is:

\\[ \boxed{V_s=0.65(H-2)(p_0-c\_{\text{effective}})q_s(p_0)} \\]

The factor 0.65 is a 35% haircut for uncertainty in customer share, supplier availability, and operational losses. Recalibrate it with practice games.

For a second store, calculate the change in total portfolio profit, rather than its standalone value:

\\[ V\_{s\mid A}=0.65(H-2) \left[\Pi(A\cup\\{s\\})-\Pi(A)\right] \\]

This is essential when two stores share a zone, because some of the second store's customers come from the first.

**Store preferences:** A multi-zone store with substantial shelf capacity is generally attractive, but a store that becomes the only active seller in a populated zone can be even better. In the latter case, it captures all of that zone's customers and experiences no competitive zone-price rating penalty.

### **2.2 Auction bidding policy**

FIRST STORE - NORMAL CAP

# **72%**

Of current cash, subject to value and working-capital limits

SECOND STORE - NORMAL CAP

# **48%**

Of cash remaining after winning the first store

Use these actual bid caps:

\\[ B_1=\min(0.72C,\ 0.30V_s,\ C-W_1) \\]

\\[ B_2=\min(0.48C,\ 0.25V\_{s\mid A},\ C-W_2) \\]

Where \\(C\\) is current cash and initial working capital is reserved as:

\\[ W_1=8q_1c\_{\text{offer}} \\]

\\[ W_2=10(q_1+q_2)c\_{\text{offer}} \\]

These reserves are calculated from predicted demand and the actual supplier prices. They prevent winning two stores and then discovering there is insufficient capital to purchase useful contracts.

For example, with 100,000 starting cash, the normal first-store ceiling is 72,000. If winning it leaves 28,000, the second-store percentage cap is 13,440, before checking the reserve needed to operate both stores.

#### **SEQUENTIAL auction**

Use mixed timing:

1. On a low-competition lot, submit one competitive bid near 120-150 ms before closing.
2. On a highly valuable or strategically necessary lot, bid approximately 900 ms before closing, leaving enough time for a defensive second attempt.
3. If outbid and the 500 ms cooldown has expired, send the final defensive bid around 120-150 ms before closing.
4. Calculate timing using measured network latency and the observed 250 ms polling phase, with the highest priority on getting the bid accepted before the deadline.

For ordinary lots, bid near `currentBest + 1`; do not jump unnecessarily.

For valuable contested lots, use an estimated opponent terminal bid, learned from previous auctions, to decide whether a larger blind snipe is worthwhile. If a target is valuable enough and rivals appear to enforce 60% cash caps, bidding just over that level can be justified.

Never bid again while already leading; the server forbids it.

#### **ZONE_PARALLEL auction**

Treat parallel bids as conditional options, not independent guaranteed purchases.

Rank the available lots by incremental value, and then:

- Put the largest bid on the must-have store.
- Put smaller bids on one or two acceptable backup stores, preserving the intended settlement order.
- Ensure that if two bids succeed, both stores can be funded and are worthwhile together.
- With only one available slot, bid on multiple acceptable alternatives, knowing that only one can ultimately settle in your favor.

Because settlement processes descending top bids, **the largest bid should correspond to the store you most want to win**. Do not scatter equally large bids across mediocre lots.

A useful fallback plan is three bids of 48,000, 27,000, and 12,000 on three sufficiently valuable alternatives, provided the resulting purchases fit cash and slot limits. If the first target is lost, a backup may still settle.

#### **Anti-DNQ safeguard**

This overrides ordinary return-on-investment optimization.

Use the actual number of teams and auctionable stores, not the default-map count.

- If total stores are at most \\(1.4N\\), enter insurance mode immediately: aggressively secure the first acceptable store rather than waiting for an ideal one.
- If remaining stores divided by teams without a store falls below 1.2, bid earlier on the next acceptable opportunity.
- If remaining stores are no greater than the number of storeless teams, allow an emergency bid of up to **94% of current cash**, subject to keeping enough money for at least a minimal four-tick supply plan.
- If all remaining opportunities are poor, qualifying with a weak store is still preferable to DNQ.

The 94% level is an emergency exception, not the normal 72% cap. No bidding policy guarantees qualification against arbitrarily aggressive opponents, but this gives it explicit priority.

### **2.3 Pricing: profit optimization plus rating control**

For the default supplier-price environment, with \\(R\approx65.6\\), a supplier offer of 23 and a 50-tick contract gives:

\\[ c\_{\text{effective}}=23\frac{50}{49}\approx23.47 \\]

\\[ p^\*=\frac{65.6+23.47}{2}\approx44.54 \\]

So a price around **44-45** is a useful initial profit benchmark before applying competition and capacity corrections.

But I would not use a fixed price of 44 throughout a match.

The pricing controller runs every tick, although it should generally change the actual integer price only when the target changes by at least 1.

Adaptive competitive pricing

| Rating below 2.5           | Target 10% below estimated zone average, if supply is sufficient and margin remains safe |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| Rating 2.5-4.2             | Target 5% below zone average                                                             |
| Rating 4.2-4.85            | Target 2% below zone average                                                             |
| Rating above 4.85          | Permit up to 2% above zone average when profitable                                       |
| Only active seller in zone | Ignore the competitive price cap; maximize sales profit within supply capacity           |

The actual formula is:

\\[ \boxed{ p=\operatorname{round}\left[ \max\left( p\_{\text{capacity}}, c\_{\text{effective}}+6, \min\left(p^\*,k(r)\hat A\right) \right)\right] } \\]

Where \\(\hat A\\) is the estimated competitive zone-average price, and \\(k(r)\\) is 0.90, 0.95, 0.98, or 1.02 according to the rating bands above. The \\(c\_{\text{effective}}+6\\) floor is a normal operating guardrail; an emergency price can violate it only if a forward profit calculation justifies doing so.

If capacity is limited, \\(p\_{\text{capacity}}\\) takes precedence. A stockout that damages rating is frequently more expensive than temporarily charging above the competitive price tolerance.

**How to estimate the hidden zone-average price**

The rating system leaks competitor-pricing information.

For a fully supplied, single-zone store, away from rating clamps:

\\[ \Delta r=0.004+0.05\left(1-\frac{p}{A}\right) \\]

Rearranging:

\\[ \boxed{\hat A=\frac{p}{1-(\Delta r-0.004)/0.05}} \\]

Use an exponential moving average with coefficient 0.15 to smooth estimates.

If fulfillment is below 100%, first subtract the correctly calculated fulfillment-rating term rather than assuming it is 0.004.

For multi-zone stores, this estimates a sales-weighted effective price reference, not necessarily each individual zone's average. Maintain uncertainty and avoid interpreting a rating clipped at 5 or 0.5 as an informative measurement.

**Important:** this strategy uses only information available through your own store outcomes. It does not require access to hidden rival prices or stock.

### **2.4 Supply policy: secure capacity, then manage cash**

This is arguably the most important operational component.

#### **Supplier selection**

For each supplier, estimate effective unit cost as:

\\[ c\_{i,\text{eff}}= (c_i+\delta_i)\frac{D}{D-1} +10\Pr(\text{activation failure}) \\]

The activation-failure term is a risk penalty in currency per planned unit, not an actual supplier charge. Update its probability from observed activation and delivery results.

My initial premiums would be:

| Situation                                            | Premium over list |
| ---------------------------------------------------- | ----------------- |
| Supplier believed to have spare capacity             | +2                |
| Initial competition for a large supplier             | +3 to +4          |
| Important renewal under contention                   | +5                |
| Severe supplier scarcity, profitable despite premium | Up to +7          |

Because activation requires the whole quantity to fit, avoid oversized contracts. Initially, split an order so that no unverified supplier chunk exceeds approximately **40% of that supplier's per-tick capacity**. Larger chunks are reasonable after availability is established.

#### **Contract durations**

Do not automatically buy 50-tick contracts just because they minimize per-unit overhead.

10 ticks

## **11.11%**

9 deliveries - unit-cost overhead

25 ticks

## **4.17%**

24 deliveries - unit-cost overhead

50 ticks

## **2.04%**

49 deliveries - unit-cost overhead

My duration policy:

- Initially: **8-12 ticks**, because cash is limited and demand estimates are uncertain.
- Once revenue is established: **40-50 ticks**, assuming cash and demand stability justify prepayment.
- When demand is changing quickly: shorten to **10-20 ticks**.
- Never sign a duration-1 contract.
- Set the actual maximum from `floor(totalPlayingTicks * 0.1)`, not a hardcoded 50.

An adaptive financing constraint is:

\\[ D\_{\text{budget}}= \left\lfloor \frac{0.70\\,C\_{\text{free}}} {\sum_i q_i c\_{\text{offer},i}} \right\rfloor \\]

Cap contract duration at the allowed maximum and at the number of useful remaining playing ticks. If this gives fewer than six ticks early in the game, reduce committed quantity and raise the selling price enough to match affordable supply.

#### **Quantity and inventory buffer**

Forecast sales over the contract's delivery window, including expected rating growth.

Let \\(\bar d\\) be average forecast sales per tick. Target end-of-tick inventory:

\\[ I\_{\text{target}}= \min(1.5\bar d,\ \max(0,S_s-1.05\bar d)) \\]

Then calculate approximate daily contracted quantity:

\\[ q= \left\lceil \bar d+ \frac{I\_{\text{target}}-I\_{\text{current}}}{D-1} +\epsilon\bar d \right\rceil \\]

Use \\(\epsilon=0.02\\) only when shelf space permits it; use zero near a tight shelf-capacity limit.

That is a small positive forecast margin, not an instruction to permanently order 8-10% more than can sell. Persistent overordering creates inventory overflow, for which the contract is already paid.

Aim for at least **99% fulfillment** when feasible.

#### **Rolling and cancellation**

Track expected expiration and activation for every contract.

- Begin planning renewals five ticks before expiration.
- If another supplier has confirmed free capacity, overlap the replacement carefully.
- If the current supplier is fully occupied by your own expiring contract, place a queued replacement around one or two ticks before expiration, with enough duration to survive the wait.
- Maintain as much one-to-two-tick safety inventory as shelf capacity allows.
- Never assume that paying a higher premium can evict an active competitor.

A queue that fails to activate is a major warning. Do not keep blindly purchasing contracts against an occupied supplier.

Cancellation is a financial decision:

\\[ \text{Cancel if expected value of future deliveries} < 0.8\cdot c\_{\text{offer}}\cdot q\cdot \text{remaining refundable ticks} \\]

For example, with price 43 and offer cost 23, a delivery that would otherwise be entirely lost to overflow is worth zero, whereas cancellation can recover 18.40 per undelivered unit. But a unit expected to sell for 43 is clearly worth delivering.

Keep active and queued contract counts comfortably below 256; for this two-store design, a practical operational ceiling of 32 is more than sufficient under normal supplier fragmentation.

### **2.5 Endgame: last 50 ticks**

From approximately tick 450 of a 500-tick match, change the objective from growing long-run market share to maximizing terminal score.

**Ticks 450-480:** Truncate new contract duration so that all purchased deliveries can arrive before the finish. Continue purchasing only quantities with positive expected marginal terminal value.

**Ticks 481-495:** Stop rating-building discounts unless the remaining revenue benefit clearly exceeds their cost. Price for immediate profit given the available inventory and expected final demand.

**Ticks 496-500:** Avoid new contracts unless their actual remaining deliveries can repay the entire upfront cost. Never sign duration 1.

For already paid inventory, the relevant terminal opportunity cost is its liquidation value, not what you originally paid:

\\[ c\_{\text{salvage}}=\min_i c_i \\]

Thus a useful final-period price benchmark, when inventory is abundant, is:

\\[ p\_{\text{terminal}}^\* =\frac{R+c\_{\text{salvage}}}{2} \\]

With \\(R=65.6\\) and minimum supplier price 18, this is 41.8.

**Do not blindly discount all leftover stock.** Units remaining at the final tick still contribute the minimum supplier list price to net worth. Selling at a price below that value actually reduces the score.

Similarly, the terminal cancellation value of a live contract is already included in net worth. Cancelling it merely to convert that same value into cash provides no inherent scoring advantage.

### **2.6 Opponent modelling**

Keep a separate model per team, updated across all auction and playing observations within a match.

Auction features

Track closing bids as a fraction of pre-bid cash, preferred zone types, how often a team buys a second store, observed jump bidding, and timing of visible attempts. Estimate the 75th and 90th percentiles of terminal bids on comparable store values; use these in sniping decisions.

Operational features

Track cash changes and store ownership. Positive cash increments on ticks without identified contract purchases provide a rough revenue signal; large negative increments may indicate contract prepayment. Smooth over at least 10 ticks, since cash changes alone do not reveal actual sales quantities or prices.

Combine this with your rating-based estimate of competitive price levels. A falling inferred price reference, declining own share, or repeated activation failures should trigger changes in price or supply allocation.

Crucially, do not equate rival cash balance with strength. A rival that prepaid a profitable 50-tick contract may appear cash-poor while having a valuable active supply position.

## **3. Two aggressive alternatives that could beat a careful sniper**

### **Alternative A: Fortress - The Supply-First King**

Aggressive capital concentration

**Core idea:** Spend heavily enough to secure one outstanding store that a 60%-cap sniper cannot obtain, then use premium contracts to lock substantial supplier throughput before the market fills.

FIRST STORE BID CAP

# **88%**

TARGET STORES

# **1**

INITIAL SUPPLIER PREMIUM

# **+5 to +6**

**Exact strategy:** Target the highest-population, high-shelf-capacity store with strong defensible customer access, preferably one with two zones. Only execute the aggressive 61%-plus jump if its conservative predicted profit justifies the bid and a viable supply seed remains.

Auction behaviour:

- Bid early, around two seconds before the deadline.
- Against a rival known to cap at 60% cash, try to jump directly above that cap when the store valuation supports it.
- Rebid up to 88% of cash if the incremental value is high enough.
- In parallel auctions, select one priority store and place lower backup bids without risking an inferior purchase first.
- Usually skip buying a second store. Concentrate supplier capacity, capital, and the two-store opportunity cost into one exceptionally productive location.

Operational behaviour:

Set the price near the actual profit optimum, subject to a competitive reference ceiling of approximately 104%. If it is the only seller in a zone, use the capacity-rationing price without worrying about zone-average rating penalties.

Initially purchase short 6-8 tick contracts to make a high auction bid financially survivable. Offer suppliers +5 to +6, increasing to +8 only when the expected profit from secured capacity supports it. Transition to 45-50 tick ACTIVE commitments as soon as cash permits.

The aim is to gain a durable capacity advantage and keep utilization high.

**Why it can beat a 60%-cap sniper**

Suppose Fortress spends 75,000 to secure a premium store while the sniper's maximum bid is 60,000. Even if the alternative store available to the sniper costs only 55,000, the additional 20,000 auction expenditure can be justified by a surprisingly small sustained profit advantage.

If Fortress earns just 20 more per tick in net operating profit:

\\[ 20\times500=10{,}000 \\]

That is insufficient. But with a unit margin around 20, selling just **two additional units per tick** contributes approximately:

\\[ 2\times20\times500=20{,}000 \\]

Enough to compensate for the difference before considering other strategic benefits. A genuinely superior multi-zone store could exceed that advantage substantially.

**Main vulnerability:** If the 88% purchase leaves insufficient cash to secure reliable supply, the store can become a very expensive liability. The dynamic financing reserve is mandatory.

### **Alternative B: Vampire - The Rating Predator**

Aggressive market-share warfare

**Core idea:** Deliberately price substantially below competitors during the first half of the game, not merely to attract extra sales, but to push competitors' ratings downward and permanently redistribute their customers.

This is the most strategically unusual alternative, and it directly exploits the specified rating formula.

Suppose two rivals each charge 43 while Vampire charges 30.

If Vampire accounts for 40% of zone sales, the zone-average selling price is approximately:

\\[ A=0.4(30)+0.6(43)=37.8 \\]

A rival with perfect fulfillment receives:

\\[ \Delta r\_{\text{rival}} =0.004+0.05\left(\frac{37.8-43}{37.8}\right) \\]

\\[ \boxed{\Delta r\_{\text{rival}}\approx-0.00288/tick} \\]

Vampire, meanwhile, receives:

\\[ \Delta r\_{\text{Vampire}} =0.004+0.05\left(\frac{37.8-30}{37.8}\right) \\]

\\[ \boxed{\Delta r\_{\text{Vampire}}\approx+0.01432/tick} \\]

That is a major divergence. Vampire can reach rating 5 relatively quickly while rivals deteriorate, assuming everyone can fulfill demand and prices remain unchanged.

More generally, against a rival price \\(q\\), a rival's rating declines despite 100% fulfillment whenever its price exceeds 108% of zone average.

If Vampire prices at \\(p\<q\\), the minimum share of zone sales needed to create this effect is:

\\[ \boxed{ w\_{\min}= \frac{q(1-1/1.08)}{q-p} } \\]

For \\(q=43\\) and \\(p=30\\):

\\[ w\_{\min}\approx24.5\\% \\]

This means Vampire needs only approximately 25% of actual zone sales at price 30 to start exerting negative rating pressure on a rival charging 43, under the stated two-price scenario.

#### **Concrete Vampire rules**

Auction

Buy up to two high-shelf stores covering contested high-population zones. Cap the first at 78% of current cash and the second at 45%, with working-capital reserves. Prefer zones where predicted Vampire sales share is at least 30%.

Attack phase - roughly ticks 1-230

Target 70-77% of the inferred zone-average price, with a price floor of effective supplier cost +6. Maintain at least 99% fulfillment. Only run this strategy when available shelf space and supplier throughput can absorb the higher demand.

Harvest phase - roughly ticks 231-500

Raise toward the profit optimum or 99% of the inferred zone average, whichever is lower unless capacity rationing requires more. Switch earlier if estimated rival ratings are already near 1.2, or abandon the attack if stockouts begin.

Supply policy

Initially use 6-10 tick contracts and prioritize affordable, reliably available suppliers. Offer +2 to +4 normally and up to +6 when preserving supply for the attack is financially justified. Transition to 35-50 tick contracts after stabilizing sales.

Vampire should estimate rival aggregate ratings from its own fulfilled demand and zone population, using the customer-allocation equation. The estimate becomes particularly useful in a single-zone store when actual willing demand can be reconstructed from sales. This avoids requiring directly visible rival ratings.

**Why it could beat the sniper:** A sniper that maintains its price just below its own tolerable rating threshold is vulnerable to a competitor that changes the reference average itself. After 200-300 ticks, Vampire may control a much larger share of customers in its contested zones. It can then increase prices while exploiting that market-share advantage.

**Main vulnerability:** The attack raises willing demand significantly. If supplier capacity or shelf capacity cannot keep up, Vampire suffers the stockout penalty it is attempting to impose on opponents. This bot should never run a low-price attack without reliable supply.

## **Which bot would I actually deploy?**

I would use **Atlas as the tournament default**, but implement both alternative policies behind configurable strategy switches.

Fortress is attractive when there is one disproportionately valuable store and a realistic chance to secure supplier capacity. Vampire is attractive when competitors are concentrated in a small number of zones, have relatively high prices, and your stores can fulfill the extra demand caused by underpricing.

With three-round worst-classification ranking, the cost of a single DNQ is too high to make extreme auction concentration the unconditional default. Atlas combines a stronger qualification safeguard with sufficient flexibility to exploit either economic opportunity.

Before submission, I would specifically test supplier queue expiry, contract renewal gaps, the rating treatment of zero willing demand, parallel-auction settlement ordering, and the server's precise rounding implementation. Those are the highest-risk implementation details that the summarized rules do not fully resolve.

## **4. Final machine-readable bot configurations**

The percentages below use percentage points, so `72` means 72% of current cash. Duration values in tick-based strings are for a 500-tick game and should be scaled to the actual maximum duration.

```

[
  {
    "name": "Atlas",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 72,
    "second_store_max_bid_pct_of_cash": 48,
    "bid_timing": "mixed",
    "valuation": "V=0.65*(H-2)*incremental_portfolio_profit_per_tick; B1=min(0.72*cash,0.30*V,cash-8*q1*c); B2=min(0.48*cash,0.25*V,cash-10*(q1+q2)*c)",
    "prefers": "multi_zone",
    "parallel_plan": "Rank by incremental value; place highest bid on priority store and lower bids on 1-2 backups; preserve cash and 2-slot eligibility; avoid same-zone cannibalization",
    "anti_dnq": "Insurance mode immediately if stores<=1.4*teams; escalate when remaining_lots/storeless_teams<1.2; emergency cap 94% cash while reserving at least 4 ticks of supply",
    "price_rule": "R=3*mean_list; pstar=(R+c_effective)/2; p_ration=R*(1-q_safe/(1.5*customers)); p=round(max(p_ration,c_effective+6,min(pstar,k*estimated_zone_average))); use exact integer demand",
    "price_vs_zone_avg_pct": -3,
    "rating_play": "Target k=0.90 below rating 2.5, 0.95 for 2.5-4.2, 0.98 for 4.2-4.85, 1.02 above 4.85; target >=99% fulfillment; stop rating investment in final 20 ticks",
    "contract_duration_ticks": "8-12 initially; 10-20 when demand unstable; 40-50 when funded; always <=floor(0.1*H)",
    "roll_contracts": true,
    "supplier_choice": "Minimize (list+premium)*D/(D-1)+10*activation_failure_probability; split chunks to <=40% of unverified supplier capacity; avoid occupied queues",
    "supplier_premium": "+2 free capacity; +3 to +4 initial contention; +5 renewal contention; +7 emergency",
    "buffer_vs_expected_sales_pct": 2,
    "endgame": "Last 50 ticks truncate contract duration to useful horizon; last 20 optimize terminal cash+stock*min_list+contract_cancellation_value; no duration-1 contracts; do not sell below stock salvage value",
    "edge": "Incremental portfolio valuation, adaptive competitive pricing, capacity-aware renewals, mixed sniping, strong DNQ protection"
  },
  {
    "name": "Fortress",
    "stores_targeted": 1,
    "first_store_max_bid_pct_of_cash": 88,
    "second_store_max_bid_pct_of_cash": 0,
    "bid_timing": "early_jump",
    "valuation": "V=0.70*(H-2)*expected_single_store_profit_per_tick; bid above 60% rival cap when V and startup supply reserve justify it; max min(0.88*cash,0.35*V,cash-6*q*c)",
    "prefers": "largest_population",
    "parallel_plan": "One priority high-value store; highest early bid on target; lower conditional backup bids only; avoid purchasing a second store",
    "anti_dnq": "Jump early on first qualifying high-value store; if no store near auction exhaustion, use up to 94% cash with minimal 4-tick supply reserve",
    "price_rule": "p=max((R+c_effective)/2,R*(1-q_safe/(1.5*customers))); when contested normally cap at 1.04*estimated_zone_average; when uncontested ignore zone cap",
    "price_vs_zone_avg_pct": 4,
    "rating_play": "Prioritize reliable fulfillment and margin; maintain rating above 3 when contested; if below 2.8 use price <=0.98*estimated_zone_average until recovery",
    "contract_duration_ticks": "6-8 initially; 45-50 after cash accumulation; cap at floor(0.1*H)",
    "roll_contracts": true,
    "supplier_choice": "Capacity-first selection; prioritize larger suppliers; secure profitable ACTIVE throughput early; split quantities when whole-fit activation is uncertain",
    "supplier_premium": "+5 to +6 initially; up to +8 for critical renewal",
    "buffer_vs_expected_sales_pct": 5,
    "endgame": "Last 50 ticks use only profitable remaining-horizon contracts; maximize price-adjusted terminal profit; do not retain guaranteed-overflow deliveries",
    "edge": "Beats 60%-cap auction snipers for crown stores and locks scarce supplier capacity early"
  },
  {
    "name": "Vampire",
    "stores_targeted": 2,
    "first_store_max_bid_pct_of_cash": 78,
    "second_store_max_bid_pct_of_cash": 45,
    "bid_timing": "mixed",
    "valuation": "V=0.65*(H-2)*incremental_profit_per_tick plus simulated rating-share gain; target contested zones with expected own sales share >=30%; reject campaigns that cannot maintain >=99% fulfillment",
    "prefers": "multi_zone",
    "parallel_plan": "Prioritize high-shelf stores covering contested, high-population zones; bids ordered by rating-attack opportunity and incremental portfolio return; retain 8 ticks of supply capital",
    "anti_dnq": "Secure a first store before the final 35% of lots; emergency bid up to 94% cash with minimal supply reserve; never sacrifice qualification for rating-attack positioning",
    "price_rule": "Attack: p=round(max(c_effective+6,min(pstar,0.72*estimated_zone_average))) with safe supply; harvest: p=max(p_ration,min(pstar,0.99*estimated_zone_average)); abandon attack on stockout risk",
    "price_vs_zone_avg_pct": -28,
    "rating_play": "Attack ticks 1-230 at 23-30% under estimated competition; maintain >=99% fulfillment; switch to harvest if estimated rival rating <=1.2, supply fails, or tick >=230; exploit competitors' negative price-rating drift",
    "contract_duration_ticks": "6-10 initially; 35-50 when funded and demand stable; cap at floor(0.1*H)",
    "roll_contracts": true,
    "supplier_choice": "Prefer lowest effective landed cost with reliable activation; diversify across suppliers to ensure enough units for elevated low-price demand",
    "supplier_premium": "+2 to +4 normally; up to +6 when maintaining the rating attack is profitable",
    "buffer_vs_expected_sales_pct": 3,
    "endgame": "Stop deliberate rating suppression by final 50-70 ticks; raise toward profit-optimal price; preserve inventory salvage value and avoid contracts with undeliverable final ticks",
    "edge": "Manipulates sales-weighted zone average to reduce competitors' ratings, increase own customer share, then harvests that share at higher margins"
  }
]

```