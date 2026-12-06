# **Spice Rush — Second-generation bot strategies**

The results reveal a major strategic mistake in my original designs: **I was too conservative about acquiring a second store, while simultaneously being too aggressive about spending money to secure the first one.**

SpiceBot enhanced_v2 consistently acquires approximately two stores, converts them into operating profit, and avoids catastrophic liquidity failures. My bots frequently spend substantial amounts of money to acquire only one store, sacrificing both their initial capital and their long-term earning potential.

I would substantially change all three bots rather than simply fine-tune their original parameters.

## **1. Diagnosis of the original bots**

### **Generated map — mixed field**

Mean final net worth in multiples of starting capital. Higher is better.

**SpiceBot enhanced_v2**

SEQ

26.43×

PAR

31.01×

**APEX**

SEQ

14.58×

PAR

15.98×

**SOVEREIGN**

SEQ

14.22×

PAR

16.93×

**BLACKOUT**

SEQ

14.03×

PAR

14.12×

40 games per auction type, as supplied in the benchmark.

### **APEX — Failed portfolio acquisition**

APEX finished at average rank **11.6**, with net worth of **14.58×**, purchasing only 1.30 stores despite spending 71% of its budget, while enhanced_v2 achieved 26.43× with two stores and 74% spending. In parallel auctions, APEX improved to 1.65 stores and rank 9.8, but its worst result fell to 0.00× at the reported precision, indicating a potentially serious operating or liquidity failure. Its conservative second-store cap, excessive reserve requirements and insufficiently competitive sniping policy are the first things I would change.&#x20;

Text lipit(2).txt



### **SOVEREIGN — Overpaid for exclusivity**

SOVEREIGN finished at rank **12.0**, with 14.22× net worth, 1.18 stores and 73% auction spending; in the hostile sequential field, it deteriorated to rank 13.4, 8.25× net worth, 1.02 stores and 82% spending. Its predictable early jump encouraged expensive competition while its 90%-of-best-store quality threshold and single-store preference restricted opportunities. The monopoly strategy did not generate enough additional profit to compensate for the missing second store.&#x20;

Text lipit(2).txt



### **BLACKOUT — Capital preservation without capital utilization**

BLACKOUT finished at rank **12.5**, with 14.03× net worth and 1.35 stores, spending only 38% of its starting budget; even in hostile sequential games, it purchased just 1.35 stores while spending 26%. Its low auction spending did not translate into competitive net worth, and on the scarce default map it ultimately spent 85% anyway, presumably because its qualification safeguards overrode its initial strategy. Its restrictive acquisition policy, unconditional supplier premium and prolonged underpricing are plausible causes of the disappointing results.&#x20;

Text lipit(2).txt



## **2. What the winning bot's results teach us**

We cannot know enhanced_v2's internal strategy from aggregate results alone. However, the following patterns are strong enough to guide a redesign.

| Environment                  | Winner's net worth | Winner's stores | Auction spending |
| ---------------------------- | ------------------ | --------------- | ---------------- |
| Mixed generated sequential   | 26.43×             | 2.00            | 74%              |
| Mixed generated parallel     | 31.01×             | 2.00            | 85%              |
| Mixed default sequential     | 12.18×             | 2.00            | 79%              |
| Hostile generated sequential | 30.01×             | 2.00            | 68%              |
| Hostile generated parallel   | 39.80×             | 2.00            | 80%              |
| Hostile default sequential   | 11.01×             | 1.93            | 64%              |

SpiceBot enhanced_v2 benchmark results.

The difference is not primarily auction savings. It is the ability to turn ownership into sustained operating income.

For example, consider the mixed generated sequential benchmark:

- APEX: 1.30 stores, 1,458,000 final net worth.
- Enhanced_v2: 2.00 stores, 2,643,000 final net worth.
- Difference: **1,185,000**.
- Difference in auction spending: only **3,000**.

Even the cheap-store hunter `kelly_bidder` achieved 19.84× while spending 14% and acquiring two stores. This suggests that consistently acquiring two economically useful stores matters across both expensive and inexpensive acquisition strategies.&#x20;

Text lipit(2).txt



### **The economic argument for buying a second store**

A second store costing 40,000 needs to generate only:

\\[ \frac{40,000}{498}\approx80.32 \\]

additional profit per playing tick to recover its auction cost.

At an effective profit margin of 20 per unit, this requires approximately **four additional sales per tick**.

### **Second-store economics**

Auction price

**40,000**

Effective margin per unit

**20**

Incremental sales per tick

**60**

Break-even sales per tick

# **4.0**

Auction payback

# **34 ticks**

Additional net worth over 498 sale ticks

# **557,600**

Assumes constant incremental sales and an effective margin after procurement costs. Cannibalization and startup delays must be included in the sales estimate.

**The auction cost is relatively small compared with 500 ticks of potential operating profit.** The genuine constraint is whether we can bootstrap both stores with the cash remaining after the auction.

This changes my strategy for all three bots: acquire two stores whenever their combined incremental value justifies it, but replace large initial contracts with a dedicated liquidity-bootstrap mechanism.

## **3. Shared implementation corrections**

Before introducing the three improved bots, I would fix several common behaviours in the existing implementation. These changes could be more important than tuning the auction percentages.

| Existing behaviour                              | Problem                                      | Replacement                                |
| ----------------------------------------------- | -------------------------------------------- | ------------------------------------------ |
| Second-store caps of 22–35%                     | Too restrictive after buying the first store | Increase to 85–90% of remaining cash       |
| Reserve 8 ticks of supply                       | Excessively restricts auction purchases      | Reserve 2–3 ticks of bootstrap supply      |
| Startup duration of 10 ticks                    | Can consume too much initial cash            | Start with 4–5 ticks                       |
| Cancel old contract one tick early              | Can sacrifice profitable deliveries          | Let contracts expire naturally             |
| Choose cheapest supplier first                  | Ignores actual deliverable capacity          | Minimize effective acquisition cost        |
| Cancel queued contracts after exactly two ticks | May discard contracts unnecessarily          | Evaluate remaining delivery value          |
| Infer prices using a fixed +0.004 rating term   | Invalid if fulfilment was incomplete         | Reconstruct actual fulfilment              |
| Price based on current shelf inventory          | May underestimate incoming deliveries        | Use predicted inventory at shopping time   |
| Long-term underpricing                          | Can sacrifice too much margin                | Require measurable expected rating benefit |

For example, cancelling a contract before its last useful delivery can be expensive. At a selling price of 44 and a contract price of 22, selling the final delivered unit generates substantially more cash than receiving an 80% refund of its prepaid cost, provided the unit can actually be sold.

### **Correction 1: liquidity bootstrap**

Consider a bot spending 92% of its budget on two stores. It begins with just 8,000 cash.

With a supplier offer of 22:

| Duration | Maximum affordable quantity per tick | Maximum delivery ticks |
| -------- | ------------------------------------ | ---------------------- |
| 4        | 90                                   | 3                      |
| 5        | 72                                   | 4                      |
| 10       | 36                                   | 9                      |
| 24       | 15                                   | 23                     |
| 40       | 9                                    | 39                     |

Short contracts allow the bot to obtain more immediately productive inventory and accelerate cash generation.

With 90 units per tick purchased through a four-tick contract:

- Initial payment: 7,920.
- Maximum delivered units: 270.
- Revenue at selling price 44: 11,880.
- Net cash after complete delivery and sale: 11,960.

