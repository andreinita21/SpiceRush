I would retire the original cap-breaking strategy and substantially change the other two. **The strongest evidence here is for acquiring two productive stores and keeping them supplied; it is against expensive admission followed by a weak startup, and against prolonged discounting supported by premium-priced supply.** The replacements below are concrete challengers, not demonstrated winners—the tables cannot establish which changes will beat enhanced_v2 without another test.

**1. Diagnosis**

**astra_merchant.** On generated sequential maps it earned **19.86×**, ranked **8.0**, owned **1.38 stores**, and spent **59%** at auction; enhanced_v2 earned **26.43×** with **two stores** and **74%** spending. On the scarce default map, the merchant bought exactly **one store for 75%**, earned **5.73×**, and ranked **12.2**: its emergency bidding largely displaced its ordinary auction strategy, while the 20%-of-remaining-cash second-store cap discouraged expansion. Its aggressive initial rating target—**84% of inferred average at rating 3**—also sacrificed margin, although these aggregate results cannot isolate that effect.

**astra_cap_breaker.** It paid **77%** for **1.15 stores** on generated sequential maps and earned only **10.06×**, ranking **14.1**; in the hostile default field it paid **98%**, owned one store, and finished at **0.05×**, ranking **18.6**. That is consistent with severe operating-capital starvation, not merely an expensive but productive purchase. Paying above a hypothetical 60% ceiling did not control this field, and the emergency escalation made the strategy especially vulnerable when several copies competed.

**astra_capacity_raider.** It saved auction money—**25%** spent on generated sequential maps—but earned **9.39×**, ranked **16.6**, and never reached the top seven; enhanced_v2’s extra auction expenditure was only **49,000**, against a net-worth advantage of approximately **1.70 million**. Restricting itself to one store limited its selling capacity, while **88%-of-average retail pricing, +3/+5 procurement premiums, and long prepaid contracts** combined three expensive commitments. Capturing supplier capacity is useful only when the resulting sales repay those commitments; the results provide no evidence that denial compensated for them.

**2. Shared corrections for all three replacements**

These rules are part of every configuration below.

**Separate tomorrow’s business from today’s empty shelf.** Calculate procurement demand at the desired operating price, before applying the inventory-clearing price floor. Otherwise, “empty shelf → closed price → zero expected sales → zero procurement” can become a trap; the supplied description does not establish whether that happened, but the revised specification must exclude it.

```text
customers[i,z] = server_round(
    population[z] * rating[i]
    / sum(rating[j] for owned stores j in zone z)
)

demand(i,p) = sum(
    server_round(server_round(1.5 * customers[i,z])
                 * max(0, 1 - p/R))
    for z served by i
)

target_price[i] = operating_price_rule(i)
procurement_demand[i] = demand(i, target_price[i])

# Apply inventory constraints only to the actual retail quote.
posted_price[i] = max(target_price[i], price_to_fit_available_inventory[i])

# Never substitute demand(i, posted_price[i]) for procurement_demand[i]
# merely because insufficient inventory forced the posted price upward.
```

Use the server’s rounding convention, not necessarily Python’s default rounding.

**Value the second store as a portfolio investment.** For an unowned store, forecast eventual ownership probability as

\[
\theta=\min\left(1,\frac{Z+0.8O}{L}\right),
\]

where \(Z\) is the number of storeless teams, \(O\) the number with one store, and \(L\) the remaining lots. Recalculate these quantities for each hypothetical purchase, and include existing owned stores with certainty.

Estimate customers with that competition, initial rating 3, and the ordinary operating-price rule. Limit projected sales to shelf capacity and a conservative allocation of **90% of total supplier capacity**, proportional to forecast willing demand across operating stores. Use procurement cost per usable delivery, initially \(a\times50/49\).

Then define:

\[
V_i=(H-3)\left[\Pi(S\cup\{i\})-\Pi(S)\right].
\]

Here \(\Pi\) is forecast portfolio profit per tick. Recompute the first store’s sales when considering the second; overlapping zones can cannibalize sales. Do not apply a second, hidden valuation haircut: the explicit `value_share` below supplies it.

