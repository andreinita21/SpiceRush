**Typical AI-designed bot.** It bids for 1-2 stores by population per rival, spends 30-40% of cash, and prices at or slightly below the zone average (about 30-35, near the revenue-maximising point). It buys only the cheapest supplier (18) at maximum duration at tick 1, so cheapest-supplier capacity (593/tick) is oversubscribed and many contracts sit QUEUED and expire with no refund.

**Key formulas from the source.** Average listed wholesale is about 21.9, so the reservation price R is about 65.6 (k=3). Profit per customer is price × (1 − price/R) − cost × (1 − price/R), which peaks at p* = (R + c)/2, about 42-43. That is well above the revenue-maximising 33, and a 42 price earns about 13% more per customer than 33. The rating effect is weak: the price term is 0.05 × relative difference, so being 30% above average costs about 0.015 rating per tick. Fulfillment above 80% only adds up to +0.004 per tick, but a stockout subtracts up to 0.04. Priority one is never stocking out; priority two is pricing near the profit optimum.

**Auction.**
- Sequential rounds last 10 s with a 500 ms bid cooldown, and unowned stores get no customers.
- Target multi-zone stores in thin zones (3 stores, no overlap with big zones). Examples: Malachite Salt Shop (Sandsong 450 + Flint 350, shelf 440) and Badlands Spice Vault (Sandgrouse 400 + Sunflare 390).
- Value a store as sum over zones of (population / expected owned stores in that zone) × margin × ticks left. At about 200 customers, margin is roughly 2.5k per tick.
- Bid mixed: place cheap seed bids (1-3k) on every round as a no-store fallback, then snipe the targets with one bid about 1.2 s before the deadline and a backup about 0.6 s before it.
- First store: ceiling 55% of cash. Second store: ceiling 20%, usually bought late when rivals are capped or broke. Keep at least 30% of cash for contracts. Expected total spend is about 45%.
- If the server runs ZONE_PARALLEL, bids reserve no cash, so bid on 2-3 targets at once. The highest bid closes first, and a loss simply falls back to the next store.

**Pricing.** Open at 40, then reprice every 3 ticks. Infer the zone average from our own rating change, since rating delta minus the fulfillment term gives the price term. Move toward p* = (R + c)/2 but stay within about +10% of the inferred zone average, so ratings do not compound against us. If our rating falls below 2.5, drop to the zone average.

**Supply.**
- Order quantity is expected willing demand × 1.15, capped by shelf space (overflow is wasted).
- Use contracts of the maximum duration (5 ticks on the default game). Split each store's quantity into 2 staggered contracts offset by 2-3 ticks, so there is no supply cliff at expiry.
- Spread across 3-4 suppliers and add a +1 to +2 premium over list. Queued contracts activate by highest offered price, and expiry in the queue loses the whole prepayment.
- Roll over 2 ticks before expiry, because queue time eats the fixed lifetime.
- In the last 5 ticks buy only what will sell. Unsold stock is valued at 18, and contracts are valued at 80% of the remaining cost.

**Edge.** Most bots chase market share with low prices and fail to get supply. We price at the profit optimum, win the second store cheaply late in the auction, and secure supply with premium bids.

```json
{
 "label": "Snipe, profit-optimum pricing, premium supply",
 "typical_rival_prediction": "Most bots bid 30-40% of cash on the biggest-population store, price at or just under the zone average, and sign only cheapest-supplier maximum-length contracts at tick 1.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 55,
 "second_store_max_bid_pct_of_budget": 20,
 "expected_total_auction_spend_pct": 45,
 "bid_timing": "mixed",
 "store_valuation": "other: sum over zones of expected customers share times unit margin times ticks left, summed across the store's zones",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "If ZONE_PARALLEL, bid on 2-3 targets at once since bids reserve no cash, accepting that the highest bid closes first and a loss falls back to the next store.",
 "no_store_safeguard": "Place cheap seed bids of 1-3k on every round, keep 30% cash reserve, and if still storeless near the end, raise the ceiling to about 90% of cash on any remaining store.",
 "pricing_rule": "other: profit optimum (R+c)/2 around 40-43, capped near zone average +10%, repriced every 3 ticks",
 "price_vs_zone_average_pct": 108,
 "uses_rating_mechanics": true,
 "rating_insight": "The price effect on rating is tiny (0.05 scale) while a stockout costs up to 0.04 per tick, so never stock out and price for profit rather than undercutting.",
 "contract_duration_rule": "Always use the maximum allowed duration (5 ticks on the default 50-tick game), as 2 staggered contracts per store, rolled over 2 ticks before expiry; stop buying beyond what sells in the last 5 ticks.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "diversified",
 "game_length_assumption": "50 playing ticks by default, but read playingTicks and the contract-duration cap at runtime and discount store value by ticks remaining.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Pricing near the profit optimum instead of the revenue optimum, with premium diversified supply that rivals' cheapest-only contracts lack, wins on net profit rather than share.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml"]
}
```