The effective unit cost is admittedly higher, but the purpose of the bootstrap phase is to overcome initial capital scarcity, not minimize long-term procurement costs.

Use this exact shared duration-selection rule:

```
def select_duration(cash, target_qty, offer,                    startup_duration, steady_duration,                    ticks_remaining, max_duration):    if target_qty <= 0 or ticks_remaining < 2:        return 0    coverage = cash / (target_qty * offer)    if coverage < 6:        duration = min(startup_duration, 4)    elif coverage < 12:        duration = startup_duration    elif coverage < 24:        duration = 8    elif coverage < 40:        duration = 16    else:        duration = steady_duration    return min(duration, ticks_remaining, max_duration)
```

The quantity must subsequently be reduced if the selected duration is still unaffordable.

During bootstrap, allow up to **95% of available cash** to be invested in contracts with credible positive incremental value. Increase to 100% only if there are no active deliveries, no sellable stock and insufficient cash to purchase the smallest profitable contract otherwise.

Do not maintain an arbitrary 5,000–20,000 operating reserve while the stores are idle. That reserve is useful only when the business is already generating cash.

### **Correction 2: portfolio-aware store valuation**

The original valuation does not adequately distinguish between two valuable independent stores and two stores that merely divide the same customers.

Use the following shared valuation algorithm.

For unauctioned stores, estimate their probability of eventually becoming owned using:

\\[ F=\min\left(1,\frac{S\_{\mathrm{rivals}}}{N\_{\mathrm{remaining}}}\right) \\]

where \\(S\_{\mathrm{rivals}}\\) is the total number of unused rival store slots.

Give attractive remaining stores a greater estimated probability of selling:

```
raw_quality[i] = sum(    population[z] / len(stores_in_zone[z])    for z in zones_of_store[i])weight[i] = clip(    raw_quality[i] / median_remaining_raw_quality,    0.5,    2.0)
```

Find a multiplier `k` by bisection such that:

```
sale_prob[i] = min(1.0, k * weight[i])sum(sale_prob.values()) == min(    remaining_rival_slots,    remaining_candidate_stores)
```

Exclude our hypothetical purchases from the rival candidate pool.

Then calculate:

```
def portfolio_profit(our_portfolio, rival_rating):    result = 0    for store in our_portfolio:        customers = 0        for zone in store.zones:            our_weight = 3.0 * count_our_stores_in_zone(                our_portfolio, zone            )            owned_rival_weight = sum(                rival_rating                for other in owned_rival_stores_in_zone(zone)            )            future_rival_weight = sum(                sale_prob[other] * rival_rating                for other in remaining_rival_candidates(zone)            )            total_weight = (                our_weight                + owned_rival_weight                + future_rival_weight            )            customers += zone.population * 3.0 / total_weight        cost = mean_of_cheapest_half_supplier_prices * 1.06        R = 3 * mean_supplier_list_price        best_profit = 0        for p in range(1, ceil(R) + 1):            demand = predict_willing_demand(store, customers, p)
```

`predict_willing_demand` must use the exact server rounding and multi-zone demand rules.

The incremental value of a candidate is:

```
def store_value(candidate, owned):    proposed = owned + [candidate]    base = (        portfolio_profit(proposed, 3.0)        - portfolio_profit(owned, 3.0)    )    pessimistic = (        portfolio_profit(proposed, 4.5)        - portfolio_profit(owned, 4.5)    )    incremental_profit = 0.7 * base + 0.3 * pessimistic    return max(0, incremental_profit * (game_ticks - 10))
```

Recalculate future ownership probabilities separately for each proposed portfolio. Estimate starting supply feasibility and avoid valuing volumes beyond what can reasonably be funded or supplied.

The ten-tick deduction accounts approximately for startup and operational disruption; it is a tuning parameter.

### **Correction 3: reserve enough to start, not enough to operate at maximum volume**

Use:

```
bootstrap_qty = max(    1,    min(        expected_portfolio_sales,        ceil(0.20 * expected_portfolio_sales)    ))reserve = max(    reserve_floor,    reserve_ticks    * conservative_supplier_price    * bootstrap_qty)bid_cap = floor(min(    cash_share * cash,    value_share * incremental_store_value,    cash - reserve))
```

The reserve only needs to finance initial profitable operations at approximately 20% of projected steady-state sales.

It should not finance eight ticks of full-volume operations.

### **Correction 4: prevent the supply-pricing death spiral**

A serious possible failure mode is:

1. Inventory becomes low.
2. Bot increases its selling price.
3. Expected demand decreases.
4. Bot orders fewer units based on the temporarily high price.
5. Inventory remains low.
6. Bot never returns to its economically optimal operating volume.

Break this feedback loop by separating the **procurement target price** from the **temporary scarcity price**.

```
normal_price = optimize_price_using_normal_supply()planned_sales = demand_at(normal_price)temporary_price = optimize_price_using(    current_stock + predicted_next_delivery)procurement_target = planned_salesselling_price = temporary_price
```

The temporary selling price must not permanently reduce future procurement targets.

If inventory is insufficient because of liquidity constraints, use a gradually increasing affordable quantity, rather than redefining low sales as the store's normal demand.

### **Correction 5: improve hidden-price inference**

The current inference assumes 100% fulfilment and a constant +0.004 rating increment.

Replace it with:

```
if (    single_contested_zone    and 0.5 < current_rating < 5.0    and previous_willing_demand > 0    and reliable_previous_sales_observation    and price_term_is_present):    fulfilment = previous_sold / previous_willing_demand    gap = fulfilment - 0.8    f = gap * (0.02 if gap >= 0 else 0.05)    denominator = 1 - (rating_delta - f) / 0.05    if denominator > 0:        inferred_average = previous_price / denominator        if 1 <= inferred_average <= R:            zone_average = (                0.75 * zone_average                + 0.25 * inferred_average            )
```

Reconstruct sales from the previous stock, valid deliveries and current stock where possible. If the necessary information is ambiguous, skip the observation.

Initialize unknown zone averages to:

```
zone_average = (R + effective_supplier_cost) / 2
```

For multi-zone stores, do not treat the inferred effective average as an exact observation of each individual zone. Prefer zone-specific estimates obtained from single-zone stores, and retain uncertainty when such observations are unavailable.

Also avoid repeatedly reducing price based on stale averages that contain our own previous underpricing. Estimate the next average using predicted own and rival sales.

## **4. Improved shared auction and operating algorithms**

The three bots below use the same corrected economic foundation. Their differences are in auction aggressiveness, asset selection, rating investment and supply commitments.

### **A. Auction pacing and budget allocation**

A first-store bid must leave a credible budget for the second store, not merely enough money for initial contracts.

Estimate future competition from observed closing prices and the number of unfilled team slots.

```
N = number_of_unsettled_lotsU = number_of_teams_without_a_storeC0 = starting_cashscarce_map = total_stores < 2 * total_teamsif len(recent_positive_closing_prices) >= 5:    estimated_second_price = percentile(        recent_positive_closing_prices[-15:], 25    )else:    estimated_second_price = (        0.30 * C0 if scarce_map else 0.18 * C0    )second_store_budget = clip(    estimated_second_price,    0.10 * C0,    0.35 * C0)
```

While storeless and with sufficient future auction opportunities:

