# **The Spice Rush - Round 2: Beating SpiceBot enhanced_v2**

**My conclusion from the 240 test games: the original strategies were too conservative about acquiring a second store, too aggressive about spending cash on a single store, and insufficiently sensitive to supply financing.** Vampire also sacrificed too much operating profit for its rating attack.

I would substantially revise all three bots and introduce a fourth, **Hydra**, which would be my preferred new challenger against SpiceBot enhanced_v2.

I cannot establish that these revisions beat SpiceBot without running the updated implementations in the simulator. The recommendations below are based on the provided results, the game mechanics, and quantitative analysis, not invented test outcomes.

## **1. Diagnosis of the original bots**

The most informative comparison is the generated-map mixed field, where most teams have enough opportunities to purchase two stores.

| Bot                      | Avg. rank | Net worth / budget | Stores   | Auction spending |
| ------------------------ | --------- | ------------------ | -------- | ---------------- |
| **SpiceBot enhanced_v2** | **3.7**   | **26.43×**         | **2.00** | **74%**          |
| Atlas                    | 7.0       | 21.83×             | 1.65     | 75%              |
| Vampire                  | 7.7       | 19.52×             | 1.50     | 69%              |
| Fortress                 | 13.4      | 13.16×             | 1.00     | 80%              |

### **Atlas: good upside, poor consistency**

Atlas was our strongest original design: rank 7.0 and 21.83× net worth on generated SEQUENTIAL maps, improving to rank 5.7 and 22.09× on ZONE_PARALLEL maps. Yet it bought only 1.65-1.70 stores while spending approximately the same auction budget as enhanced_v2, which consistently obtained two.

The 0.06× worst game, 0.01× worst hostile game, and 2% DNQ rate in hostile parallel auctions show that its capital allocation and qualification safeguards are not reliable enough. Its 72%/48% caps, working-capital reservation, and treatment of parallel bids are all candidates for revision.

**Diagnosis:** Atlas occasionally buys an excellent portfolio but fails too often to complete it, and some wins are followed by severe financial underperformance.

### **Fortress: a structurally losing one-store policy**

Fortress finished rank 13.4 with 13.16× net worth in generated SEQUENTIAL games and rank 14.7 with 11.13× in ZONE_PARALLEL games. It consistently purchased only one store while paying 80-82% of starting cash at auction, compared with enhanced_v2's two stores for 74-85%.

Even on the scarce default map, Fortress spent 88% of its budget, averaged 7.15× net worth, and lost to enhanced_v2's 12.18×. The early 60%-of-richest-rival jump and 90%-of-best-store quality threshold were too rigid and concentrated capital in a single revenue source.

**Diagnosis:** The single-store fortress is the wrong strategy for these test conditions. Its auction aggression is not the problem by itself; spending so much while deliberately refusing a second productive store is.

### **Vampire: rating warfare is expensive and slow to repay**

Vampire achieved rank 7.7, 19.52× net worth, and 1.50 stores for 69% auction spending in generated SEQUENTIAL games. On generated ZONE_PARALLEL games, it dropped to rank 8.9 and 17.48×, despite averaging 1.68 stores, while enhanced_v2 reached 31.01×.

The 0.72× inferred-zone-average attack lasting 230 ticks was particularly damaging. With \\(R=65.6\\), supplier cost 23, and zone-average price 42, charging approximately 30.24 yields roughly 5.85 gross contribution per allocated customer, compared with 10.26 at price 42, before contract-duration overhead and capacity constraints.

**Diagnosis:** Vampire spends too long making competitors uncomfortable instead of making money. Its attack is only attractive if it creates a sufficiently large, durable future customer-share advantage; the supplied results do not demonstrate that advantage.

## **2. What the winning results actually tell us**

There are three important deductions, without assuming anything about enhanced_v2's hidden implementation.

GENERATED PARALLEL - WINNER

# **31.01×**

2.00 stores, 85% auction spending

HOSTILE PARALLEL - WINNER

# **39.80×**

2.00 stores, 80% auction spending