**Bid an estimated competitive price, not automatically the cap.** Maintain a record of each completed lot’s closing price divided by its estimated \(V\) immediately before closing.

```text
samples = closing_price / estimated_V_at_close
          for completed sold lots with estimated_V_at_close > 0

if len(samples) >= 5:
    market_bid = quantile(samples, configured_quantile) * V_candidate
else:
    market_bid = 0.30 * starting_cash if storeless else 0.12 * starting_cash

step = max(101, ceil(snipe_step_pct * current_cash))

bid = min(cap,
          max(current_best_bid + step,
              ceil(closing_markup * market_bid)))

if bid <= current_best_bid:
    pass
else:
    submit at final call, unless already leading
```

The initial market bids are priors, not minimum permissible purchases: when the auction approaches its end, use the observed sample whenever available. This estimator is deliberately simple; closing prices are not losing bids or proof of rivals’ ceilings.

For all bots:

\[
\text{cap}=\min(fC,\ \beta V_i,\ C-W,\ B_{\text{remaining}}),
\]

where \(f\) is the first/next cash share, \(\beta\) is `value_share`, and

\[
W=\max(\text{reserve floor},\ \text{reserve ticks}\times\sum_i a_iq_i).
\]

Here \(q_i\) is planned initial throughput, reduced if necessary to support a smaller profitable startup. Do not reject an otherwise useful store solely because its eventual full throughput cannot be funded immediately.

**Qualification safeguards raise willingness to pay without automatically paying it.**

```text
if storeless and L <= 1.5*Z + 2:
    min_quality = 0
    cash_share_first = max(normal_cash_share_first, 0.80)
    market_quantile = 0.80
    remove normal total-auction-spend limit
    retain ordinary startup reserve

if storeless and L <= Z + 2:
    min_quality = 0
    market_quantile = 0.95
    remove value_share limit
    reserve = seed_cash
    cap = current_cash - seed_cash

seed_cash = 4 * cheapest_supplier_list_price
# Enough to attempt a one-unit, four-tick contract at list price.

if storeless and L == 1:
    bid full current_cash at final call if necessary to beat visible leader
```

Continue using the market-bid formula except on the final lot. All-cash admission is a last-resort classification decision, not a viable operating plan. No auction rule can guarantee admission.

**Parallel auctions must account for fallback exposure.** Count every bid that could still win, including bids currently outbid. With no store, the sum of the two largest potential payments must leave the required portfolio reserve; with one store, every potential second-store payment must individually fit its cap. Restrict exposure to the configured number of lots, rather than subtracting only bids currently leading.

**Use validated price observations.** Infer \(A\) only from ticks with **positive sales and positive stock after shopping**, an unclamped rating, and a known unchanged retail price during that tick:

\[
\widehat A=\frac{p}{1-(\Delta r-0.004)/0.05}.
\]

Reject nonpositive denominators; smooth with **EWMA 0.25**. A rival’s ownership alone does not establish that it sold anything: when no competitor sold, this inversion returns \(p\), so treat it as an effective price-pressure observation, not a recovered rival quote. Until a valid observation exists, use the economic price without a competitive ceiling.

For all ordinary operating prices:

\[
p_{\text{target}}=
\max\left[
\lceil c_{\text{eff}}+m\rceil,\
\min\left(\operatorname{round}\frac{R+c_{\text{eff}}}{2},
          \lfloor k(r)A\rfloor\right)
\right].
\]

Apply the inventory-clearing floor to the posted price afterward. Omit the \(A\) ceiling in zones without competing owned stores; evaluate adjacent integers with actual rounded demand.

**Bootstrap small; lengthen contracts when the whole supply requirement is affordable.**

```text
duration_choices = sorted(unique(
    [startup_duration, 8, 12, 20, 30, 50]
))
discard durations below startup_duration or above ticks_remaining

For each candidate D:
    forecast existing deliveries and sales at target_price
    choose additional recurring quantity needed over its delivery window
    include restoration of buffer shortfall over 8 ticks
    exclude quantities that would overflow shelves
    calculate full prepayment

Choose largest D whose required batch costs <= 65% of liquid cash.

If none fits:
    use startup_duration
    reduce quantities to fit 65% of liquid cash
    allow quantities down to 1 unit
    allocate affordable units by expected contribution per prepaid dollar
```