```
if stores_owned == 0 and not qualification_pressure:    bid_cap = min(        bid_cap,        cash - reserve - second_store_budget    )
```

This constraint can be relaxed for an exceptionally valuable store or when qualification is threatened.

Use the 75th percentile of the remaining positive store valuations as the quality benchmark:

```
quality = candidate_value / percentile75_remaining_values
```

This is less restrictive than requiring a store to be worth at least 90% of the single best remaining store.

If there are no positive reference valuations, skip the quality filter when qualification is at stake.

### **B. Anti-DNQ policy**

The previous bots achieved zero observed DNQs in their reported test cells. Preserve that strength, but eliminate unnecessarily expensive emergency jumps.

| Condition while storeless              | Effective first-store cap | Action                                |
| -------------------------------------- | ------------------------- | ------------------------------------- |
| Normal conditions                      | Bot-specific cap          | Economic bidding                      |
| Remaining lots ≤ 1.5 × storeless teams | At least 80%              | Relax quality filter                  |
| Remaining lots ≤ storeless teams + 2   | At least 90%              | Prioritize qualification              |
| At most 2 lots remaining               | Up to 98%                 | Preserve only minimal startup capital |
| Last viable lot                        | Up to 100%                | Qualification overrides economics     |

Every stage also applies when the effective remaining alternatives in parallel auction mode become critically scarce.

```
if qualification_pressure:    min_quality = 0    second_store_budget = 0if final_viable_opportunity:    bid_cap = cash
```

The 100% cap is a last resort: a qualified bot with no operating capital may finish poorly, but a DNQ is worse under the specified tournament ranking.

Do not automatically bid the emergency cap at the beginning of every round. Use it as the maximum acceptable payment and escalate to it when competition warrants.

### **C. Parallel auction settlement**

The existing implementation subtracts cash committed to every lot currently led. That is conservative, but overlooks the two-store settlement limit.

Instead:

```
slots = 2 - stores_ownedpotential_payments = sorted(    all_our_still_eligible_bids,    reverse=True)worst_case_payment = sum(potential_payments[:slots])safe = worst_case_payment <= cash - reserve
```

Important: `all_our_still_eligible_bids` includes earlier accepted bids that could win through fallback, not only the current leads.

With one remaining store slot, it is unnecessary to reserve the sum of three different possible winning bids. Only one can settle successfully.

With two remaining slots, ensure that any two simultaneous purchases are affordable and form an acceptable portfolio. Evaluate all possible pairs when there are at most four candidate lots.

Use early bids for backups and the final call for the most valuable contested lot. In production, enforce at least 550 ms between bid attempts and do not assume multiple simultaneous final snipes are possible.

### **D. Pricing algorithm**

Replace rigid price ceilings with a constrained economic optimizer. The ceilings should influence rating investment, but must never force the bot into selling unprofitably or creating stockouts.

For each candidate integer price:

```
available_stock = min(    shelf_capacity,    current_stock + confirmed_delivery_before_shopping)for price in range(1, ceil(R) + 1):    willing = predict_willing_demand_at(price)    sold = min(willing, available_stock)    if willing > 0:        gap = sold / willing - 0.8        fulfilment_delta = gap * (            0.02 if gap >= 0 else 0.05        )    else:        fulfilment_delta = verified_zero_demand_rating_rule()    price_delta = predict_sales_weighted_price_term(price)    next_rating = clip(        rating + fulfilment_delta + price_delta,        0.5,        5.0    )    immediate_profit = sold * (price - marginal_cost)    score = (        immediate_profit        + rating_shadow_value * (next_rating - rating)    )
```

The rating shadow value is calculated from the change in predicted operating profit when increasing our rating by 0.1:

```
rating_shadow_value = (    rating_horizon    * max(        0,        predicted_profit_at_rating(rating + 0.1)        - predicted_profit_at_rating(rating)    )    / 0.1)
```

Evaluate the profit change across the whole owned portfolio to avoid rewarding customer redistribution between our own stores.

The three bots use different rating horizons:

| Bot          | Rating horizon |
| ------------ | -------------- |
| APEX v2      | 100 ticks      |
| SOVEREIGN v2 | 60 ticks       |
| BLACKOUT v2  | 180 ticks      |

Cap each horizon at the remaining match duration.

For each candidate price, enforce these rules:

```
if predicted_willing > available_stock:    # Search higher prices before accepting stockouts.    apply_stockout_penalty = Trueif price < effective_cost + cost_floor_add:    # Exclude for normal procurement-backed sales.    reject_price = True
```

Compare the best price within the rating ceiling with the unconstrained optimum. Permit exceeding the ceiling if needed to avoid stockouts or if the unconstrained rating-adjusted objective is better by at least 5%.

When pricing existing inventory near the end, remove the normal procurement-cost floor and use the inventory's terminal value instead.

In uncontested zones, disable the competitive price ceiling and optimize operating profit directly.

### **E. Supplier allocation algorithm**

Supplier allocation must react to observable capacity, rather than always paying a fixed premium.

For a proposed quantity \\(q\\), duration \\(D\\), offer \\(c\\), and estimated activation delay \\(a\\):

\\[ c\_{\mathrm{effective}}= \frac{cD}{D-1-a} \\]

Reject the contract when the denominator is zero or negative.

Only forecast activation delays based on available capacity, observable capacity changes and known expiry dates of our own contracts. Do not assume knowledge of rival contract expiry times.

Use the following selection rules:

```
for supplier in suppliers:    free_capacity = supplier.capacity - supplier.used    utilization = supplier.used / supplier.capacity    chunk = max(        1,        floor(chunk_share * supplier.capacity)    )    if free_capacity >= chunk:        quantity = min(chunk, unmet_quantity)    elif free_capacity > 0:        quantity = min(free_capacity, unmet_quantity)    else:        continue    expected_price = supplier.list_price + premium_for(        utilization,        recent_activation_failures    )    duration = select_duration(...)    effective_cost = (        expected_price * duration / (duration - 1)    )    rank_candidate_by_effective_cost_and_profit()
```

For normal purchases, do not submit speculative orders to completely full suppliers. An exception is a replacement contract timed against a known expiry of our own active contract.

Prioritize procurement opportunities that generate the highest incremental store profit, not necessarily those belonging to the store with the highest population.

#### **Quantity calculation**

Use confirmed delivery schedules and a rolling inventory forecast:

```
target_buffer = min(    ceil(stock_target_ticks * planned_sales),    max(0, shelf_capacity - planned_sales))forecast_stock = simulate_inventory_next_6_ticks(    current_stock,    confirmed_deliveries,    planned_sales)buffer_deficit = max(    0,    target_buffer - forecast_stock)desired_delivery_rate = (    planned_sales + ceil(buffer_deficit / 3))additional_quantity = max(    0,    desired_delivery_rate    - confirmed_future_delivery_rate)
```

Evaluate the entire candidate contract against the projected inventory trajectory. Reject or reduce quantities that would create sustained overflow.

A pending queued contract counts as uncertain supply, not confirmed supply. Track it separately to prevent issuing duplicate replacement orders.

#### **Contract replacement**

```
last_delivery_tick = contract.end_tickreplacement_submission_tick = last_delivery_tick - 1
```

Let the outgoing contract deliver through its final profitable tick.

If the actual server releases capacity too late for seamless replacement, either tolerate a short gap using the inventory buffer or pre-activate part of the replacement at another supplier.