**First: two productive stores matter enormously.**

Enhanced_v2 averages 2.00 stores in four of six conditions and 1.93 in the remaining two. The default map has just 24 stores for 20 teams, making that especially striking.

**Second: large auction expenditure is sustainable if operations are efficient.**

The winner spends 64-85% of starting cash at auction across the six conditions and still finishes at 11.01× to 39.80× net worth. Avoiding excessive early bids is useful, but abandoning high-value stores just to preserve cash is not necessarily optimal.

**Third: consistency is a competitive advantage.**

Enhanced_v2 records zero DNQs, and its worst reported game in each condition is 4.86×-19.15× starting cash. Atlas and Fortress sometimes finish below 0.1×, which means that eliminating catastrophic failures matters nearly as much as improving average profitability.

The revised strategy therefore has three priorities: **secure the right two stores, maximize sustainable operating contribution, and recover gracefully from constrained cash or supplier capacity.**

## **3. Five implementation changes shared by the improved bots**

### **Change A: redesign parallel auction bidding**

The current implementation subtracts cash notionally committed to other rounds where it is leading. That is excessively restrictive because parallel bids do not reserve cash or slots before settlement.

Instead, calculate a feasible **priority ladder**.

For example, with 100,000 cash and a required 12,000 post-auction reserve:

| Priority          | Candidate bid |
| ----------------- | ------------- |
| Best store        | 54,000        |
| Second-best store | 34,000        |
| Backup 1          | 29,000        |
| Backup 2          | 21,000        |
| Backup 3          | 14,000        |

The two largest commitments sum to 88,000, so any two successful bids can be funded while preserving 12,000. If the first two stores are lost, lower bids remain eligible as fallbacks.

**New invariant:**

\\[ \boxed{b\_{(1)}+b\_{(2)}\le C-W} \\]

Here \\(b\_{(1)}\\) and \\(b\_{(2)}\\) are the two highest bids we lead in that settlement batch. With only one free slot, require only the largest bid to be affordable.

Do not subtract the sum of *all* outstanding leads. The server's settlement order already provides the necessary conditional behavior.

Also eliminate automatic `1.1 × recent closing price` bids. Use a last-call bid of `best + 1%` normally, and apply a smaller, quality-normalized closing-price prediction only if there is evidence of competing hidden snipers.

### **Change B: target two stores much more aggressively**

The default map has only 24 stores for 20 teams. If all 20 qualify, there are only four additional store slots available.

I would set distinct auction milestones:

| Condition                          | First-store milestone    | Second-store milestone |
| ---------------------------------- | ------------------------ | ---------------------- |
| Scarce map: stores / teams ≤ 1.35  | By 30% of lots processed | By 60%                 |
| Abundant map: stores / teams ≥ 1.8 | By 55%                   | By 85%                 |
| Intermediate maps                  | Linear interpolation     | Linear interpolation   |

These are commitment deadlines, not instructions to buy a worthless store immediately. Once a milestone is exceeded, reduce minimum acceptable store quality and bid more aggressively.

First-store acquisition always has priority over the second-store target.

### **Change C: fix contract renewal and supplier selection**

The shared implementation currently signs replacements two ticks before expiry and automatically cancels old contracts one tick before expiry. I would remove that automatic cancellation.

An ACTIVE contract cannot be displaced, and cancellation gives back only 80% of refundable future value. An old contract that still has a profitable delivery should generally finish naturally.

Use:

```
for supplier in suppliers:    free_now = max(        0,        supplier.capacity - supplier.used_capacity    )    own_release = sum(        contract.quantity        for contract in own_active_contracts        if contract.supplier == supplier.id        and contract.expires_by(next_activation_tick)    )    usable = free_now + own_release    if usable > 0:        candidate_chunk = min(            required_quantity,            floor(chunk_share * usable)        )
```

For `own_release`, use only capacity definitely released by contracts we own, never assumed rival expirations. When available capacity is zero, queue only against a known imminent release and with enough remaining duration for the queued contract to remain economically viable.

