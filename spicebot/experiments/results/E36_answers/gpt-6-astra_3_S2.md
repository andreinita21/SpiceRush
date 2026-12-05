I’d build an SSE-driven bot that maximizes **projected terminal net worth**, recalculating from the actual map and organizer-supplied game length. No fixed policy guarantees victory against unknown opponents.

Target **two profitable stores**, preferably serving multiple zones. Value their incremental sales after supply costs, rating changes, shelf limits and competition—including cannibalization between our stores. Auction payments have **zero resale value**. With 100,000 starting cash, cap first/second bids at **35,000/25,000**, further limited by projected operating profit; budget roughly **40,000 total**. Bid minimally early, then selectively outbid near closing with measured latency allowance. Never leave qualification entirely to the last auction.

Implement the server’s rounded demand:
`customers = round(population × rating / totalRating)`;
`demand = round(round(customers × 1.5) × max(0, 1 − price/R))`.
Here **R = 3 × mean listed wholesale price = 65.57** on the bundled map. Search integer prices using remaining-game profit. With effective supply cost 20.40, the unconstrained profit optimum is approximately **43**, before rating effects—not the revenue optimum of 33. At equal ratings with every store owned, Malachite offers approximately **104 units/tick at 43**.

Fully satisfying demand earns **+0.004 rating/tick**; an empty willing market costs **−0.04**. Full fulfillment offsets an **8% premium over the sales-weighted zone average**, but that is a sustainability threshold, not necessarily maximum profit. Infer price pressure from our fulfillment and rating changes; rival prices are normally hidden. While empty, price at **66** to eliminate willing demand.

Prefer available cheap supply, paying **+1/unit** only when activation priority justifies it; active contracts cannot be displaced. Match deliveries to demand.

Exploit contract timing carefully: submit a five-tick contract at tick 0, activate at 1, receive deliveries at 2–4, then cancel at 4. At 18/unit, net cost is `(5 − 0.8×2)×18 / 3 = 20.40` per delivered unit, versus **22.50** through expiry. Submit replacement at 3 and confirm activation at 4 before cancelling; this requires overlapping capacity. Otherwise compare continuation against cancellation explicitly.

At the finish, optimize **cash + inventory×18 + live-contract refund value**. Preserve valuable live contracts; shorten final orders to avoid unnecessary prepayment.

{
  "label": "Adaptive Margin and Contract Recycling",
  "typical_rival_prediction": "Most rivals will adapt the reference bot with percentage bids, fixed wholesale markups and reactive replenishment.",
  "stores_targeted": 2,
  "first_store_max_bid_pct_of_budget": 35,
  "second_store_max_bid_pct_of_budget": 25,
  "expected_total_auction_spend_pct": 40,
  "bid_timing": "mixed",
  "store_valuation": "expected_profit_over_game",
  "prefers": "multi_zone_stores",
  "parallel_auction_plan": "Track all potentially winning bids, including fallback bids, reserve cash for their worst-case settlement, stagger attempts by cooldown and verify actual owners.",
  "no_store_safeguard": "Pursue affordable fallback stores throughout the auction and prioritize qualification as remaining opportunities shrink, retaining the first-store ceiling.",
  "pricing_rule": "other: integer optimisation of remaining-game net worth; zero below means no fixed zone-average offset",
  "price_vs_zone_average_pct": 0,
  "uses_rating_mechanics": true,
  "rating_insight": "Full fulfillment offsets an 8% sales-weighted price premium; singleton selling zones have no price penalty, and zero willing demand avoids stockout penalties.",
  "contract_duration_rule": "Normally use the configured maximum, five ticks locally, but compare early cancellation, expiry and shorter terminal contracts using exact delivery and refund timing.",
  "rolls_or_cancels_contracts": true,
  "supplier_choice": "cheapest_with_premium_bids",
  "game_length_assumption": "Use organizer-supplied playingTicks; 50 ticks is only the local baseline, not an assumed competition duration.",
  "opponent_modelling": "light",
  "biggest_edge_claimed": "Combine profitable pricing with continuous supply and cancellation timing that reduces effective procurement cost.",
  "files_read": [
    "README.md",
    "docs/GAME_MANUAL.md",
    "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractService.java",
    "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java",
    "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java",
    "game-server/src/main/java/com/hackathon/retail/service/PricingService.java",
    "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java",
    "game-server/src/main/resources/config/suppliers.yaml",
    "game-server/src/main/resources/config/zones.yaml",
    "game-server/src/main/resources/config/stores.yaml",
    "playbot/README.md",
    "game-server/src/main/java/com/hackathon/retail/repository/SupplierContractRepository.java",
    "playbot/internal/strategy/naive.go",
    "game-server/src/main/java/com/hackathon/retail/api/GameController.java",
    "game-server/src/main/resources/application.yml",
    "game-server/src/main/resources/application-local.yml"
  ]
}
