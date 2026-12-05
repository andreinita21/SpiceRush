**Strategy: profit-bounded auction, monopoly-style price, rolling 5-tick contracts**

Formulas confirmed from SimulationEngine, AuctionService, ScoringService and GameProperties.

**Economics**
- Default map: average wholesale is about 21.9, so the reservation price is about 65.6 (k=3).
- Profit per unit sold is (p-c)(1-p/R). With the cheapest supplier at 18-19 this peaks at p ≈ (R+c)/2 ≈ 42, not at the revenue peak of about 33.
- A zone of 400 people split across 4 equal stores gives 100 customers and 150 max demand. At p=40 that is about 59 units per tick, so margin is about 1.3k per tick per store-zone.
- A two-zone store is worth roughly 2.5k per tick. Over 45 or more ticks that is about 100k, against 100k starting cash.
- The auction price is a pure sunk loss in net worth, because stores have no resale value. The only quantity that matters is expected profit minus the bid.

**Auction**
- Bid on 2 stores (the cap), valued by expected profit: the sum over its zones of population divided by (competitors in that zone + 1), times the margin.
- Prefer multi-zone stores in thin zones, such as Aloe Water Market (Aloe and Drywell), Addax Dry Goods (Hoopoe and Aloe) and Badlands Spice Vault.
- Ceilings are 45% of budget for the first store and 30% for the second. Keep at least 20% as stock cash, because contracts are prepaid.
- Expected total spend is about 50%, since I would rather lose an overpriced store than win it.
- Round deadlines never extend, so snipe. Send the bid about 1.5 s before the deadline and retry once about 0.6 s before it; the 500 ms cooldown allows exactly that. Do not bid early, because early bids only reveal your ceiling and trigger outbidding.
- Safeguard against DNQ (no store won): in the last third of the rounds, if I own nothing, bid on the cheapest or least contested open stores up to 60% of cash. A store won at any price beats being classified DNQ.
- In ZONE_PARALLEL mode, bids don't reserve cash. I would bid on several stores, but only with ceilings that I can afford even if I win both, because a later win simply fails if I'm out of cash or slots.

**Pricing and ratings**
- Set the price during the auction, before the first delivery; an unpriced store sells at 0.
- The rating price term is tiny: a price 20% above the zone average costs about -0.01 per tick. Fulfillment moves the rating by +0.004 per tick at best, but -0.04 per tick at zero stock.
- So never stock out, and sign supply on the first PLAYING tick. Demand is counted even before the first delivery.
- Start at 40 (about 10-20% above what rivals will likely charge).
- If the rating falls below 2.5 or the zone average drops sharply, move toward the average; re-check every 3 ticks.
- Undercutting the zone average to chase rating is not worth the lost margin.

**Supply**
- The maximum contract duration is 10% of game length (5 ticks at 50).
- Submit renewals when the old contract has 2 ticks left, so activation lag (one tick to activate, first delivery one tick later) never leaves the shelf empty.
- Quantity is about 1.15 times the expected willing demand, capped by shelf space. Overflow is discarded and still paid for.
- Take the cheapest supplier first (18, 19). Add a few percent to offeredPrice only if QUEUED contracts stall, since higher offers activate first. Fall back to the next-cheapest supplier if capacity is full.
- Stop signing contracts in the last 5 ticks. Undelivered contract value counts at only 80% in the score, and inventory is valued at the cheapest price of 18.
- Never cancel contracts.

**Opponents**
- Light modelling: watch the rating in `zone-stats` and ownership. Read `playingTicks` and the other settings from `/game/state` and the organizers rather than assuming defaults.

```json
{
 "label": "Sniped profit-capped multi-zone stores",
 "typical_rival_prediction": "Most bots will bid early and incrementally up to large fractions of their 100k on whatever store opens, then price near wholesale-plus-small-margin and sign 5-tick contracts at the cheapest supplier.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 45,
 "second_store_max_bid_pct_of_budget": 30,
 "expected_total_auction_spend_pct": 50,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "If ZONE_PARALLEL, bid on several stores in the batch with ceilings I can afford even if all are won, relying on the fact that bids do not reserve cash and a later win can fail for lack of cash or slots.",
 "no_store_safeguard": "In the last third of the rounds, if no store is owned, bid on the cheapest or least contested open stores up to 60% of cash, since DNQ is worse than overpaying.",
 "pricing_rule": "monopoly_optimum",
 "price_vs_zone_average_pct": 15,
 "uses_rating_mechanics": true,
 "rating_insight": "The price term of the rating moves only about 0.05 times the relative price gap per tick, so higher margin outweighs it, while a stockout costs up to -0.04 per tick, so never run dry (including before the first delivery).",
 "contract_duration_rule": "Always use the maximum allowed duration (10% of playingTicks), renew with a 2-tick overlap to cover activation lag, and stop signing in the last 5 ticks.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "Read playingTicks from game state and organizers (about 50 ticks by default), plan for roughly 45 productive ticks after setup, and wind down supply in the final 5.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Disciplined profit-based bid ceilings plus last-second sniping avoid the winner's curse on sunk auction costs while capturing the profit-maximising price (about (reservation + cost)/2) that price-war rivals will leave on the table.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java", "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml"]
}
```