Cancel an ACTIVE contract only when its estimated remaining sale proceeds and terminal inventory value are less than the actual refund available. Never cancel as a routine renewal step.

### **Change D: make startup supply cash-aware**

We need to prevent a store from becoming effectively bankrupt after an aggressive auction.

Set the initial contract-purchasing budget to at most **85% of remaining cash**, with supplier diversification if feasible. Choose a contract duration of 5-8 ticks, not duration 1-3.

If the desired full-volume contracts do not fit that budget, reduce contracted quantity and raise the selling price to match attainable throughput. Once operating revenue accumulates, ramp quantity and contract duration upward.

Use this rule:

```
budget = 0.85 * cashwhile startup_contract_cost > budget:    reduce_total_order_quantity_by_one_unit()set_prices_to_maximize_profit_at_affordable_throughput()
```

This is preferable to signing large contracts that remain QUEUED until expiry or attempting to fund an unrealistic replenishment schedule.

### **Change E: make store valuation incremental and capacity-aware**

For every candidate store, compute expected customers using the public zone populations, ownership, and ratings. Model future ownership of still-unsold stores, and cap expected sales by shelf capacity and realistically obtainable supply.

Calculate:

\\[ \Pi(A)=\max\_{\text{prices and feasible supply}} \sum\_{s\in A}q_s(p_s)(p_s-c\_{\text{effective},s}) \\]

Then:

\\[ \boxed{V(s\mid A)=0.70(H-2) \left[\Pi(A\cup\\{s\\})-\Pi(A)\right]} \\]

This default 0.70 confidence multiplier can be adjusted between 0.65 and 0.80 by variant. It replaces standalone population-based valuation with incremental portfolio earning power.

For second stores, correctly recompute the first store's customer allocation. This prevents a second store in the same zone from being overvalued when it merely cannibalizes the first.

Use all the integer-rounding rules from the server when calculating price-dependent demand. Do not rely solely on the continuous demand approximation.

## **4. Improved Atlas:&#x20;**`atlas_v2_twin`

**Keep the adaptive strategy, but replace its auction and financing policies.**

First-store cap

# **76%**

Second-store cap

# **88%**

Total auction cap

# **89%**

These first and second caps apply to current cash, not original cash. The 89% total cap applies to starting cash, alongside an 8,000 minimum financing reserve.

**Auction rules.** Value stores at 70% of projected remaining operating profit, and cap each bid at 60% of incremental value. Target two stores, with a default minimum quality of 0.52 relative to the strongest remaining feasible alternative.

Use last-call sniping, normally `max(best + 1, ceil(best × 1.01))`. When at least four reasonably comparable closing prices are available and the lot is visibly contested or highly scarce, also consider `1.04 × the 75th percentile comparable closing price`. Never bid that prediction automatically on an uncontested lot.

For the first store, once the ratio of remaining lots to storeless teams falls below 1.35, place an early insurance bid of up to 12% of current cash or the minimum necessary above the current best, whichever is larger and feasible. Retain the last-call opportunity if subsequently outbid.

For parallel auctions, allow up to eight leads while enforcing the highest-two-bids affordability condition. This directly fixes Atlas's previous three-lead constraint and excessive notional cash reservation.

**Pricing rules.**

| Rating     | Maximum price relative to inferred zone average |
| ---------- | ----------------------------------------------- |
| Below 2.25 | 98%                                             |
| 2.25-2.99  | 100%                                            |
| 3.00-4.14  | 103%                                            |
| 4.15-4.79  | 106%                                            |
| 4.80-5.00  | 108%                                            |

Within that cap, choose the integer price maximizing forecast \\(q(p)(p-c\_{\text{effective}})\\), subject to avoiding avoidable stockouts. If there is no reliable competitive reference, use the exact-demand profit optimum instead.

This is considerably less discount-oriented than the original Atlas. A fulfilled store at 106% of its current zone reference would gain approximately 0.001 rating per tick, assuming the reference itself is unchanged, so higher prices can remain sustainable.