A supplier-capacity fraction is a **maximum chunk size**, never a minimum order size. Rank suppliers by expected cost per usable delivery; consider currently free capacity before paying for priority.

Do not routinely cancel an active contract one tick before expiry. Order replacements for the first uncovered delivery, using another supplier if necessary; on the same supplier, do not assume the old capacity becomes available before activation processing. Target buffers below absorb modest renewal gaps.

For queued contracts: after two missed activation opportunities, cancel unless one of **our own known expiries** releases sufficient capacity within the next two ticks. Do not budget cancellation proceeds until received, and do not infer a rival’s release date from aggregate used capacity.

**Common endgame.** From 50 to 10 ticks remaining, multiply the stock target by \((h-10)/40\), clipped to \([0,1]\). Remove attack pricing at \(h=50\), remove rating ceilings at \(h=10\), never sign duration 1, and sign nothing new at \(h<2\).

For the last ten ticks, use a short inventory dynamic program rather than applying the final-tick liquidation price ten ticks early:

```text
terminal_value(inventory) = lowest_list_price * inventory

At each remaining tick:
    add scheduled usable deliveries, capped by shelf capacity
    enumerate integer prices 1 .. ceil(R)
    sales = min(inventory, forecast_demand(price))
    choose price maximizing:
        price * sales + value_of_next_tick(inventory - sales)

Forecast rival ratings as unchanged within this short horizon.
Recompute after every observed tick.

Accept a new late contract only if:
    increase in forecast sales revenue
    + increase in terminal inventory value
    + increase in terminal contract cancellation value
    > full prepayment
```

Use actual contract dates to count deliveries. Live cancellation value already scores; cancelling everything at the finish creates no automatic gain.

**3. The three improved bots**

**astra_merchant_v3 — two-store merchant.** Keep the adaptive idea, but make the second productive store a normal objective.

- **Auction:** first cap **55% of current cash**, second **90% of remaining cash**, each capped at **60% of incremental value**. Normal total auction expenditure at most **90,000**; reserve **four procurement ticks or 3,000**, whichever is larger.
- **Selection:** ordinarily accept stores worth at least **70% of the best remaining positive incremental value**. After half the lots have closed, lower that threshold to **35%**; after three quarters, to **zero**. Qualification safeguards override it.
- **Bidding:** final-call competitive bid; market quantile **0.65**, closing markup **1.03**, step **0.5% of current cash**, maximum **two exposed lots** in parallel.
- **Pricing:** ceiling **100% of \(A\)** below rating 2.5, **104%** from 2.5 to 4, **107%** at 4 or above. Cost floor **+2**. No mandatory rating-recovery discount.
- **Supply:** startup **four ticks**, steady maximum **50**; normally list price, **+1** after an observed activation failure despite sufficient previously visible free capacity. Maximum chunks **10% of supplier capacity**, buffer **1.5 ticks**, capped by shelf space after allowing the next delivery.
- **Endgame and anti-DNQ:** shared rules above.

The principal changes are the second-store budget, reduced rating expenditure, and a startup that remains functional after a substantial auction purchase.

**astra_portfolio_breaker_v3 — replace Cap Breaker.** Abandon bidding against an assumed rival ceiling. Spend aggressively when the *portfolio’s incremental earnings* justify it, concentrating on strong locations without making a public opening commitment.

- **Auction:** first cap **70%**, second **90%**, value share **75%**. Normal total auction expenditure at most **92,000**; reserve **three procurement ticks or 2,000**.
- **Selection:** initial quality threshold **85%**, falling to **42.5%** after half the lots and zero after three quarters. Always subtract own-store cannibalization.
- **Bidding:** final-call competitive bid; market quantile **0.80**, closing markup **1.08**, step **1% of current cash**, maximum **two exposed lots**. **No 60,001 opening rule.**
- **Pricing:** ceiling **100% of \(A\)** below rating 2, **106%** from 2 to 3.5, **107.5%** thereafter; cost floor **+2**.
- **Supply:** startup **four ticks**, steady maximum **50**; list price initially, maximum **+1** under the same evidence-based priority rule. Chunks **10%**, buffer **one tick**.
- **Endgame and anti-DNQ:** shared rules.

