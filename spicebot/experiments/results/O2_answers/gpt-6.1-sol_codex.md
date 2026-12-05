I would change the emphasis: **secure two productive stores, bid decisively before qualification becomes an emergency, and make procurement independent of the price used to ration today’s inventory.** My earlier designs put too much weight on conserving auction cash and on an unproven supply advantage.

These revisions are candidates to beat enhanced_v2, not evidence that they already do. The tables identify weaknesses in our bots; they do not reveal the winner’s implementation.

**1. Diagnosis**

**`sol_compounder`.** On generated maps it acquired only **1.05 / 1.25 stores**, paid **68% / 60%** of starting cash, and produced **10.89 / 8.93 budgets**, finishing **14.8 / 15.7**: it neither bought cheaply nor expanded successfully. On the scarce default map, paying **75%** for one store and earning **5.05 budgets**, versus enhanced_v2’s **79%**, two stores and **12.18 budgets**, strongly suggests that waiting and emergency acquisition defeated the intended capital discipline; it does not establish that pricing alone caused the deficit.

**`sol_capacity_fortress`.** Spending only **5% / 9%** at generated-map auctions was genuinely cheap, but one store produced only **11.74 / 10.19 budgets**, with ranks **14.9 / 15.4**. Its supposed capacity advantage did not compensate for its limited retail footprint, and on the default map it lost even the acquisition-cost advantage: **75% paid**, one store, **5.41 budgets**, rank **12.6**. Long contracts protect capacity only until expiry, and committing cash before reliable sales forecasts creates its own vulnerability.

**`sol_zone_pincer`.** This was the strongest design: generated sequential **rank 6.5**, **21.54 budgets**, **1.88 stores**, **52% paid**, versus enhanced_v2’s **26.43 budgets**, two stores and **74% paid**. But generated parallel fell to **17.81 budgets**, and default sequential to **5.54 budgets**, **1.05 stores**, **75% paid**—so preserving access to two good stores matters more than preserving the overlap story. The **1.6× overlap multiplier** rewards something that can merely redistribute our existing customers; its benefit must come from the actual joint forecast.

**2. Shared corrections for all three revised bots**

These corrections are part of every configuration below.

**Valuation and acquisition**

Use incremental operating value before auction payment:

\[
V(S)=\text{receipts}-\text{contract payments}
+c_0\,\text{terminal inventory}
+\text{terminal cancellation value}.
\]

For a candidate store, use \(V(S+i)-V(S)\). Include shelf limits, missing contract deliveries, bootstrap financing and customer redistribution.

Forecast final ownership using three scenarios:

\[
M_{\rm final}=\min(M,\lceil aN\rceil),\qquad
a\in\{1.4,1.7,2.0\},
\]

with weights **20%, 60%, 20%**, where \(M\) is total stores and \(N\) is teams. Never remove stores already owned; allocate additional hypothetical ownership greedily to the remaining store with the largest incremental customer count, initializing new ratings at **3**. This forecasts roughly **28/34/40 owned stores** on a sufficiently large 20-team map, and all **24** on the default map.

Let \(F(S)\) be the per-tick supplier payment needed to serve the proposed portfolio at its intended prices, before inventory rationing. The reserve is:

\[
W(S)=\text{reserve\_ticks}\times F(S)+\text{reserve\_floor}.
\]

The normal bid ceiling is:

\[
B_i=
\left\lfloor
\min\left(
fK_{\rm residual},
\text{value\_share}\times\Delta V_i,
K_{\rm residual}-W(S+i)
\right)
\right\rfloor.
\]

For parallel plans, calculate the reserve for the complete possible winning portfolio.

Here, `min_quality` means \(\Delta V_i\) divided by the best positive marginal value among remaining stores. Relax this filter to **zero** once remaining lots are at most **unqualified teams + 4**. A second store must always have positive marginal value.

**Bidding**

The ordinary last-call bid is **the full calculated ceiling**, rather than visible best plus 2%. Require it to exceed the visible best; never attempt to raise our own leading bid.

That deliberately pays more in some auctions. Buying the right productive store is worth testing against saving tens of thousands while giving up hundreds of thousands in operating value.

In parallel:

- Submit bids on at most **two unresolved lots**.
- Count **every accepted bid that could still win through fallback**, including bids subsequently outbid.
- Require the sum of those possible payments to preserve the combined reserve.
- Use an early call for one affordable partner; reserve the final eligible attempt for the primary target.
- Observe the **500 ms global cooldown**. Never assume two simultaneous final calls permit two bids.

`closing_markup = 1.0` below means an early minimum bid is `floor(1.0 × visible_best) + 1`; `snipe_step_pct = 0` means final bids use the ceiling directly.

**Qualification**

Use the same exact safeguard for all three:

```text
L = number of unresolved/unauctioned stores
U = number of teams currently without a store

if owned_stores == 0:
    if L <= U + 4:
        min_quality = 0

    if L <= U + 1 or affordable_positive_value_targets <= 2:
        first_cash_share = max(normal_first_cash_share, 0.90)
        ignore value_share ceiling
        retain reserve_floor + cost_of_3_tick_bootstrap

    if this is the final attainable opportunity:
        bid_ceiling = cash
```

Emergency bids go at the **final call**, except for the explicit pincer early jump below. The supplied simulator already offers that call; an early emergency bid adds exposure without making the final call more reliable.

**Pricing and the hidden average**

Keep the supplied estimator’s **minus sign**. Its \(0.004\) baseline is valid only when willing demand was positive and fully fulfilled.

```text
Reconstruct willing demand using pre-update ratings and the price actually used.
Reconstruct sales from own inventory changes and own deliveries.

if willing > 0 and sales is reconstructible:
    f = sales / willing
    b = 0.02*(f-0.8) if f >= 0.8 else 0.05*(f-0.8)

    if rating is not clamped:
        denominator = 1 - (rating_change-b)/0.05
        if denominator > 0:
            estimate = price_used / denominator
            if effective_cost+1 <= estimate <= R:
                average_estimate = 0.75*old_estimate + 0.25*estimate
```

For multi-zone stores this estimates the effective weighted harmonic average, not each zone’s separate price. Treat an absent price-comparison term as missing information; do not infer hidden rival prices from it.

Compute two separate prices:

1. **Intended operating price**, used for procurement.
2. **Posted inventory-rationing price**, used for today’s sales.

For intended pricing, search integer prices with the exact demand rounding:

\[
p_{\rm econ}=\arg\max_p (p-c_{\rm eff})d_i(p).
\]

In contested stores:

\[
p_0=\max\left(
\lceil c_{\rm eff}+\text{cost\_floor\_add}\rceil,\;
\min(p_{\rm econ},\lfloor m(r)\widehat A\rfloor)
\right).
\]

Uncontested stores omit the average-price ceiling. Recalculate every tick; no artificial two-unit adjustment limit.

For posted pricing, raise \(p_0\) as necessary so demand is feasible against current stock and confirmed deliveries over the next **three ticks**. **Procurement still forecasts demand at \(p_0\).** An empty shelf can therefore close temporarily without becoming a permanent zero-demand, zero-order state.

**Procurement**

The duration settings below are **maximums**, not instructions to buy unaffordable long contracts.

```text
q_goal = willing_demand(intended_operating_price)
B = min(stock_target_ticks*q_goal, max(0, shelf_capacity-q_goal))

Include active contracts and outstanding queued requests once in the pipeline.
Do not place duplicate replacement orders for the same forecast deficit.

Buy baseline capacity for q_goal minus scheduled capacity at T+2.
Build any remaining buffer deficit with separate contracts of duration <= 6.
Spread buffer construction over those contracts' D-1 possible deliveries.

For all orders selected this tick:
    total_payment <= 0.85 * max(0, cash-reserve_floor)

Shorten duration until the combined order plan fits.
If even duration 3 does not fit:
    reduce quantities and ration posted demand;
    retain the intended demand forecast for recovery.
```

Use chunks no larger than the configured share of supplier capacity. Rank suppliers by **expected delivered cost**, including queue delay and delivery loss; ties favor more currently unused capacity.

Start at **list + 1**. Allow **list + 2** only when:

```text
projected stockout occurs within 2 ticks
AND alternative supplier capacity is plausibly available
AND expected incremental receipts exceed the extra procurement cost
```

A premium cannot displace active contracts. If no qualifying supplier exists, ration demand instead.

Request replacement capacity **two ticks before the old contract’s last delivery**, but **do not automatically cancel the old contract**. Before a predicted handover gap, raise the inventory target to at least **two ticks of sales**, subject to shelf space.

Cancel a queue after **two failed activation opportunities**, except when one of our own contracts at that supplier expires within **two ticks**; then allow through **two ticks after that expiry**. Reallocate rather than duplicating the same failed request.

Cancel active contracts only when their actual refund exceeds their incremental continuation value, including terminal stock. Check every **five ticks**, and every tick in the final **20**.

**Endgame**

Common to all three:

```text
remaining > 30: normal inventory target
3 < remaining <= 30:
    target *= (remaining-3)/27
remaining <= 3: target = 0

remaining <= 20:
    stop rating attacks
    remove rating-growth pricing objectives

For every new contract:
    D <= final_tick-current_tick
    reject D < 2
    require positive incremental terminal net worth

On the last tick:
    choose integer p maximizing (p-c0)*min(stock, exact_demand(p))
```