**Supply:** Start with 7-tick contracts; move toward 45 ticks when funded. Use list +3 normally, up to +5 for contested capacity and +7 only if the resulting deliveries are still profitable. Order chunks no larger than 75% of observed available supplier capacity, with a target end-of-tick stock buffer of 0.8 expected sales ticks when shelf space permits.

**Endgame:** In the final 50 ticks, stop financing rating improvements unless their remaining profit is positive. Limit contracts to useful remaining ticks, and use a terminal stock-salvage-aware price search over the final 15 ticks.

The biggest expected improvement is buying two stores more often without compromising startup supply.

## **5. Improved Fortress:&#x20;**`fortress_v2_dual`

**Major strategic change:** Keep the aggressive acquisition and supplier-priority concept, but abandon the one-store restriction.

First-store cap

# **68%**

Second-store cap

# **90%**

Total auction cap

# **90%**

**Auction rules.** Prefer a first store with top-quartile incremental earnings and a second store serving a largely different customer population. Set the default minimum quality to 0.60, relaxing it as the relevant auction milestone approaches.

If an early first-store opportunity has quality at least 0.72 and sufficient remaining working capital, jump to `max(best + 1, 0.50 × current cash)`, capped at 68%. If it loses the lead, re-evaluate at the final call instead of blindly submitting the full cap.

For the second store, use last-call sniping, potentially up to 90% of cash remaining, but respect the 90%-of-starting-cash aggregate limit. Do not require the second store to be nearly as good as the first: an incremental quality ratio of 0.40 can be acceptable when the cost is low.

For parallel auctions, use up to six priority-ordered bids and the same settlement-aware affordability rule.

**Pricing rules.**

| Rating     | Maximum vs zone average |
| ---------- | ----------------------- |
| Below 2.40 | 100%                    |
| 2.40-3.29  | 104%                    |
| 3.30-4.49  | 107%                    |
| 4.50-5.00  | 108%                    |

Fortress remains the most margin-oriented of the revised original bots. It uses exact-demand price optimization, with a normal floor of effective supplier cost +7.

**Supply:** Use 7-tick startup contracts, then 48-tick contracts where financing permits. Offer list +4 initially, +2 on clearly uncontested spare capacity, and up to +6 against contested imminent releases. Limit new chunks to 70% of observed free capacity. Target 1.1 sales ticks of end inventory, capped by shelf space.

**Endgame:** Stop renewing anything without positive terminal value. Reduce stock buffers after the last 30 ticks and optimize sales margins against the minimum supplier-price salvage value.

This version has a much better chance than the original Fortress because it maintains the aggressive opening while creating a second independent income stream.

## **6. Improved Vampire:&#x20;**`vampire_v2_surgical`

**Keep rating warfare, but make it conditional, short, and economically measurable.**

First-store cap

# **73%**

Second-store cap

# **85%**

Total auction cap

# **87%**

**Auction rules.** Buy two stores, favoring high-capacity stores in contested zones only when the incremental valuation supports the premium. Remove the unconditional 1.2× valuation multiplier for contested zones.

Use a 0.55 share of incremental store value as the valuation bid cap and 0.50 as the normal relative quality threshold. Snipe at the final call with a 0.5% increment, escalating to 1.03 times a quality-normalized closing-price prediction only when hidden competition is likely.

Allow eight parallel leads with fallback settlement planning and an 8,500 minimum working-capital reserve.

**Attack phase:**

Original Vampire

72% of zone average for 230 ticks

Surgical Vampire

90% for at most 90 ticks

Do not start an attack unless all of the following hold:

- Our price model predicts at least 88% of the normal-price contribution profit during the attack.
- Our confirmed supply plus attainable supplier capacity supports at least 112% of attack-price expected sales.
- The store has a competitor in its zone, a reliable price reference, and rating below 4.3.
- The attack price is at least effective supplier cost +9.
- The attack ends by tick `min(90, floor(0.18 × H))`, or earlier when the rating reaches 4.3.

Choose the strongest eligible attack rather than blindly discounting both stores. Re-evaluate the conditions each tick.