This remains the aggressive property investor, but its aggression buys earning capacity rather than nominal auction certainty. It should be evaluated especially carefully on generated maps, where waiting for another strong location is often possible.

**astra_capacity_raider_v3 — supply-backed expansion.** Keep the capacity idea, but capture supply for profitable sales across **up to two stores**, not for prolonged denial.

- **Auction:** first cap **40%**, second **90%**, value share **60%**. Normal total expenditure at most **85,000**; reserve **six procurement ticks or 4,000**.
- **Selection:** initial quality threshold **60%**, falling to **30%** after half the lots and zero after three quarters. Maximum **one exposed parallel lot** at a time.
- **Bidding:** market quantile **0.55**, closing markup **1.01**, step **0.3% of current cash**, at the final call.
- **Pricing:** ordinary ceiling **100% of \(A\)** below rating 3, **104%** from 3 to 4.5, **107%** thereafter; cost floor **+2**. A small **98%-of-\(A\)** attack is permitted only before tick **60**, below rating **3.25**, and with demonstrably adequate active supply.
- **Supply:** startup **six ticks**, steady maximum **50**; chunks **5%**, buffer **two ticks**. Offer **+2** only when purchasing currently visible free capacity that the planned sales can use; otherwise use list price. Remove automatic +5 escalation.
- **No permanent 115% purchasing:** restore the buffer over eight ticks, then buy forecast sales.
- **Endgame and anti-DNQ:** shared rules.

The additional attack gate is exact:

```text
attack_price = ordinary_target_price with competitive multiple replaced by 0.98
attack_demand = demand(store, attack_price)

attack_allowed =
    tick < 60
    and rating < 3.25
    and after_shopping_stock >= attack_demand
    and min(scheduled_active_deliveries over next 5 ticks) >= attack_demand
    and attack_price >= effective_delivered_cost + 2

if not attack_allowed:
    use ordinary_target_price
```

This does not assume that a queue premium displaces active contracts, or that more market share is automatically worth buying.

**What would establish an improvement:** compare these against enhanced_v2 on the same maps and seats, and separately ablate the second-store budget, removal of deep discounts, and startup/renewal corrections. Record store-adjusted operating profit, ticks without sellable stock, procurement premiums, overflow, and cancellation losses; those measurements distinguish the proposed mechanisms far better than another aggregate leaderboard.

In the JSON, cash shares and value shares are fractions; `snipe_step_pct` is a percentage. Named shared procedures refer to the exact rules above.

