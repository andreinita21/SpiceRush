I’d build an SSE-driven bot that forecasts **terminal net worth**, recalculating prices, supply and store values each tick. The numbers below assume the local 100,000-cash, 50-tick preset; competition settings must replace those assumptions.

Target **two profitable stores**, preferably serving multiple zones. Value each by incremental game profit after supply costs, competition, shelf limits and cannibalization. On the bundled map, Malachite and Badlands initially reach approximately 200 and 197.5 customers respectively if every store is owned with equal ratings. Ownership can change those values substantially.

Cap first-store bidding at **40,000**, second-store bidding at **30,000**, and each bid at **60% of forecast incremental operating profit**. Plan around 55,000 total spend, retaining at least 30,000 for supply. Place inexpensive opening bids on acceptable stores, then selectively outbid near closing, allowing latency and the 500-ms cooldown. If still storeless halfway through, broaden the shortlist immediately.

The demand model must reproduce the server’s rounding:
`customers = round(population × rating / total eligible ratings)`;
`demand = round(round(customers × 1.5) × max(0, 1 − price/R))`.
Here **R = 3 × mean listed supplier price = 65.5714** on the bundled map. Customers choose by rating; cheap prices do not directly steal their allocation.

Search integer prices using expected profit and future rating effects. With effective acquisition cost 20.4, the continuous profit optimum is approximately **43**, before rounding, inventory constraints and competition. Avoid blindly following rivals’ likely cost-plus prices.

Full fulfillment earns **+0.004 rating/tick**, offsetting an **8% premium** over the sales-weighted zone average. That is a useful candidate, not a compulsory ceiling: a higher price can earn more over a short game despite rating losses. Sole-selling zones have no price penalty. While shelves are empty awaiting delivery, price at **66** to avoid willing-demand stockout penalties. Infer competitive pressure from observed rating changes when rivals’ prices are hidden.

Use the cheapest capacity that can actually activate, splitting orders across suppliers when necessary; pay a one-unit premium only when its expected benefit exceeds its cost. Match quantities to forecast sales.

Exploit contract timing carefully: a five-tick, 100-unit contract at 18 costs **9,000**, activates at tick 1 and delivers from tick 2. Cancel after tick 4’s third delivery for **2,880 back**: effective cost **20.4/unit**, versus **22.5** if allowed to expire. Submit its replacement after tick 3, verifying spare activation capacity; otherwise compare buffering or normal expiry. Never use duration 1.

At the finish, optimize **cash + inventory × cheapest listed cost + live-contract cancellation value**. Stores contribute zero. Avoid surplus purchases and preserve profitable final deliveries; live refunds already count without cancellation.

```json
{
  "label": "Cash First Rolling Supply",
  "typical_rival_prediction": "Most teams will adapt the reference bot with roughly 30-percent store bids, fixed cost-plus prices and reactive contract renewal.",
  "stores_targeted": 2,
  "first_store_max_bid_pct_of_budget": 40,
  "second_store_max_bid_pct_of_budget": 30,
  "expected_total_auction_spend_pct": 55,
  "bid_timing": "mixed",
  "store_valuation": "expected_profit_over_game",
  "prefers": "multi_zone_stores",
  "parallel_auction_plan": "Track all outstanding bids including possible fallback awards, keep worst-case purchases within the cash reserve and store cap, stagger attempts by the global cooldown, and verify actual owners after descending-high-bid settlement.",
  "no_store_safeguard": "If storeless halfway through the auction, broaden to every profitable remaining store and prioritize securing one within the first-store cap.",
  "pricing_rule": "other: integer-price optimization of forecast terminal net worth with no fixed zone-average offset",
  "price_vs_zone_average_pct": 0,
  "uses_rating_mechanics": true,
  "rating_insight": "Full fulfillment offsets an 8-percent premium over the sales-weighted average in competing zones, while sole-selling zones have no price penalty and zero willing demand has no fulfillment penalty.",
  "contract_duration_rule": "Normally use the affordable duration cap, five ticks in the local preset, and optimize shortened endgame contracts including refunds rather than forcing expiry at the final tick.",
  "rolls_or_cancels_contracts": true,
  "supplier_choice": "diversified",
  "game_length_assumption": "Use 50 ticks only as the local baseline and obtain the organizer's actual playingTicks and simulation settings before valuing stores.",
  "opponent_modelling": "light",
  "biggest_edge_claimed": "Combine profit-based pricing with precisely timed contract replacement and cancellation to reduce delivered unit cost without interrupting sales.",
  "files_read": [
    "README.md",
    "docs/GAME_MANUAL.md",
    "playbot/README.md",
    "playbot/internal/strategy/naive.go",
    "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java",
    "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java",
    "game-server/src/main/java/com/hackathon/retail/service/PricingService.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractService.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java",
    "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java",
    "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java",
    "game-server/src/main/java/com/hackathon/retail/config/AuctionBidLimiter.java",
    "game-server/src/main/java/com/hackathon/retail/repository/SupplierContractRepository.java",
    "game-server/src/main/java/com/hackathon/retail/api/GameController.java",
    "game-server/src/main/java/com/hackathon/retail/dto/GameInitRequest.java",
    "game-server/src/main/resources/config/suppliers.yaml",
    "game-server/src/main/resources/config/zones.yaml",
    "game-server/src/main/resources/config/stores.yaml"
  ]
}
```