Do not automatically discard short contracts: duration 2 can occasionally be profitable, but must pay for its two unit-payments with one delivery. Never purchase inventory merely for its scoring value.

**3. Revised individual designs**

**`sol_compounder_v3`: retain adaptation, remove acquisition hesitation.**

Use first/next caps **72% / 75% of residual cash**, value share **45%**, reserve **5 procurement ticks + 1,500**, and full-cap final bidding. Target two stores; overlap earns no bonus.

Price ceilings become **0.98 below rating 2.5**, **1.02 below 4.4**, then **1.06**. This invests more consistently in rating than the old 1.06 middle band without funding a price attack.

Start with maximum duration **4**, extend toward **24** as cash permits, use **20% supplier-capacity chunks**, and target **1.5 ticks** of stock. The shorter bootstrap accepts a worse initial delivered cost to finance a second storefront and escape the opening cash constraint.

**`sol_capacity_fortress_v3`: change from capacity hoarding to financed throughput.**

Remove the one-store restriction. Use caps **66% / 80%**, value share **40%**, reserve **6 ticks + 2,000**, and prefer stores that can actually sell the available supply; a cheap weak store is insufficient.

Price ceilings are **0.99 below 2.5**, **1.01 below 4.5**, then **1.04**. Use maximum durations **5 initially / 40 thereafter**, **15% chunks**, and a **two-tick** inventory target.

The capacity commitment grows only after demonstrated sales:

```text
if fewer than 8 ticks of positive sales history:
    duration_cap = 5
else if mean_sales_last_8 < 0.90*planned_sales:
    duration_cap = 10
else:
    duration_cap = 40
```

This keeps the useful part of Fortress—reliable active capacity—while abandoning the assumption that an immediate 50-tick commitment is an advantage.

**`sol_zone_pincer_v3`: retain two-store ambition, value the portfolio honestly.**

Use caps **74% / 80%**, value share **50%**, reserve **5 ticks + 1,500**, maximum durations **4 / 16**, **20% chunks**, and **1.5 ticks** of stock. Delete both the **1.6× overlap** and **1.2× future-partner** multipliers.

It may buy overlapping stores, but only on their actual marginal value. Tie-break toward the overlapping pair only when its forecast value is at least **105%** of the best feasible non-overlapping pair.

Its aggressive auction move is narrowly defined:

```text
if early_call
   and no owned store
   and no outstanding auction commitment
   and total_stores <= 1.3*teams
   and candidate_quality >= 0.80:
       jump = max(visible_best+1, ceil(0.62*cash))
       submit only if jump <= normal_bid_ceiling
```

This tries to secure a good scarce-map store before emergency bidding dominates, and leaves the final attempt available for a partner. Otherwise use full-cap final bidding.

Replace the automatic 60-tick discount with a **conditional 0.96× average campaign**, ending at tick **40** or rating **3.6**, whichever comes first:

```text
attack_allowed =
    current_tick < 40
    and rating < 3.6
    and a rival owns a store in a shared zone
    and confirmed_supply >= exact_attack_demand
    and attack_price >= effective_cost+4

if attack has run for 20 ticks:
    continue only if our customer share in attacked zones
    increased by at least 0.02 since attack start
```

Customer share is calculated directly from public ownership and ratings. Afterward use ceilings **0.98 / 1.02 / 1.06** at rating thresholds **2.5 / 4.4**. This makes the attack earn its continuation rather than treating cheap pricing as inherently valuable.

I would test these three revisions before adding a fourth strategy. The most informative first comparison is the original bots with only the shared procurement/pricing correction, followed by the new acquisition rules; that separates an operating defect from an auction-policy improvement.