[
  {
    "name": "astra_merchant_v3",
    "based_on": "astra_merchant",
    "cash_share_first": 0.55,
    "cash_share_next": 0.90,
    "value_share": 0.60,
    "reserve_ticks": 4,
    "reserve_floor": 3000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "Disabled.",
    "snipe_step_pct": 0.5,
    "closing_markup": 1.03,
    "min_quality": 0.70,
    "max_leads_parallel": 2,
    "anti_dnq": "Shared qualification procedure: at L<=1.5*Z+2 remove quality threshold, raise cash ceiling to at least 80%, use market quantile 0.80, and remove total-spend limit; at L<=Z+2 remove value cap, retain only 4*minimum_list_price seed cash, and use quantile 0.95; on final lot permit full-cash final-call bid.",
    "price_ceiling_by_rating": [
      [2.5, 1.00],
      [4.0, 1.04],
      [5.01, 1.07]
    ],
    "attack_phase": null,
    "cost_floor_add": 2,
    "startup_duration": 4,
    "steady_duration": 50,
    "premium": "0 initially; +1 after a missed activation despite previously visible free capacity sufficient for the chunk; maximum +1.",
    "chunk_share": 0.10,
    "stock_target_ticks": 1.5,
    "new_rules": "Target up to 2 profitable stores. Normal total auction spend<=90000. V=(H-3)*incremental portfolio operating profit, including cannibalization and supply limits. Use shared market-bid procedure with quantile 0.65. Halve min_quality after 50% of lots close; set to 0 after 75%. Audit all fallback bids, not only leaders. Forecast procurement at target operating price before inventory-clearing adjustment. Use shared 65%-of-liquid-cash duration selection, one-unit minimum orders, eight-tick buffer restoration, no routine active cancellation, and shared terminal dynamic program."
  },
  {
    "name": "astra_portfolio_breaker_v3",
    "based_on": "astra_cap_breaker",
    "cash_share_first": 0.70,
    "cash_share_next": 0.90,
    "value_share": 0.75,
    "reserve_ticks": 3,
    "reserve_floor": 2000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "Disabled; remove the 60%-of-richest-rival-plus-one opening bid.",
    "snipe_step_pct": 1.0,
    "closing_markup": 1.08,
    "min_quality": 0.85,
    "max_leads_parallel": 2,
    "anti_dnq": "Shared qualification procedure: at L<=1.5*Z+2 remove quality threshold, raise cash ceiling to at least 80%, use market quantile 0.80, and remove total-spend limit; at L<=Z+2 remove value cap, retain only 4*minimum_list_price seed cash, and use quantile 0.95; on final lot permit full-cash final-call bid.",
    "price_ceiling_by_rating": [
      [2.0, 1.00],
      [3.5, 1.06],
      [5.01, 1.075]
    ],
    "attack_phase": null,
    "cost_floor_add": 2,
    "startup_duration": 4,
    "steady_duration": 50,
    "premium": "0 initially; +1 after a missed activation despite previously visible free capacity sufficient for the chunk; maximum +1.",
    "chunk_share": 0.10,
    "stock_target_ticks": 1.0,
    "new_rules": "Target up to 2 productive stores. Normal total auction spend<=92000. Value incremental portfolio profit, subtracting cannibalization. Use shared market-bid procedure with quantile 0.80. Halve min_quality after 50% of lots close; set to 0 after 75%. Audit all fallback exposure. Procure against target operating price, not an inventory-forced closed price. Use shared affordable-duration selection with one-unit orders, no routine active cancellation, eight-tick buffer restoration, and shared endgame."
  },
  {
    "name": "astra_capacity_raider_v3",
    "based_on": "astra_capacity_raider",
    "cash_share_first": 0.40,
    "cash_share_next": 0.90,
    "value_share": 0.60,
    "reserve_ticks": 6,
    "reserve_floor": 4000,
    "bid_timing": "last_call_snipe",
    "early_jump_rule": "Disabled.",
    "snipe_step_pct": 0.3,
    "closing_markup": 1.01,
    "min_quality": 0.60,
    "max_leads_parallel": 1,
    "anti_dnq": "Shared qualification procedure: at L<=1.5*Z+2 remove quality threshold, raise cash ceiling to at least 80%, use market quantile 0.80, and remove total-spend limit; at L<=Z+2 remove value cap, retain only 4*minimum_list_price seed cash, and use quantile 0.95; on final lot permit full-cash final-call bid. If cash cannot fund the normal six-tick startup, use a four-tick one-unit seed contract.",
    "price_ceiling_by_rating": [
      [3.0, 1.00],
      [4.5, 1.04],
      [5.01, 1.07]
    ],
    "attack_phase": {
      "multiple": 0.98,
      "until_tick": 60,
      "until_rating": 3.25
    },
    "cost_floor_add": 2,
    "startup_duration": 6,
    "steady_duration": 50,
    "premium": "+2 only for currently visible free capacity usable by planned sales; otherwise +0. Never escalate automatically because a contract is queued.",
    "chunk_share": 0.05,
    "stock_target_ticks": 2.0,
    "new_rules": "Target up to 2 profitable stores. Normal total auction spend<=85000. Use shared market-bid procedure with quantile 0.55. Halve min_quality after 50% of lots close; set to 0 after 75%. Permit attack only if tick<60 AND rating<3.25 AND stock_after_shopping>=demand_at_attack_price AND minimum_scheduled_active_delivery_over_next_5_ticks>=demand_at_attack_price AND attack_price>=effective_cost+2. Otherwise use ordinary price. Restore buffer over 8 ticks, then procure forecast sales without permanent 115% ordering. Use shared affordability, fallback-exposure, queue, renewal, and endgame rules."
  }
]