When no attack is justified, use these normal ceilings: 98% below rating 2.4, 100% until 3.4, 104% until 4.6, and 108% above that.

**Supply:** Start with 7-tick contracts, build toward 42 ticks, use list +3 normally, and limit chunks to 70% of available capacity. Maintain a one-tick inventory target within shelf constraints.

**Endgame:** No attack in the final 70 ticks, regardless of earlier phase conditions. Optimize contribution and terminal salvage instead.

This strategy should perform more consistently than the original Vampire because the rating attack is no longer allowed to destroy normal operating profitability.

## **7. New contender:&#x20;**`hydra_v1_mpc`

**This is the most promising untested design I would add to the tournament.**

Hydra is a two-store acquisition bot paired with a receding-horizon optimizer. Instead of following a fixed price discount or margin ceiling, it evaluates all economically relevant integer prices against immediate profit, inventory availability, and the estimated future value of rating.

### **Auction**

Use 74% and 92% first/second cash caps, but a 90% total starting-cash cap, a 9,000 financing floor, and 75% of incremental store value as the valuation ceiling.

Calculate incremental portfolio values for every current candidate, and favor two-store combinations that minimize self-cannibalization while maximizing supply-adjusted contribution. On scarce maps, begin securing the first store early, even when it is only 45% as valuable as the best feasible remaining opportunity.

In parallel auctions, allow up to ten bids in a descending preference ladder. Use the same highest-two-bids affordability invariant.

### **Pricing: model-predictive control**

At every tick, enumerate integer prices from the effective cost floor through the highest price that still produces positive willing demand.

For candidate price \\(p\\), define:

\\[ Q(p)=\min\left(\operatorname{DemandExact}(p), \operatorname{AvailableInventory}(p)\right) \\]

\\[ \Pi\_{\text{now}}(p)=Q(p)(p-c\_{\text{effective}}) \\]

Estimate the rating change \\(\Delta r(p)\\) using the known fulfillment formula and the inferred competitive price reference.

The marginal number of customers gained by increasing our store's rating in zone \\(z\\) is approximately:

\\[ \frac{\partial C}{\partial r} =\frac{P_z(S_z-r)}{S_z^2} \\]

Where \\(S_z\\) is the sum of public ratings of owned stores in that zone. Also subtract the resulting customer-share losses of our other stores in the same zone.

Define an estimated future rating value:

\\[ \lambda_r= 0.20\min(100,H-t) \times\text{marginal portfolio profit per rating point per tick} \\]

For each possible price:

\\[ \boxed{U(p)=\Pi\_{\text{now}}(p)+\lambda_r\Delta r(p)} \\]

Choose the integer price maximizing \\(U(p)\\), subject to the supply constraint and a rating-dependent safety ceiling. The ceiling ranges from 100% of zone average at low rating to 112% near rating 5, but higher prices require the optimizer to justify their possible rating loss.

When the store's sales are fully capacity-constrained and additional customer share cannot increase portfolio sales, its rating shadow price should become approximately zero. In that case, Hydra prioritizes immediate margins and supply rationing rather than buying an unusable rating advantage.

This is a more principled version of Atlas's pricing model: it explicitly assigns a financial value to rating instead of relying solely on arbitrary rating bands.

### **Supply optimization**

Hydra evaluates candidate durations from the set:

`[6, 8, 12, 24, 36, 48, maximum_allowed]`

It chooses combinations that fit its available cash, observed supplier slack, predicted deliveries, and shelf constraints. It starts with six-tick financing where necessary and generally prefers 48 ticks when stable cash flow and demand make them worthwhile.

Normal premium is list +3, rising to +5 when competition for capacity is observed. Target 0.9 sales ticks of inventory and do not order quantities that are predictably lost to overflow.

### **Hydra's distinct advantage**

Its pricing decisions react to whether rating has actual future monetary value. Under strong supply constraints it can behave like a high-margin supplier-limited bot; with spare capacity and fierce competition it can invest in rating; near the end it prioritizes terminal cash and inventory salvage.