Never cancel an active profitable contract just to follow a fixed rolling schedule.

#### **Queued contracts**

```
if contract.is_queued:    if remaining_possible_deliveries < 1:        cancel_if_refund_positive()    elif age >= 2:        keep_value = expected_incremental_value_if_kept()        cancel_value = observable_cancellation_value()        if cancel_value > keep_value:            cancel()
```

Estimate whether a queued contract can still activate and generate sufficient useful deliveries. The 80% cancellation formula must not be assumed to apply to queued contracts without confirming server behaviour.

### **F. Shared end-game algorithm**

All three improved bots switch to terminal-net-worth optimization during the final 50 ticks.

```
remaining = final_tick - current_tickstock_value = min(s.list_price for s in suppliers)duration = min(    selected_duration,    remaining,    max_contract_duration)stock_target = (    normal_stock_target    * clip((remaining - 10) / 40, 0, 1))
```

For each potential new contract, compare projected final net worth with and without the contract:

```
incremental_terminal_value = (    additional_revenue    + additional_terminal_inventory * stock_value    + additional_terminal_cancellation_value    - prepaid_contract_cost)
```

Only submit when this quantity is positive after accounting for overflow and displaced sales.

With one or zero ticks remaining, do not create new contracts.

On the final selling tick:

```
best_price = argmax(    (price - stock_value)    * min(available_stock, willing_demand(price))    for price in range(1, ceil(R) + 1))
```

If an active contract's cancellation value is already counted in net worth, do not cancel it merely to convert that value into cash.

# **5. APEX v2 — Portfolio Optimizer**

First-store cap

# **72%**

Previously 62%

Second-store cap

# **90%**

Previously 35%

Target stores

# **2**

High priority

**New philosophy:** Acquire two complementary stores, then maximize their combined operating profit through adaptive pricing, supply and cash management.

This is the bot I would prioritize for implementation.

### **Parameters**

| Parameter               | Original  | Improved  |
| ----------------------- | --------- | --------- |
| First-store cash share  | 62%       | 72%       |
| Second-store cash share | 35%       | 90%       |
| Value share             | 85%       | 95%       |
| Reserve ticks           | 8         | 3         |
| Reserve floor           | 12,000    | 8,000     |
| Snipe step              | 2%        | 5%        |
| Closing-price markup    | 1.15      | 1.18      |
| Minimum quality         | —         | 0.65      |
| Maximum parallel leads  | 3         | 4         |
| Startup duration        | 10        | 4         |
| Steady duration         | 24        | 24        |
| Supplier premium        | +0–3      | +0–4      |
| Inventory buffer        | 0.25 tick | 0.35 tick |

### **Auction**

APEX v2 still prefers late bidding, but is significantly more aggressive when purchasing its second store.

The normal final-call bid is:

```
market_bid = ceil(    1.18 * median_recent_comparable_closing_prices)bid = min(    bid_cap,    max(        current_best + 1,        current_best + ceil(0.05 * bid_cap),        market_bid    ))
```

Use the median of the last five positive closing prices of stores with comparable raw quality, defined as between 0.67 and 1.5 times the candidate's raw quality.

If fewer than three comparable prices exist, use the median of the last five positive closing prices overall. If none exist, omit the market-price component.

Additional auction rules:

```
if stores_owned == 0:    min_quality = 0.65elif stores_owned == 1:    min_quality = 0.40    if remaining_lots <= 0.35 * total_stores:        min_quality = 0.20        final_bid = bid_cap
```

Quality is measured against the remaining-store 75th percentile as defined earlier.

For stores covering the same zones as the first store, require genuine incremental portfolio value. Do not apply a blanket rejection: owning both stores in a two-store zone can prevent outside competition entirely.

For ordinary sequential rounds, avoid early bidding. Use early calls for parallel backups and qualification emergencies.

In parallel mode, allow four leads when the worst-case affordable settlement test passes. With one available slot, multiple bids can improve acquisition probability without reserving the sum of all bids.

### **Pricing**

| Rating    | Normal ceiling relative to zone average |
| --------- | --------------------------------------- |
| Below 2.5 | 0.96×                                   |
| Below 3.5 | 1.00×                                   |
| Below 4.5 | 1.04×                                   |
| Below 4.9 | 1.06×                                   |
| 4.9–5.0   | 1.08×                                   |

Use the shared rating-adjusted profit optimizer with:

```
rating_horizon = min(100, ticks_remaining)cost_floor_add = 3stockout_penalty = (    0.25 * effective_cost    * max(0, predicted_willing - predicted_sold))
```

Subtract the stockout penalty from the pricing objective, in addition to the rating effect.

There is no mandatory initial underpricing phase.

APEX v2 should invest in rating only when doing so produces a credible long-term economic return.

### **Supply**

Start with four-tick contracts and transition to 24-tick contracts once liquidity is sufficient.

| Supplier utilization          | Offer premium |
| ----------------------------- | ------------- |
| Below 65%                     | +0            |
| 65–85%                        | +1            |
| Above 85%, with free capacity | +2            |
| Recent activation failure     | +3            |
| Critical shortage             | +4            |

Use the higher premium only when the expected effective margin remains positive and the order has a credible activation opportunity.

Set:

```
chunk_share = 0.12stock_target_ticks = 0.35normal_minimum_effective_margin = 8bootstrap_minimum_effective_margin = 3maximum_new_contract_spending_pct = 0.95
```

Use smaller chunks if free capacity is below the preferred chunk size.

Allocate supply between the two stores based on the improvement in their combined profit, rather than equally splitting the available cash.

### **Endgame**

Use the shared 50-tick terminal optimizer, removing the relative-price ceiling entirely during the final 10 ticks. Stop investing in rating whenever the remaining expected benefit is smaller than the immediate margin sacrificed.

### **Expected competitive improvement**

The main hypothesis is that APEX v2 can recover a substantial portion of the performance deficit by raising average ownership from 1.30 toward 2.00 stores while avoiding the reported near-zero liquidity failures.

It retains the original adaptive idea but corrects the overly conservative acquisition and startup policies.

# **6. SOVEREIGN v2 — Premium Portfolio Dominator**

First-store cap

# **84%**

Previously 72%

Second-store cap

# **88%**

Previously 22%

Target stores

# **2**

Previously 1

**New philosophy:** Secure premium demand exposure through decisive hidden bids, then acquire a complementary second store and aggressively monetize both.

I would abandon the original single-store strategy completely. The hostile-field results provide no compelling reason to keep it.

### **Parameters**

| Parameter               | Original    | Improved              |
| ----------------------- | ----------- | --------------------- |
| First-store cash share  | 72%         | 84%                   |
| Second-store cash share | 22%         | 88%                   |
| Value share             | 92%         | 98%                   |
| Reserve ticks           | —           | 2                     |
| Reserve floor           | —           | 6,000                 |
| Bid timing              | Early jump  | Full cap at last call |
| Minimum quality         | 90% of best | 0.85 of P75           |
| Maximum parallel leads  | —           | 3                     |
| Startup duration        | 10          | 4                     |
| Steady duration         | 20          | 18                    |
| Supplier premium        | +0–3        | +0–3                  |
| Inventory buffer        | 0.10 tick   | 0.20 tick             |

### **Auction**

Remove the rule that opens with 60% of the richest rival's cash.

