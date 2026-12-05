I read only README.md and docs/GAME_MANUAL.md, and wrote no files and ran nothing.

**Strategy: rating-aware profit maximiser.**

**Economics.** On the default map the average listed supplier price is about 21, so the reservation price R is about 63. A contract running the 5-tick maximum is paid for 5 ticks but delivers only 4 times. That makes the real cost per unit about 18 × 5/4 = 22.5. Profit per customer, 1.5·(1−p/R)·(p−c), peaks at p = (R+c)/2 ≈ 42, not at R/2 ≈ 31 as the manual's "revenue peak" suggests. I read every number from `/game/state` and `/suppliers` at runtime and never hardcode the map.

**Auction.**
- **Valuation.** Each store's value is profit per tick × playingTicks × 0.5 (a discount for uncertainty).
  - Profit per tick is min(customers × 1.5 × (1−p*/R), shelf capacity) × (p*−c).
  - Customers are the sum over the store's zones of population divided by the number of stores in that zone. With about 20 teams × 2 slots against about 24 stores, I assume every store ends up owned.
- **Preference.** This valuation favours multi-zone stores with large shelves.
- **Bid caps.**
  - First store: at most min(value, 35% of 100k).
  - Second store: at most min(value, 25%).
  - Expected total spend is about 40%. At least 30% of cash always stays in reserve for stock.
- **Timing.** I stay silent until about 3.5 s before the deadline. Then I bid about 40% of my cap and raise by max(100, 3%) on each 500 ms cooldown until I reach the cap. I stop 0.8 s before the deadline to allow for latency.
- **No-store safeguard.** Not winning a store at all (DNQ) is the worst outcome. If I still have no store and the remaining rounds are no more than the storeless teams + 3, I raise the cap to 70% of cash and bid on every remaining store.
- **ZONE_PARALLEL.** I lead in at most (2 − stores owned) rounds at once, and the leading bids together must stay within the auction budget.

**Pricing.**
- **The moment I win a store,** I set its price to R or higher. Nobody is then willing to buy, so the 1–2 ticks before the first delivery cost no stockout penalty (the penalty would otherwise be up to −0.04 per tick).
- **Default price** is about 8% above the zone average, but no higher than (R+c)/2 and no lower than c+6. At 100% fulfilment the +0.004 rating reward offsets the −0.004 that an 8% premium costs, so the rating stays flat.
- **The zone average is hidden by default,** so I infer it from my own rating change. The price part of the change is total change − fulfilment part, and for a single-zone store avg = p / (1 − priceAdj/0.05).
- **If the shelf limits sales,** I raise the price until willing demand matches stock.
- **Game length.**
  - For games of 60 ticks or fewer, and in the last 10% of any game, I price at the profit optimum (R+c)/2, because the lost rating can no longer cost much.
  - On the final tick I pick the price that maximises p·sold + 18·leftover.
  - In stores where I am the only seller, the rating has no price effect, so I always price at the profit optimum.

**Supply.**
- I sign one maximum-length contract every (duration − 1) ticks, which gives continuous deliveries.
- Quantity per tick ≈ 1.05 × forecast willing demand − inventory/4, capped at shelf capacity minus expected leftover.
- I use the cheapest supplier whose free capacity (capacityPerTick − usedCapacity) fits the order, at its listed price. If an order is still queued after one tick, I cancel it and resubmit to the next-cheapest supplier or at +1.
- I cancel contracts that would overflow the shelf. Cancelling an active contract leaves net worth unchanged at that moment, while overflow is simply lost.
- Near the end I shorten contracts so they finish at the last tick.

**Opponents.** Light modelling: zone-stats for who owns what and their ratings, auction events to count each team's stores, and the inferred zone averages.

```json
{
 "label": "Rating-neutral margin maximiser",
 "typical_rival_prediction": "Most bots will be reference-bot derivatives that overbid early auction rounds, price near half the reservation price (~30) or undercut it, and order fixed quantities, causing stockouts and shelf overflow.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 35,
 "second_store_max_bid_pct_of_budget": 25,
 "expected_total_auction_spend_pct": 40,
 "bid_timing": "mixed",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "Lead in at most (2 - owned) rounds at once, keeping the sum of concurrent leading bids within the auction budget so any combination of wins stays affordable.",
 "no_store_safeguard": "If still storeless when remaining rounds are no more than storeless teams + 3, raise the cap to 70% of cash and bid on every remaining store.",
 "pricing_rule": "above_average_within_rating_tolerance",
 "price_vs_zone_average_pct": 8,
 "uses_rating_mechanics": true,
 "rating_insight": "At 100% fulfilment the +0.004 reward exactly offsets the price penalty of being 8% above the zone average, and pricing at or above the reservation price before the first delivery avoids any stockout penalty.",
 "contract_duration_rule": "Always use the maximum allowed duration, rolled every (duration - 1) ticks so deliveries are continuous, and shortened near the end so the last contract finishes on the final tick.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "other: cheapest supplier with enough visible free capacity at listed price; if still QUEUED after a tick, cancel and resubmit to next-cheapest or at +1",
 "game_length_assumption": "Unknown and organizer-configured, so everything is computed from playingTicks: games of 60 ticks or fewer (default 50) price at the (R+c)/2 optimum, longer games protect rating and switch to the optimum only in the last 10%.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Pricing near the true profit optimum (R+c)/2 instead of the revenue peak R/2, while keeping the rating flat by inferring the hidden zone average from our own rating changes.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md"]
}
```