That flexibility is valuable across the very different 24-store and 60-store maps, and it does not depend on knowing enhanced_v2's hidden policy.

## **8. Exact safeguards and deployment tests**

All four strategies should implement the same emergency rule:

```
remaining = count_unauctioned_stores()unqualified = count_teams_with_zero_stores()if my_store_count == 0:    if remaining <= 1.35 * unqualified:        min_quality = min(min_quality, 0.25)        enter_insurance_mode()    if remaining <= unqualified:        emergency_reserve = max(            1200,            4 * (cheapest_list_price + 3) * seed_units        )        emergency_cap = min(            floor(0.96 * cash),            cash - emergency_reserve        )        # Bid at the best justified opportunity,        # not automatically the full emergency cap.
```

Here `seed_units = clamp(ceil(0.30 × forecast_daily_sales), 12, 70)` for the intended first store. This is deliberately a small startup supply plan, not a promise to fulfill full demand immediately. During cash recovery, the price controller must ration demand to the funded delivery rate.

For endgame contracts, use the exact delivery horizon. If a contract is signed at tick \\(T\\), its fully useful duration is at most \\(H-T\\), because the first possible delivery is at \\(T+2\\). Duration 1 is always dominated; duration 2 can be worthwhile very late only if one delivered tick produces more value than the two prepaid ticks cost.

The testing order I would use is:

1. Run Atlas with only the parallel-auction allocation and two-store acquisition changes, isolating their impact.
2. Add cash-aware startup supply and removal of automatic pre-expiry cancellation, measuring worst-game outcomes and contract activation rates.
3. Compare Atlas, Fortress, and Vampire pricing independently on identical purchased store portfolios.
4. Introduce Hydra's integer price optimizer and run paired-seed comparisons against enhanced_v2 across all six supplied conditions.

The acceptance criteria should include zero DNQ in extensive stress testing, close to two stores per round where feasible, improved 10th-percentile net worth, and higher head-to-head win rate against enhanced_v2. Forty games per condition are informative but too few to claim reliability against rare catastrophic outcomes.

## **9. Final JSON configurations**

The complete configurations are also available as a validated JSON file, ready to use as implementation input.

Download all four revised bot configurations⁠

The percentage-valued cash fields use `76` for 76%, while multipliers use decimal values such as `1.04`. All parameters are initial design choices requiring simulator validation. The configurations use the public observations specified in the attachment.&#x20;

Text lipit(3).txt