That rule reveals intentions, creates predictable bids and encourages competitors to escalate. It is especially destructive against other aggressive bots.

SOVEREIGN v2 instead submits its economically justified full cap at the last call for premium contested stores.

```
premium_store = (    candidate_value >= percentile75_remaining_values)if stores_owned == 0:    min_quality = 0.85else:    min_quality = 0.45if quality >= min_quality:    if current_best > 0 or scarce_map:        final_bid = bid_cap    else:        final_bid = min(            bid_cap,            max(                current_best + 1,                ceil(0.25 * bid_cap)            )        )
```

The low bid on an empty lot avoids wasting the full cap when there is no evidence of active competition, although it remains exposed to hidden snipes.

Retain the shared second-store budget reservation except for exceptionally valuable opportunities:

```
if (    stores_owned == 0    and candidate_value >= 1.8 * percentile75_remaining_values):    second_store_budget *= 0.5
```

This permits an exceptional first-store purchase without automatically exhausting the second-store budget.

If fewer than 40% of auction lots remain and only one store is owned:

```
min_quality = 0.25
```

Use the shared anti-DNQ rules.

### **Premium-store selection**

SOVEREIGN's valuation additionally rewards stores capable of monopolizing entire zones.

```
monopoly_bonus = 0for zone in candidate.zones:    if all_other_stores_in_zone_are_ours(zone):        monopoly_bonus += (            0.10 * zone.population            * optimal_profit_per_customer            * game_ticks        )bid_priority = candidate_value + monopoly_bonus
```

This bonus affects candidate priority, not the underlying economic bid cap. The actual cap still depends on incremental operating value.

Prefer one premium multi-zone store and one complementary store with limited customer overlap.

### **Pricing**

| Rating    | Normal ceiling relative to zone average |
| --------- | --------------------------------------- |
| Below 2.5 | 0.98×                                   |
| Below 3.0 | 1.02×                                   |
| Below 4.0 | 1.06×                                   |
| Below 4.8 | 1.08×                                   |
| 4.8–5.0   | 1.12×                                   |

SOVEREIGN uses a shorter rating horizon:

```
rating_horizon = min(60, ticks_remaining)cost_floor_add = 4
```

This makes it more willing to monetize existing market share immediately, rather than sacrificing margin to build rating.

At rating 5.0, it may temporarily price above the +8% rating-maintenance threshold when the additional current profit exceeds the estimated cost of future rating losses.

In uncontested zones, use the unconstrained profit optimum.

During startup, scarcity pricing receives priority. A premium store with insufficient supply should maximize profit per available unit while accumulating capital to expand.

### **Supply**

| Parameter                         | Value       |
| --------------------------------- | ----------- |
| Startup contract                  | 4 ticks     |
| Steady contract                   | 18 ticks    |
| Supplier chunk share              | 18%         |
| Inventory buffer                  | 0.20 tick   |
| Normal minimum margin             | 9           |
| Bootstrap minimum margin          | 4           |
| Maximum startup contract spending | 95% of cash |

Premium schedule:

```
if utilization < 0.75:    premium = 0elif utilization < 0.90:    premium = 1else:    premium = 2if recent_activation_failure:    premium = 3
```

Always require a profitable contract and a credible activation opportunity.

Remove the original 65%-of-cash procurement limit during startup. It unnecessarily leaves substantial capital idle when the premium store could generate immediate positive cash flow.

### **Endgame**

During the final 40 ticks, disable the soft rating-price ceiling. Continue including rating's actual remaining economic value in the objective, but prioritize current profit and avoid unnecessary inventory accumulation.

### **Expected competitive improvement**

SOVEREIGN v2 is designed to improve dramatically against hostile bidding fields by removing the predictable early-jump behaviour and the one-store handicap.

It remains the highest-risk of the three variants because a full-cap hidden bid can overpay significantly. However, the potential advantage is securing a disproportionately profitable portfolio when other bots still operate with predictable 60–70% caps.

# **7. BLACKOUT v2 — Capital and Capacity Compounder**

First-store cap

# **60%**

Previously 48%

Second-store cap

# **88%**

Previously 35%

Rating attack

# **120 ticks**

Previously 200

**New philosophy:** Acquire two efficient stores while aggressive opponents exhaust their capital, bootstrap both rapidly, secure reliable supplier capacity, and invest in ratings only when the expected return is positive.

Unlike the original BLACKOUT, this version must not confuse low auction spending with strong economic performance.

### **Parameters**

| Parameter               | Original  | Improved      |
| ----------------------- | --------- | ------------- |
| First-store cash share  | 48%       | 60%           |
| Second-store cash share | 35%       | 88%           |
| Value share             | 75%       | 95%           |
| Reserve ticks           | —         | 3             |
| Reserve floor           | 20,000    | 10,000        |
| Incremental bid         | 0.5%      | 1.5%          |
| Closing markup          | —         | 1.08          |
| Minimum quality         | —         | 0.50          |
| Maximum parallel leads  | —         | 4             |
| Startup duration        | 10        | 5             |
| Steady duration         | 40        | 36            |
| Supplier premium        | Always +3 | Adaptive +0–4 |
| Inventory buffer        | 0.40 tick | 0.45 tick     |

### **Auction**

Measure the actual economic efficiency of each store relative to the expected acquisition payment.

```
expected_auction_payment = max(    current_best + 1,    median_comparable_closing_price)capital_efficiency = (    candidate_value    / (expected_auction_payment + reserve))
```

Rank candidate stores using:

```
priority = (    0.70 * candidate_value / max_remaining_value    + 0.30 * capital_efficiency / max_efficiency)
```

The 70% weighting on absolute economic value is intentional. A very cheap but weak store should not outrank a highly profitable store merely because its acquisition cost is negligible.

Use incremental early bids:

```
bid = current_best + max(    1,    ceil(0.015 * current_best))
```

Then add a stronger final-call policy:

```
if not currently_leading:    bid = min(        bid_cap,        max(            current_best + 1,            current_best + ceil(0.03 * bid_cap),            ceil(1.08 * median_comparable_closing_price)        )    )
```

If only one store is owned and at most 35% of lots remain, use the full economically justified bid cap at the final call.

A cheap first store must not prevent purchasing an expensive but profitable second store.

On scarce maps:

```
if stores_owned == 0 and scarce_map:    first_cash_share = max(first_cash_share, 0.80)
```

Apply the shared anti-DNQ rules on top of this.

### **Pricing and rating attack**

The original unconditional 200-tick underpricing period is too expensive.

Reduce the attack period to the first 120 ticks or until rating 4.2, whichever comes first.

Target a price of **0.92× the zone average**, but require evidence that the rating investment is profitable.

```
attack_active = (    tick < 120    and rating < 4.2    and contested_zone    and confirmed_supply >= expected_attack_demand)
```

Evaluate both the best attack price and the best ordinary price using the shared rating-adjusted objective:

```
if attack_active:    attack_price = best_price_at_or_below(        0.92 * predicted_zone_average    )    normal_price = best_normal_profit_price()    if (        rating_adjusted_score(attack_price)        > rating_adjusted_score(normal_price)        and immediate_profit(attack_price)        >= 0.85 * immediate_profit(normal_price)    ):        price = attack_price    else:        price = normal_price
```

The 85% condition prevents excessive investment in rating at the expense of immediate margin.

