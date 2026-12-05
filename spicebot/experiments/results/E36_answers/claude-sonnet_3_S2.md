**Strategy: win one or two multi-zone stores, price near the profit optimum, and keep the shelf full.**

**What the code says**
- Customers are split by rating only, never by price. Price only sets your own willing demand: `round(max × (1 − p/R))`. Here R = 3 × the average supplier price, about 65.6. So rivals' cheap prices do not steal your customers.
- Profit per unit sold is `(p − c)(1 − p/R)`. With c ≈ 19 this peaks at p ≈ (R + c)/2 ≈ 42. Revenue alone peaks at 33, so pricing for revenue is too low.
- Rating moves slowly. Price effect is ±0.05 × the relative gap (about ±0.005 per tick). Fulfilment reward is at most +0.004. A stockout costs up to −0.04 per tick, so keeping stock is the only large rating lever.
- Score is cash + inventory at 18 + 80% of the remaining value of live contracts. The auction price is sunk.
- Customers per store are `pop × rating / sum of ratings`. With about 20 teams × 2 stores against 24 stores, every store will probably be owned. Assume equal ratings, so each store gets pop/n_stores in its zone.
- Best stores by customers per tick (stores serve one shared shelf across zones):
  - Malachite Salt Shop: 112 + 87 = about 200.
  - Badlands Spice Vault: about 197.
  - Addax Dry Goods, Aloe Water Market and Creosote Dry Goods: about 152 each.
- Malachite earns about 200 × 1.5 × 0.36 × 23 margin ≈ 2.4k per tick. Over about 45 ticks that is about 100k. Both top stores therefore have a ceiling far above the 100k starting cash.
- The auction has no deadline extension, and you pay your own bid. Bid just enough, late.
- Contracts cap at 5 ticks (10% of 50). A contract signed at tick T first delivers at T+2. Cheap suppliers (18 and 19, about 600 capacity each) will be contested.

**Bot**
1. **Auction.**
   - Rank stores by expected profit, `customers × 1.5 × (1 − p/R) × (p − 19) × ticks`.
   - Bid in two stages: an early opening bid to claim the leader slot, then a final bid 1.5 s before the deadline, respecting the 500 ms cooldown.
   - Cap the first store at 45% of cash and the second at 25%. Keep at least 30k for stock.
   - If no store has been won by the last third of the auction, raise the cap to 60% on any top-8 store.
2. **Pricing.** Set the price in the auction, before the first delivery. Start at 41. Cap it at 8% above the sales-weighted zone average, since going further costs rating. Re-price every 5 ticks.
3. **Supply.**
   - Order about 1.1 × willing demand per tick, roughly 120 for Malachite. The shelf holds 440, and overflow is lost.
   - Use the maximum duration.
   - Split across suppliers 18, 19 and 22, offering list price +1.
   - Sign the replacement contract two ticks before expiry, so the shelf never empties.
   - Never cancel contracts. In the last 5 ticks, shrink orders so inventory runs out at the end.

**Biggest risk:** a bidding war. If rivals bid up to full profit value, our cap means we lose the two best stores. The fallback is a second-tier multi-zone store at 100k less its price, which still beats not trading.

{
 "label": "Late-snipe multi-zone store profit-optimizer",
 "typical_rival_prediction": "Most bots bid early and incrementally on one or two large stores, price near or just under the zone average, and run the example bot's contract logic.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 45,
 "second_store_max_bid_pct_of_budget": 25,
 "expected_total_auction_spend_pct": 45,
 "bid_timing": "mixed",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "If ZONE_PARALLEL, bid at the deadline on the top 3 stores only, since bids reserve no cash and the highest bids close first.",
 "no_store_safeguard": "If no store is won by the last third of the auction, raise the cap to 60% on any top-8 store so the team is not left with no store.",
 "pricing_rule": "other: profit optimum (reservation price + supplier cost)/2, about 41, capped at 8% above the sales-weighted zone average",
 "price_vs_zone_average_pct": 5,
 "uses_rating_mechanics": true,
 "rating_insight": "Rating only moves by about 0.005 per tick from price and the stockout penalty is 10 times the reward, so never run out of stock and do not give away margin for rating.",
 "contract_duration_rule": "Always use the maximum allowed duration (10% of playingTicks, 5 by default) and sign the replacement two ticks before expiry because delivery lags signing by two ticks.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "diversified",
 "game_length_assumption": "Read playingTicks and auctionSettings from /game/state; plan for 50 ticks at 2 s, with the shelf stocked from tick 2.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Pricing near (R + c)/2 instead of undercutting the zone average, since customers are split by rating and not by price, combined with disciplined late sniping on multi-zone stores.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml"]
}

Note: I read only the opening of README.md. Its full output was truncated in my view. I did not open ContractService, PricingService or GameProperties; the contract and rating numbers come from the manual and SimulationEngine.
