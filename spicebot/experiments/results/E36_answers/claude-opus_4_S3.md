**What the typical rival will do:** Most AI-built bots copy the manual's hints. They value stores by population per competitor, bid in small steps up to a fixed share of their budget, and set a price of about 33, which is half the reservation price of 65.6 and maximises revenue rather than profit. Then they keep buying from the cheapest drill at its listed price and set the contract length once, without managing the timing around it.

**The bot I'd build: "Margin Sniper"**

*Numbers from the source:* average listed price = 153/7 = 21.86, so reservation price R = 3 × 21.86 = 65.6. A store only sells to the customers it is given, and rivals' prices only reach it through the slow rating drift. So each store is close to a small monopoly, and its profit-maximising price is (R + c)/2, where c is our real unit cost.

1. **Pricing (biggest edge).**
   - With c ≈ 21.5, the price is **≈43**. That is about 30% above the field's ~33. At 100 customers, profit is ~1,100 per tick against ~860 for the field (~+30%).
   - Rating guard: selling 100% of the units customers want gives +0.004 rating per tick. That exactly offsets a price **8% above the zone average** (0.004/0.05). So for most of the game the price is capped at zone average × 1.08. The cap rises toward 43 as the remaining ticks run out.
   - In short games (~50 ticks) the rating loss costs little, so we price at ~43 from the start.
   - In zones where we are the only store selling, there is no price effect on rating, so we always price at (R + c)/2.
2. **Rating tricks.**
   - When the shelf is empty (ticks 1–2, or a supply gap), set the price to ≥66. Nobody wants to buy, so the stockout penalty is zero instead of up to −0.04 per tick.
   - Rivals' prices are hidden, but we can work out each zone's average from our own rating change: rating change minus our known fulfilment term.
   - We watch `zone-stats` for rivals whose rating collapses after stockouts, because our share of customers grows when they do.
3. **Contracts.**
   - Use the longest allowed duration, floor(0.1 × T). Submit replacements 2 ticks before the old contract ends.
   - Refund quirk (ContractRefundCalculator): the refund counts the activation tick, so it covers one more tick than is actually left. Cancelling an ACTIVE contract after its second-to-last delivery refunds 0.8 × 2 ticks of cost for 1 lost delivery.
   - At D=5 that cuts the effective cost from 1.25× to 1.13× the list price. It only helps when D ≥ 3, and we only cancel once the replacement is ACTIVE.
   - Order about 1.15× the expected units customers want (not shelf capacity). Leftover stock is scored at 18, so overstocking costs little.
   - Time the last contracts to end exactly at tick T.
4. **Suppliers.** Offer the list price +1 at the two cheapest drills (18 → 19, 19 → 20). The queue is sorted by offered price, so we activate ahead of every bot offering the list price, and we alternate between the two drills when renewing.
5. **Auction.**
   - Value each store as customers × margin × remaining ticks: ~45k for a single-zone store and ~90k for a two-zone store at 50 ticks, scaled to T. Our ceiling is 0.5 × value, capped so that **≥25% of cash** stays free for stock.
   - Two stores in the same zone pull the zone average toward our own price, so that pair gets a bonus.
   - Timing: stay silent, then bid the high bid +1% about 400–700 ms before the deadline, adjusted for measured latency. The 500 ms cooldown and the 250 ms broadcast poll leave rivals almost no time to answer.
   - Against one-shot or fixed-ceiling bidders, this means we pay their ceiling +1, not ours. We read rivals' balances from `/leaderboard`, so we never bid above what any eligible rival can actually pay.
6. **No-store safeguard.** Finishing with no store ranks the team below every team that has one (DNQ), so this is critical. If we still have no store when the remaining rounds are no more than the rivals with free slots plus 2, the ceiling rises to 80% of cash. We also place a 1-coin bid on any round that no one else has bid on.

```json
{
 "label": "Margin Sniper with rating guard",
 "typical_rival_prediction": "Bid incrementally up to a fixed budget share on high population-per-competitor stores, price near half the reservation price (~33), and buy from the cheapest supplier at its listed price.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 40,
 "second_store_max_bid_pct_of_budget": 25,
 "expected_total_auction_spend_pct": 40,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "Bid on several rounds of a batch, with ceilings kept so any combination we win stays affordable, and place second-highest backup bids where the leader leads multiple rounds or is short of cash, to win the fallback award.",
 "no_store_safeguard": "With no store and remaining rounds no more than the rivals with free slots plus 2, raise the ceiling to 80% of cash and place a 1-coin bid on any round nobody else has bid on.",
 "pricing_rule": "above_average_within_rating_tolerance",
 "price_vs_zone_average_pct": 8,
 "uses_rating_mechanics": true,
 "rating_insight": "100% fulfilment (+0.004 per tick) exactly cancels a price 8% above the zone average, and pricing at or above the reservation price (66) while the shelf is empty sets willing demand to zero, so a stockout costs no rating.",
 "contract_duration_rule": "Always the maximum floor(0.1 x playingTicks); submit replacements 2 ticks before the old contract ends, cancel the old one after its second-to-last delivery to collect the refund that counts one extra tick, and time the last contracts to end exactly at the final tick.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "Read playingTicks from the organizers' settings (default 50) and scale store values, how much weight rating gets, and the end-game price rise to the ticks remaining.",
 "opponent_modelling": "heavy",
 "biggest_edge_claimed": "Pricing at the profit-maximising ~43 instead of the revenue-maximising ~33 most bots will use, while managing the rating loss through the 8% tolerance and the empty-shelf reservation-price trick.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java", "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java", "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml", "playbot/internal/strategy/naive.go"]
}
```

I wrote no files, ran no game programs and did no web search. To list file names I ran `find` twice, only inside the organizers folder (`game-server/src/main` and `playbot`); the Read tool cannot open directories.