```json
[
  {
    "name": "sol_compounder_v3",
    "based_on": "sol_compounder",
    "cash_share_first": 0.72,
    "cash_share_next": 0.75,
    "value_share": 0.45,
    "reserve_ticks": 5,
    "reserve_floor": 1500,
    "bid_timing": "full_cap_at_last_call",
    "early_jump_rule": "No sequential early bid. In parallel, bid visible_best+1 on one planned partner only if every possible winning combination preserves the combined reserve; reserve the final eligible attempt for the primary target.",
    "snipe_step_pct": 0,
    "closing_markup": 1.0,
    "min_quality": 0.5,
    "max_leads_parallel": 2,
    "anti_dnq": "With no store: remove quality filter at L<=U+4; at L<=U+1 or <=2 affordable positive-value targets, raise first cash share to 0.90 and ignore value ceiling while retaining reserve_floor plus a 3-tick bootstrap; final attainable opportunity permits all cash. Emergency bids occur at final call.",
    "price_ceiling_by_rating": [
      [2.5, 0.98],
      [4.4, 1.02],
      [5.01, 1.06]
    ],
    "attack_phase": null,
    "cost_floor_add": 2,
    "startup_duration": 4,
    "steady_duration": 24,
    "premium": 1,
    "chunk_share": 0.2,
    "stock_target_ticks": 1.5,
    "new_rules": "Apply all shared corrections defined above. Target 2 stores. Value the second incrementally with no overlap multiplier. Procurement forecasts demand at intended operating price even when posted price closes an empty shelf. Contract payment per tick <=0.85*max(0,cash-1500); shorten duration before reducing quantities. Permit premium 2 only under the shared imminent-stockout profitability test. Apply shared queue, renewal, cancellation and endgame rules."
  },
  {
    "name": "sol_capacity_fortress_v3",
    "based_on": "sol_capacity_fortress",
    "cash_share_first": 0.66,
    "cash_share_next": 0.8,
    "value_share": 0.4,
    "reserve_ticks": 6,
    "reserve_floor": 2000,
    "bid_timing": "full_cap_at_last_call",
    "early_jump_rule": "Remove the 5%-of-cash opening bid. In parallel, bid visible_best+1 on one affordable planned partner only when combined possible wins preserve the reserve; use the final eligible attempt for the primary target.",
    "snipe_step_pct": 0,
    "closing_markup": 1.0,
    "min_quality": 0.6,
    "max_leads_parallel": 2,
    "anti_dnq": "With no store: remove quality filter at L<=U+4; at L<=U+1 or <=2 affordable positive-value targets, raise first cash share to 0.90 and ignore value ceiling while retaining reserve_floor plus a 3-tick bootstrap; final attainable opportunity permits all cash. Emergency bids occur at final call.",
    "price_ceiling_by_rating": [
      [2.5, 0.99],
      [4.5, 1.01],
      [5.01, 1.04]
    ],
    "attack_phase": null,
    "cost_floor_add": 2,
    "startup_duration": 5,
    "steady_duration": 40,
    "premium": 1,
    "chunk_share": 0.15,
    "stock_target_ticks": 2,
    "new_rules": "Apply all shared corrections defined above. Target 2 stores. if positive_sales_history_ticks<8: duration_cap=5; else if mean_sales_last_8<0.90*planned_sales: duration_cap=10; else: duration_cap=40. Contract payment per tick <=0.85*max(0,cash-2000). Buy capacity for profitable expected sales, never speculative denial. Permit premium 2 only under the shared imminent-stockout profitability test. Apply shared queue, renewal, cancellation and endgame rules."
  },
  {
    "name": "sol_zone_pincer_v3",
    "based_on": "sol_zone_pincer",
    "cash_share_first": 0.74,
    "cash_share_next": 0.8,
    "value_share": 0.5,
    "reserve_ticks": 5,
    "reserve_floor": 1500,
    "bid_timing": "early_jump",
    "early_jump_rule": "At an early call, with no store and no outstanding commitment, if total_stores<=1.3*teams and candidate_quality>=0.80, bid max(visible_best+1,ceil(0.62*cash)) only if within normal ceiling. Otherwise use full-cap final bidding. In parallel, allocate at most one early partner and one final primary attempt, subject to cooldown and combined reserve.",
    "snipe_step_pct": 0,
    "closing_markup": 1.0,
    "min_quality": 0.55,
    "max_leads_parallel": 2,
    "anti_dnq": "With no store: remove quality filter at L<=U+4; at L<=U+1 or <=2 affordable positive-value targets, raise first cash share to 0.90 and ignore value ceiling while retaining reserve_floor plus a 3-tick bootstrap; final attainable opportunity permits all cash. Emergency escalation occurs at final call.",
    "price_ceiling_by_rating": [
      [2.5, 0.98],
      [4.4, 1.02],
      [5.01, 1.06]
    ],
    "attack_phase": {
      "multiple": 0.96,
      "until_tick": 40,
      "until_rating": 3.6
    },
    "cost_floor_add": 2,
    "startup_duration": 4,
    "steady_duration": 16,
    "premium": 1,
    "chunk_share": 0.2,
    "stock_target_ticks": 1.5,
    "new_rules": "Apply all shared corrections defined above. Target 2 stores. Delete both overlap valuation multipliers. Prefer an overlapping pair only if its forecast value>=1.05*best_feasible_nonoverlapping_pair_value. Attack only if a rival owns a shared-zone store, confirmed supply covers exact attack demand, and floor(0.96*average_estimate)>=effective_cost+4. After 20 attack ticks, continue only if attacked-zone customer share increased by>=0.02. Contract payment per tick <=0.85*max(0,cash-1500). Permit premium 2 only under the shared imminent-stockout profitability test. Apply shared queue, renewal, cancellation and endgame rules."
  }
]
```