The attack must be disabled if inventory or reliable supplier capacity cannot fulfil the resulting demand.

Outside the attack phase:

| Rating    | Normal ceiling relative to zone average |
| --------- | --------------------------------------- |
| Below 3.0 | 1.00×                                   |
| Below 4.0 | 1.02×                                   |
| Below 4.7 | 1.04×                                   |
| Below 4.9 | 1.06×                                   |
| 4.9–5.0   | 1.08×                                   |

Use:

```
rating_horizon = min(180, ticks_remaining)cost_floor_add = 4
```

This gives BLACKOUT the strongest incentive of the three bots to invest in future customer share.

### **Supplier policy**

BLACKOUT retains its capacity-securing philosophy, but never pays a premium unnecessarily.

| Supplier utilization                       | Premium |
| ------------------------------------------ | ------- |
| Below 60%                                  | +0      |
| 60–80%                                     | +1      |
| 80–95%, with free capacity                 | +2      |
| Above 95%, with free capacity              | +3      |
| Critical shortage after activation failure | +4      |

Maintain a combination of stable and flexible supply:

```
if cash_coverage >= 50 and demand_is_stable:    core_supply = 0.70 * planned_sales    flexible_supply = 0.30 * planned_sales    core_duration = 36    flexible_duration = 12else:    use_adaptive_short_contracts()
```

Define stable demand using the last ten observations of planned, unconstrained demand:

```
demand_is_stable = (    len(demand_history) >= 10    and std(demand_history[-10:])        / max(1, mean(demand_history[-10:])) <= 0.10)
```

Core contracts provide predictable supply. Flexible contracts absorb changes in customer share and supplier availability.

Additional parameters:

```
chunk_share = 0.08stock_target_ticks = 0.45normal_minimum_effective_margin = 7bootstrap_minimum_effective_margin = 3
```

Spread renewals over approximately six ticks where practical, rather than synchronizing all contracts.

Do not attempt to reserve supplier capacity that the stores cannot profitably use.

### **Endgame**

Reduce the core-contract duration as soon as 50 ticks remain. Stop the rating attack entirely and switch to terminal-value optimization.

### **Expected competitive improvement**

BLACKOUT v2 may be especially strong against the hostile field, where the original BLACKOUT spent only 26% on generated-map auctions but still failed to acquire enough stores.

The objective is to transform that excess purchasing power into additional productive stores instead of paying unnecessary procurement premiums or financing a prolonged price war.

## **8. Final comparison and testing targets**

| Parameter             | APEX v2        | SOVEREIGN v2   | BLACKOUT v2               |
| --------------------- | -------------- | -------------- | ------------------------- |
| Target stores         | 2              | 2              | 2                         |
| First-store cap       | 72%            | 84%            | 60%                       |
| Second-store cap      | 90%            | 88%            | 88%                       |
| Value share           | 95%            | 98%            | 95%                       |
| Reserve floor         | 8,000          | 6,000          | 10,000                    |
| Reserve ticks         | 3              | 2              | 3                         |
| Startup duration      | 4              | 4              | 5                         |
| Steady duration       | 24             | 18             | 36                        |
| Inventory buffer      | 35%            | 20%            | 45%                       |
| Supplier chunk        | 12%            | 18%            | 8%                        |
| Maximum premium       | +4             | +3             | +4                        |
| Rating horizon        | 100            | 60             | 180                       |
| Rating attack         | No             | No             | Conditional               |
| Auction strategy      | Adaptive snipe | Full-cap snipe | Incremental + final snipe |
| Preferred environment | General        | Premium stores | Hostile competition       |

### **Auction settings comparison**

Original → improved maximum share of available cash.

**APEX**

First store

62% → **72%**

Second store

35% → **90%**

**SOVEREIGN**

First store

72% → **84%**

Second store

22% → **88%**

**BLACKOUT**

First store

48% → **60%**

Second store

35% → **88%**

Original cap

Increased allowance

### **What I would test next**

Do not test only the complete new implementations. Run ablation experiments to determine which changes actually account for improvements.

| Experiment | Change from original bot                         |
| ---------- | ------------------------------------------------ |
| A          | Second-store cap increased to 90%                |
| B          | Smaller auction reserve                          |
| C          | Four-tick liquidity bootstrap                    |
| D          | Correct contract replacement                     |
| E          | Procurement target independent of scarcity price |
| F          | Portfolio-aware auction valuation                |
| G          | Adaptive supplier premiums                       |
| H          | Rating-adjusted pricing                          |
| I          | All changes combined                             |

Use identical map seeds, seats and opponent configurations for paired comparisons.

Collect these additional metrics from the simulator:

- Average stores owned and percentage of games with two stores.
- Cash available immediately after the auction.
- Tick at which each store first becomes operational.
- Tick at which both stores reach 90% of their planned supply volume.
- Average effective selling margin.
- Total expired queued-contract expenditure.
- Total units lost to overflow.
- Percentage of playing ticks with insufficient stock.
- Average rating and customer share.
- Profit contribution of each individual store.
- DNQ rate and fifth-percentile final net worth.

These metrics would make it possible to distinguish acquisition failures from operating failures. The aggregate leaderboard alone cannot establish that distinction conclusively.

### **Competitive targets**

### **Next benchmark objectives**

Average store ownership

# **≥1.90**

Top-seven frequency

# **≥90%**

Observed DNQ rate

# **0%**

Normal fulfilment

# **≥98%**

Mean final net-worth targets required to outperform enhanced_v2's existing benchmarks:

| Mixed generated sequential   | >26.43× |
| ---------------------------- | ------- |
| Mixed generated parallel     | >31.01× |
| Mixed default sequential     | >12.18× |
| Hostile generated sequential | >30.01× |
| Hostile generated parallel   | >39.80× |

These are development targets, not predicted simulation results.

I would run at least 200 paired games per configuration initially, then 1,000 or more for the strongest candidates, including previously unseen maps and opponent mixtures. Zero DNQs in 40 games is encouraging, but not sufficient evidence of a negligible qualification risk.

**My deployment preference is APEX v2, followed by BLACKOUT v2 and then SOVEREIGN v2.**

I would not introduce a fourth bot yet. The evidence suggests that the shared acquisition and operating policies need fixing before adding another strategic archetype.

I have not been given the simulator executable or the per-tick logs, so I cannot establish whether these improved bots actually beat enhanced_v2. The redesigns are concrete, testable hypotheses based on the supplied benchmark results and game mechanics.

## **9. Final JSON configurations**

Conventions:

- Cash and valuation shares are fractions between 0 and 1.
- `min_quality` is relative to the 75th percentile of remaining-store valuations.
- `premium` represents absolute currency units added to the supplier's list price.
- `reserve_ticks` applies to bootstrap quantities, not full steady-state demand.
- `new_rules` invokes the shared pseudocode defined above and specifies bot-specific overrides.
- All durations, populations, capacities, costs and match horizons remain dynamic.

