I'd build a **"Stocked-Shelf Rating Squeeze"** bot. The idea is to keep our shelves full so our rating rises while rivals run out of stock and lose theirs, price above the zone average by only as much as the rating can absorb, and bid hard for stores only at the end of each auction round. These are recommendations from reading the code. I did not run the server or the bot, and none of the numbers have been tested in a game.

**The formulas that matter (default map)**
- **Price ceiling:** customers stop buying at about 65.6. That is 3 × 21.86, the average listed supplier price.
- **Price targets:** without supply limits, the profit-maximising price is about 42–43, i.e. (65.6 + unit cost) / 2. The price that maximises revenue alone is about 33.
- **Customers per store:** a store gets its zone's population × our rating ÷ the sum of the owned stores' ratings. Multi-zone stores are worth about twice a single-zone store. Malachite Salt Shop gets about 200 customers per tick and Badlands Spice Vault about 197, against about 97 for a store in a three-store zone.
- **Rating per tick:** a stockout costs up to −0.04 (selling nothing). Selling 100% earns only +0.004. Being 10% off the zone price average moves the rating by 0.005. The zone average is weighted by units sold, so the more of the zone we sell, the less our premium counts against us.
- **Contracts:** a D-tick contract delivers only D−1 times, so the 18 supplier really costs about 22.5 with the 5-tick cap. Cancelling refunds 80% of the remaining ticks plus one extra tick.
- **Score:** leftover inventory counts at 18 per unit, live contracts at their refund value, and the money paid for stores counts for nothing.

**Expected rivals:** most teams will start from the reference bot. It bids 30% of its balance (30,000) the moment a round opens, stops after one store, prices at 1.2 × supplier cost (about 22–29) and orders 10 units per tick. Those stores will run out of stock, their ratings will sink toward the 0.5 floor, and their customers will come to us.

**Auction**
- Value each store as expected customers × about 11 profit per customer per tick × remaining ticks, then subtract a 30% risk discount.
- Rank stores: multi-zone first, then stores in 3-store zones.
- Bid ceilings are 45% of the budget for the first store and 25% for the second, always keeping at least 30,000 cash for stock.
- Bid at the last moment: one bid at the current high + 1 about 1.2 s before the deadline, and another about 0.6 s before if we were outbid. The bid cooldown and the fixed deadline stop rivals from answering.
- Track teams that already have 2 stores or have spent their cash. Late rounds have few bidders left, so go there for cheap stores.
- **If the organisers run parallel auctions:** lead on 3–4 stores at once. After our 2 wins the server skips our other bids at no cost.
- **Safeguard:** if we still have no store when only 4 rounds are left, raise the ceiling to 60% on anything left. Ending with no store means the DNQ classification.

**Pricing (re-check every tick)**
- Price about 8% above the zone's sales-weighted average. That is the point where the +0.004 reward for full stock cancels the price penalty, so the rating holds steady.
- In zones where we are the only store selling, use the profit-maximising price of about 42.
- If supply is short, raise the price until willing demand roughly equals our stock. A stockout is measured against willing demand, so this avoids the penalty and earns more per unit.
- Stay between 30 and 45.
- In the last 3 ticks, ignore the rating and price to clear the shelf, never below 18.

**Supply**
- Forecast units per tick per store as customers × 1.5 × (1 − price/65.6).
- Keep about 1.5 ticks of stock on the shelf and never let it overflow.
- Sign two staggered contracts per store with different suppliers, each at the maximum length, so capacity freed by one expiring contract never leaves a gap.
- Buy from the 18 and 19 suppliers first, offering 1–2 above their listed price to jump the queue, and move to the 22–23 suppliers when those are full.
- Cancel only surplus contracts. Choose end-game contract lengths so each ends near the final tick.
- To find the game length, send one deliberately too-long contract at the start of play. The server rejects it at no charge with a message naming the maximum length, which is 10% of the game's ticks.

**Biggest edge:** we always have stock, while rivals run out and their ratings sink, so we end up with most of each zone's customers. Once most of the zone's sales are ours, the zone average is mostly our own price, so we can charge 38–43 with almost no rating cost.

```json
{
 "label": "Stocked-Shelf Rating Squeeze",
 "typical_rival_prediction": "Most teams will run reference-bot variants that bid about 30% of balance immediately on the first rounds, price near 1.2x supplier cost, and under-order supply so their stores stock out and their ratings collapse.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 45,
 "second_store_max_bid_pct_of_budget": 25,
 "expected_total_auction_spend_pct": 45,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "Under ZONE_PARALLEL, lead on 3-4 value-ranked stores at once because rounds close highest-bid first and the server skips us for free once we hold the 2-store cap.",
 "no_store_safeguard": "If we still have no store when 4 rounds remain, raise the ceiling to 60% of budget and bid on whatever is left, since late rounds have few eligible bidders and no store means DNQ.",
 "pricing_rule": "above_average_within_rating_tolerance",
 "price_vs_zone_average_pct": 8,
 "uses_rating_mechanics": true,
 "rating_insight": "Stockouts (up to -0.04 per tick) dominate the rating, and the zone average is weighted by units sold, so a store that always fills willing demand and sells most of the zone's units can charge a premium at almost no rating cost while rivals who run out sink toward the 0.5 floor.",
 "contract_duration_rule": "Use the maximum duration (10% of playing ticks), staggered as two overlapping contracts per store on different suppliers so capacity never lapses, with quantities set to forecast willing demand plus about 1.5 ticks of shelf buffer, and end-game contracts sized to end at the final tick.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "Unknown until play starts, so assume the 50-tick default for auction valuation, then read the exact length from the server's contract-length limit (sent back on a deliberately too-long, uncharged contract request) and rescale.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Never running out of stock while reference-bot rivals do sends their customers to us through the rating split, and once we sell most of a zone the sales-weighted average is mostly our own price, so we keep a 38-43 price with almost no rating penalty.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java", "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml", "playbot/internal/strategy/naive.go", "playbot/cmd/bot/main.go"]
}
```