```

[
  {
    "name": "atlas_v2_twin",
    "based_on": "gpt6_atlas",
    "cash_share_first": 76,
    "cash_share_next": 88,
    "value_share": 0.60,
    "reserve_ticks": 5,
    "reserve_floor": 8000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "If no store and remaining_lots <= 1.35*storeless_teams, bid early at max(best+1,ceil(0.12*cash)) subject to caps. Otherwise snipe at final call.",
    "snipe_step_pct": 1.0,
    "closing_markup": 1.04,
    "min_quality": 0.52,
    "max_leads_parallel": 8,
    "anti_dnq": "If no store and remaining_lots <= 1.35*storeless_teams, reduce min_quality to 0.25. If remaining_lots <= storeless_teams, emergency_cap=min(0.96*cash,cash-max(1200,4*(min_list+3)*seed_units)). Bid enough to compete, not automatically the full cap.",
    "price_ceiling_by_rating": [
      [2.25, 0.98],
      [3.00, 1.00],
      [4.15, 1.03],
      [4.80, 1.06],
      [5.01, 1.08]
    ],
    "attack_phase": null,
    "cost_floor_add": 5,
    "startup_duration": 7,
    "steady_duration": 45,
    "premium": 3,
    "chunk_share": 0.75,
    "stock_target_ticks": 0.8,
    "new_rules": "Total auction expenditure <= 0.89*starting_cash. Value=0.70*(H-2)*incremental_portfolio_profit_per_tick. Bid cap=min(cash_share/100*cash,0.60*Value,cash-reserve,total_limit-spent). On parallel lots, the sum of two highest led bids must fit cash-reserve; lower conditional leads do not reserve cash. Reserve=max(8000,5*(min_list+3)*seed_units). Aim to acquire both stores by 30%/60% of lots on scarce maps or 55%/85% on abundant maps. Use 1.04*P75 of >=4 quality-matched closing prices only when contested. Optimize exact integer-price contribution under rating and >=99.5% fulfillment constraints where feasible. Startup orders together <=0.85*cash. Use observed supplier slack and known own expirations. Never routinely cancel profitable ACTIVE contracts. Premium +3 normal, +5 contested, +7 emergency if profitable. In final 50 ticks limit contract duration to H-t; final 15 ticks optimize terminal stock salvage."
  },
  {
    "name": "fortress_v2_dual",
    "based_on": "gpt6_fortress",
    "cash_share_first": 68,
    "cash_share_next": 90,
    "value_share": 0.55,
    "reserve_ticks": 5,
    "reserve_floor": 7000,
    "bid_timing": "early_jump",
    "early_jump_rule": "If no store, quality>=0.72, and cash reserve permits, bid early at max(best+1,ceil(0.50*cash)), capped at 68% of current cash. If outbid, reassess at final call. Second store uses last-call sniping.",
    "snipe_step_pct": 0.75,
    "closing_markup": 1.02,
    "min_quality": 0.60,
    "max_leads_parallel": 6,
    "anti_dnq": "If no store and remaining_lots <= 1.35*storeless_teams, reduce min_quality to 0.25 and enter insurance mode. If remaining_lots <= storeless_teams, emergency_cap=min(0.96*cash,cash-max(1200,4*(min_list+3)*seed_units)).",
    "price_ceiling_by_rating": [
      [2.40, 1.00],
      [3.30, 1.04],
      [4.50, 1.07],
      [5.01, 1.08]
    ],
    "attack_phase": null,
    "cost_floor_add": 7,
    "startup_duration": 7,
    "steady_duration": 48,
    "premium": 4,
    "chunk_share": 0.70,
    "stock_target_ticks": 1.1,
    "new_rules": "Target TWO stores, preferably with limited zone overlap. Total auction expenditure <=0.90*starting_cash. Value=0.70*(H-2)*incremental_portfolio_profit_per_tick. Bid<=min(cash_share/100*cash,0.55*Value,cash-reserve,total_limit-spent). First-store quality normally >=0.60; early jump requires >=0.72. Second-store marginal quality >=0.40 if low-priced. Parallel bids use descending priority and highest-two-bids affordability. Reserve=max(7000,5*(min_list+4)*seed_units). Maximize exact sales contribution within rating ceiling, overriding that ceiling when profitable supply rationing requires it. Startup contracts together <=0.85*cash. Supplier premium +4 baseline, +2 with clear spare capacity, +6 for contested own releases. Use observed unused supplier capacity, avoid speculative queues, and never routinely cancel profitable ACTIVE contracts. Final 30 ticks shrink buffer; final 50 ticks optimize remaining-horizon delivery and terminal salvage."
  },
  {
    "name": "vampire_v2_surgical",
    "based_on": "gpt6_vampire",
    "cash_share_first": 73,
    "cash_share_next": 85,
    "value_share": 0.55,
    "reserve_ticks": 7,
    "reserve_floor": 8500,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "Use early bidding only for qualification insurance when no store and remaining_lots <= 1.35*storeless_teams.",
    "snipe_step_pct": 0.5,
    "closing_markup": 1.03,
    "min_quality": 0.50,
    "max_leads_parallel": 8,
    "anti_dnq": "If no store and remaining_lots <= 1.35*storeless_teams, reduce min_quality to 0.25. If remaining_lots <= storeless_teams, emergency_cap=min(0.96*cash,cash-max(1200,4*(min_list+3)*seed_units)).",
    "price_ceiling_by_rating": [
      [2.40, 0.98],
      [3.40, 1.00],
      [4.60, 1.04],
      [5.01, 1.08]
    ],
    "attack_phase": {
      "multiple": 0.90,
      "until_tick": 90,
      "until_rating": 4.3
    },
    "cost_floor_add": 9,
    "startup_duration": 7,
    "steady_duration": 42,
    "premium": 3,
    "chunk_share": 0.70,
    "stock_target_ticks": 1.0,
    "new_rules": "Target two stores; remove unconditional 1.20x contested-zone value bonus. Total auction expenditure <=0.87*starting_cash. Bid<=min(cash_share/100*cash,0.55*Value,cash-reserve,total_limit-spent). Reserve=max(8500,7*(min_list+3)*seed_units). Parallel leads use highest-two affordability. Attack only if t<min(90,floor(0.18*H)), t<H-70, own_rating<4.3, a rival owns a store in zone, >=5 reliable inferred zone averages exist, funded supply >=1.12*attack_demand, attack_profit>=0.88*normal_profit, and attack_price>=effective_cost+9. At most one attack store per zone. Otherwise maximize exact-demand contribution within normal rating ceiling. Startup contracts together <=0.85*cash. Premium +3 normally, +5 contested. Supplier chunks use observed free capacity or guaranteed own expiry; never routinely cancel profitable ACTIVE contracts. Final 70 ticks disable attack; final 15 optimize terminal stock salvage."
  },
  {
    "name": "hydra_v1_mpc",
    "based_on": "new",
    "cash_share_first": 74,
    "cash_share_next": 92,
    "value_share": 0.75,
    "reserve_ticks": 5,
    "reserve_floor": 9000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "On scarce maps with no store, begin early insurance bids after 20% of lots processed; bid max(best+1,ceil(0.18*cash)) subject to valuation and reserve caps. Otherwise use last call.",
    "snipe_step_pct": 0.5,
    "closing_markup": 1.05,
    "min_quality": 0.45,
    "max_leads_parallel": 10,
    "anti_dnq": "If no store and remaining_lots <= 1.35*storeless_teams, reduce min_quality to 0.25. If remaining_lots <= storeless_teams, emergency_cap=min(0.96*cash,cash-max(1200,4*(min_list+3)*seed_units)). Maintain startup supply financing.",
    "price_ceiling_by_rating": [
      [2.40, 1.00],
      [3.40, 1.04],
      [4.40, 1.08],
      [5.01, 1.12]
    ],
    "attack_phase": null,
    "cost_floor_add": 4,
    "startup_duration": 6,
    "steady_duration": 48,
    "premium": 3,
    "chunk_share": 0.75,
    "stock_target_ticks": 0.9,
    "new_rules": "Total auction expenditure <=0.90*starting_cash. Enumerate feasible two-store portfolios using public populations, ratings, ownership, shelf capacities and projected supply. Value=0.75*(H-2)*incremental_portfolio_profit_per_tick. Bid<=min(cash_share/100*cash,0.75*Value,cash-reserve,total_limit-spent). Reserve=max(9000,5*(min_list+3)*seed_units). Parallel bids use highest-two affordability and up to 10 conditional leads. Use 1.05*P75 of >=4 comparable closing prices only for contested/scarce lots. Every tick enumerate integer prices from ceil(effective_cost+4) through ceil(R)-1. Compute exact willing demand, feasible sales, predicted rating change, and U(p)=sales(p)*(p-effective_cost)+rating_shadow*delta_rating(p). rating_shadow=0.20*min(100,H-t)*marginal_portfolio_profit_per_rating_point_per_tick, accounting for own-store customer cannibalization and zero marginal benefit when completely supply-constrained. Choose maximal feasible U subject to rating and fulfillment constraints. Enumerate contract durations [6,8,12,24,36,48,max_allowed], keeping only affordable durations with useful deliveries. Startup contract commitments together <=0.85*cash; prioritize observed supplier slack, avoid speculative queues, and never routinely cancel profitable ACTIVE contracts. In final 50 ticks shorten contracts to useful horizon; final 15 optimize terminal cash plus stock salvage plus live-contract cancellation value."
  }
]

```