```
[
  {
    "name": "gpt62_apex_v2",
    "based_on": "gpt62_apex",
    "cash_share_first": 0.72,
    "cash_share_next": 0.90,
    "value_share": 0.95,
    "reserve_ticks": 3,
    "reserve_floor": 8000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": null,
    "snipe_step_pct": 0.05,
    "closing_markup": 1.18,
    "min_quality": 0.65,
    "max_leads_parallel": 4,
    "anti_dnq": {
      "relax_quality_remaining_lots_per_storeless_team": 1.5,
      "elevated_cash_share": 0.80,
      "emergency_remaining_lots_above_storeless_teams": 2,
      "emergency_cash_share": 0.90,
      "critical_remaining_lots": 2,
      "critical_cash_share": 0.98,
      "final_cash_share": 1.0,
      "ignore_quality_in_emergency": true,
      "ignore_second_store_budget_in_emergency": true,
      "use_full_emergency_cap_only_when_necessary": true
    },
    "price_ceiling_by_rating": [
      [2.5, 0.96],
      [3.5, 1.00],
      [4.5, 1.04],
      [4.9, 1.06],
      [5.01, 1.08]
    ],
    "attack_phase": null,
    "cost_floor_add": 3,
    "startup_duration": 4,
    "steady_duration": 24,
    "premium": {
      "utilization_thresholds": [
        [0.65, 0],
        [0.85, 1],
        [1.01, 2]
      ],
      "activation_failure": 3,
      "critical_shortage": 4,
      "maximum": 4
    },
    "chunk_share": 0.12,
    "stock_target_ticks": 0.35,
    "new_rules": {
      "stores_targeted": 2,
      "valuation": "Use shared portfolio-aware incremental valuation. Compute future rival ownership probabilities using remaining slots and weighted raw quality. V = max(0, (0.7 * base_incremental_profit + 0.3 * pessimistic_incremental_profit) * (game_ticks - 10)). Base rival rating = 3.0; pessimistic rival rating = 4.5. Recompute ownership probabilities for every proposed portfolio.",
      "bootstrap_reserve": "bootstrap_qty = max(1, ceil(0.20 * expected_portfolio_sales)); reserve = max(8000, 3 * conservative_supplier_price * bootstrap_qty).",
      "second_store_budget": "Before first purchase and outside qualification pressure, reserve clip(P25(last_15_positive_closing_prices), 0.10 * starting_cash, 0.35 * starting_cash) for second store. With fewer than 5 observations, initialize to 0.30 * starting_cash on scarce maps and 0.18 otherwise.",
      "bid": "cap = floor(min(cash_share * cash, 0.95 * incremental_value, cash - reserve - second_store_budget_if_applicable)). At final call, bid min(cap, max(best + 1, best + ceil(0.05 * cap), ceil(1.18 * recent_comparable_median))). Do not bid when already leading.",
      "second_store": "After first purchase, set min_quality = 0.40. When remaining_lots <= 0.35 * total_stores, set min_quality = 0.20 and bid full cap at final call. Require positive incremental portfolio value.",
      "parallel": "Consider all accepted still-eligible bids, including fallbacks. Sum the largest 2 - stores_owned potential payments and require sum <= cash - reserve. Evaluate all possible winning pairs for positive portfolio value. Place early backups and reserve final call for the most valuable contested lot.",
      "rating_horizon": 100,
      "pricing": "Enumerate legal integer prices through ceil(R). Maximize immediate contribution plus rating_shadow_value * predicted_rating_change minus 0.25 * effective_cost * unmet_demand. rating_shadow_value = min(100, ticks_remaining) * max(0, portfolio_profit(rating + 0.1) - portfolio_profit(rating)) / 0.1. Permit exceeding price ceiling for stockout avoidance or objective improvement >= 5%. Disable competition ceiling when uncontested.",
      "price_inference": "Reconstruct actual fulfilment before rating inversion. Skip clamped ratings, unreliable sales observations and ambiguous multi-zone observations. Apply EWMA alpha 0.25. Initialize average to (R + effective_supplier_cost) / 2.",
      "supply": "Use shared select_duration with startup 4 and steady 24. Procurement target is based on normal profitable demand, independent of temporary scarcity price. Use next-shopping inventory for current price. Minimize effective procurement cost, require credible activation, allocate supply by incremental portfolio profit and forecast inventory for 6 ticks.",
      "minimum_margin_normal": 8,
      "minimum_margin_bootstrap": 3,
      "maximum_contract_spending_pct": 0.95,
      "emergency_bootstrap_spending_pct": 1.0,
      "rolling": "Submit replacement at end_tick - 1. Do not cancel profitable outgoing deliveries. Track pending queued commitments separately. After 2 queued ticks cancel only if observable refund exceeds expected remaining contract value.",
      "endgame": "From 50 ticks remaining use shared incremental terminal value test. Cap duration to remaining horizon. stock_target = 0.35 * clip((remaining - 10) / 40, 0, 1). Remove relative price ceiling in final 10 ticks. No new contracts when remaining <= 1. Last-tick price maximizes (price - lowest_supplier_list_price) * sold."
    }
  },
  {
    "name": "gpt62_sovereign_v2",
    "based_on": "gpt62_sovereign",
    "cash_share_first": 0.84,
    "cash_share_next": 0.88,
    "value_share": 0.98,
    "reserve_ticks": 2,
    "reserve_floor": 6000,
    "bid_timing": "full_cap_at_last_call",
    "early_jump_rule": null,
    "snipe_step_pct": 0.0,
    "closing_markup": 1.0,
    "min_quality": 0.85,
    "max_leads_parallel": 3,
    "anti_dnq": {
      "relax_quality_remaining_lots_per_storeless_team": 1.5,
      "elevated_cash_share": 0.84,
      "emergency_remaining_lots_above_storeless_teams": 2,
      "emergency_cash_share": 0.90,
      "critical_remaining_lots": 2,
      "critical_cash_share": 0.98,
      "final_cash_share": 1.0,
      "ignore_quality_in_emergency": true,
      "ignore_second_store_budget_in_emergency": true,
      "use_full_emergency_cap_only_when_necessary": true
    },
    "price_ceiling_by_rating": [
      [2.5, 0.98],
      [3.0, 1.02],
      [4.0, 1.06],
      [4.8, 1.08],
      [5.01, 1.12]
    ],
    "attack_phase": null,
    "cost_floor_add": 4,
    "startup_duration": 4,
    "steady_duration": 18,
    "premium": {
      "utilization_thresholds": [
        [0.75, 0],
        [0.90, 1],
        [1.01, 2]
      ],
      "activation_failure": 3,
      "maximum": 3
    },
    "chunk_share": 0.18,
    "stock_target_ticks": 0.20,
    "new_rules": {
      "stores_targeted": 2,
      "valuation": "Use shared portfolio-aware incremental valuation with base rival rating 3.0 and pessimistic rival rating 4.5. Add a priority-only monopoly bonus of 0.10 * population * optimal_profit_per_customer * game_ticks for zones where all other stores are ours. Do not include bonus in actual economic bid cap.",
      "bootstrap_reserve": "bootstrap_qty = max(1, ceil(0.20 * expected_portfolio_sales)); reserve = max(6000, 2 * conservative_supplier_price * bootstrap_qty).",
      "second_store_budget": "Use shared second-store budget estimation. If candidate_value >= 1.8 * percentile75_remaining_values, multiply reserved second-store budget by 0.5.",
      "bid": "cap = floor(min(cash_share * cash, 0.98 * incremental_value, cash - reserve - second_store_budget_if_applicable)). If candidate passes quality filter and current_best > 0 or map is scarce, bid full cap at final call. On abundant maps with no visible bid, bid min(cap, max(best + 1, ceil(0.25 * cap))). Do not reveal full willingness to pay through an early jump.",
      "second_store": "Set min_quality = 0.45 after first purchase. Reduce to 0.25 when remaining_lots <= 0.40 * total_stores. Target positive incremental demand in complementary zones.",
      "parallel": "Use shared worst-case settlement check across at most 3 simultaneous leads. Prefer complementary zones and avoid expensive overlapping acquisitions. Early backups must satisfy affordability and incremental portfolio tests.",
      "rating_horizon": 60,
      "pricing": "Use shared integer-price optimizer with rating_horizon = min(60, ticks_remaining), cost floor effective_cost + 4 and stockout penalty 0.25 * effective_cost * unmet_demand. Allow up to 12% relative premium at high rating when profitable. Disable competition ceiling in uncontested zones. Raise price to manage scarce inventory.",
      "price_inference": "Use corrected fulfilment-aware inference and EWMA alpha 0.25. Skip ambiguous or clamped observations.",
      "supply": "Use shared select_duration with startup 4 and steady 18. Bootstrap using short contracts. Order against normal profitable demand instead of temporary scarcity demand. Allocate procurement cash by incremental contribution to portfolio profit. Use 18% supplier-capacity chunks.",
      "minimum_margin_normal": 9,
      "minimum_margin_bootstrap": 4,
      "maximum_contract_spending_pct": 0.95,
      "emergency_bootstrap_spending_pct": 1.0,
      "rolling": "Submit replacement at end_tick - 1. Allow active profitable contracts to expire naturally. Evaluate queued contracts after 2 ticks using expected remaining value versus observable refund.",
      "endgame": "Begin terminal-value optimization at 50 ticks remaining. Remove relative price ceilings at 40 ticks remaining, while preserving economically justified rating effects. stock_target = 0.20 * clip((remaining - 10) / 40, 0, 1). Cap duration to remaining horizon. No contracts when remaining <= 1. Optimize final sale price against inventory valuation."
    }
  },
  {
    "name": "gpt62_blackout_v2",
    "based_on": "gpt62_blackout",
    "cash_share_first": 0.60,
    "cash_share_next": 0.88,
    "value_share": 0.95,
    "reserve_ticks": 3,
    "reserve_floor": 10000,
    "bid_timing": "incremental",
    "early_jump_rule": null,
    "snipe_step_pct": 0.03,
    "closing_markup": 1.08,
    "min_quality": 0.50,
    "max_leads_parallel": 4,
    "anti_dnq": {
      "scarce_map_first_cash_share": 0.80,
      "scarce_map_definition": "total_stores < 2 * total_teams",
      "relax_quality_remaining_lots_per_storeless_team": 1.5,
      "elevated_cash_share": 0.80,
      "emergency_remaining_lots_above_storeless_teams": 2,
      "emergency_cash_share": 0.90,
      "critical_remaining_lots": 2,
      "critical_cash_share": 0.98,
      "final_cash_share": 1.0,
      "ignore_quality_in_emergency": true,
      "ignore_second_store_budget_in_emergency": true,
      "use_full_emergency_cap_only_when_necessary": true
    },
    "price_ceiling_by_rating": [
      [3.0, 1.00],
      [4.0, 1.02],
      [4.7, 1.04],
      [4.9, 1.06],
      [5.01, 1.08]
    ],
    "attack_phase": {
      "multiple": 0.92,
      "until_tick": 120,
      "until_rating": 4.2
    },
    "cost_floor_add": 4,
    "startup_duration": 5,
    "steady_duration": 36,
    "premium": {
      "utilization_thresholds": [
        [0.60, 0],
        [0.80, 1],
        [0.95, 2],
        [1.01, 3]
      ],
      "critical_shortage_after_failure": 4,
      "maximum": 4
    },
    "chunk_share": 0.08,
    "stock_target_ticks": 0.45,
    "new_rules": {
      "stores_targeted": 2,
      "valuation": "Use shared portfolio-aware incremental valuation. capital_efficiency = V / (max(best + 1, comparable_median_closing_price) + reserve). Candidate priority = 0.70 * V / max_remaining_V + 0.30 * capital_efficiency / max_remaining_efficiency. Rank by priority but calculate bid cap using monetary incremental value.",
      "bootstrap_reserve": "bootstrap_qty = max(1, ceil(0.20 * expected_portfolio_sales)); reserve = max(10000, 3 * conservative_supplier_price * bootstrap_qty).",
      "second_store_budget": "Use shared P25 closing-price estimate and reserve it before first purchase outside qualification pressure.",
      "bid": "cap = floor(min(cash_share * cash, 0.95 * incremental_value, cash - reserve - second_store_budget_if_applicable)). Early bid = best + max(1, ceil(0.015 * best)). Final bid = min(cap, max(best + 1, best + ceil(0.03 * cap), ceil(1.08 * comparable_median_closing_price))). Never exceed cap or bid while already leading.",
      "second_store": "Set min_quality = 0.35 after first purchase. When remaining_lots <= 0.35 * total_stores, set min_quality = 0.20 and bid full cap at final call. Do not impose a fixed low combined auction expenditure target.",
      "parallel": "Use shared worst-case settlement affordability across all eligible bids and at most 4 current leads. Use early backups to acquire affordable stores. Evaluate incremental portfolio value for every possible winning pair.",
      "rating_horizon": 180,
      "pricing": "Use shared integer-price optimizer with rating_horizon = min(180, ticks_remaining), cost floor effective_cost + 4 and stockout penalty 0.25 * effective_cost * unmet_demand. Disable price ceiling in uncontested zones.",
      "attack_gate": "Attack only if tick < 120 and rating < 4.2 and zone is contested and confirmed supply >= expected attack demand. Compute best price <= 0.92 * predicted_zone_average. Select attack price only when its rating-adjusted objective exceeds normal price objective and immediate attack profit >= 0.85 * normal immediate profit. Otherwise use normal pricing.",
      "price_inference": "Use corrected fulfilment-aware rating inversion, EWMA alpha 0.25, and candidate-price-aware zone-average prediction. Avoid recursive underpricing against stale self-influenced zone averages.",
      "supply": "Use shared select_duration with startup 5 and steady 36. Maintain separate procurement and temporary scarcity prices. When cash coverage >= 50 ticks and demand coefficient of variation across last 10 observations <= 0.10, allocate 70% of planned sales to 36-tick core contracts and 30% to 12-tick flexible contracts. Otherwise use adaptive short contracts.",
      "core_supply_share": 0.70,
      "flexible_supply_share": 0.30,
      "flexible_duration": 12,
      "minimum_margin_normal": 7,
      "minimum_margin_bootstrap": 3,
      "maximum_contract_spending_pct": 0.95,
      "emergency_bootstrap_spending_pct": 1.0,
      "renewal_stagger_ticks": 6,
      "rolling": "Roll contracts at end_tick - 1 without cancelling profitable final deliveries. Diversify across suppliers where economical. After 2 queued ticks, compare expected remaining value with observable cancellation refund. Never procure excessive quantities solely to deny rival capacity.",
      "endgame": "Disable rating attack during final 50 ticks. Shorten core and flexible contracts to remaining horizon. stock_target = 0.45 * clip((remaining - 10) / 40, 0, 1). Accept new contracts only with positive incremental terminal net worth. No contracts when remaining <= 1. Optimize last-tick selling price against lowest supplier list price."
    }
  }
]
```