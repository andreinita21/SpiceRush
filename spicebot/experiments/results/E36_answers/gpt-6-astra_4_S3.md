Most AI-designed bots will target two high-population, multi-zone stores, bid late, buy from the cheapest supplier, and price near the immediate profit optimum. They will make similar valuations and replenishment decisions, crowding the same auctions and supplier queues.

I would build **Patient Bids, Reliable Margins**:

- **Buy profit cheaply.** Target two stores; cap the first at **35%** of starting cash and the second at **20%**, with **30% total spending** as the planning target. Normally also cap each bid at 70% of conservatively forecast operating profit over the configured game. Stores have **zero resale value**. Prefer overlooked stores over fashionable multi-zone locations; account for shared shelves and competition.
- **Avoid auction herding.** Place inexpensive early bids where acceptable, then make selective late bids with measured latency allowance. Respect the default **500 ms global cooldown**. In parallel auctions, budget for every outstanding bid—including outbid bids that can win through fallback. If remaining stores approach the number of storeless teams, prioritize securing one within the 35% ceiling.
- **Optimize actual margins.** Customers are `round(population × rating / totalRating)`; demand is `round(round(customers × 1.5) × max(0,1−price/R))`. Default-map **R = 65.57**. Start around **44**, then evaluate integer prices against supply, rounding, and remaining ticks. Fully serving demand earns **+0.004 rating**; pricing 6% above the actual sales-weighted average costs **0.003**, leaving **+0.001**. Include that price as a candidate, not an absolute constraint. Infer the effective comparison average from our fulfillment and rating changes when unclamped; rival prices are private by default.
- **Exploit reliable supply and cancellation arithmetic.** Maximum default-map demand is **4,020**, below **5,027** supplier capacity: avoid the cheapest-supplier stampede. Offer **19** at the 18-price supplier when worthwhile, otherwise buy available capacity elsewhere. A five-tick contract submitted at tick 0 activates at 1 and delivers at 2–5. Cancelling after tick 4 refunds **1.6 × quantity × offer**: three deliveries cost **3.4**, versus four costing five at expiry. Roll only when replacement delivery is secured and the full comparison favors cancellation.
- **Protect transitions.** Price at **66** while empty, then lower before delivery; zero willing demand avoids stockout penalties. Optimize terminal cash, inventory valued at **18**, and live-contract refunds. Use organizer-supplied duration: **50 ticks is the local preset**, not an assumed competition length.

{
  "label": "Patient Bids Reliable Margins",
  "typical_rival_prediction": "Most rivals will chase two multi-zone stores, bid late, crowd cheap suppliers, and optimize immediate retail profit.",
  "stores_targeted": 2,
  "first_store_max_bid_pct_of_budget": 35,
  "second_store_max_bid_pct_of_budget": 20,
  "expected_total_auction_spend_pct": 30,
  "bid_timing": "mixed",
  "store_valuation": "expected_profit_over_game",
  "prefers": "cheap_stores",
  "parallel_auction_plan": "Track all outstanding bids and descending-high-bid settlement, budgeting for fallback wins while preserving operating cash.",
  "no_store_safeguard": "When remaining stores approach the number of storeless teams, prioritize one acquisition within the 35% ceiling.",
  "pricing_rule": "other: integer finite-horizon profit optimization with a 6%-above-average sustainable-rating candidate",
  "price_vs_zone_average_pct": 6,
  "uses_rating_mechanics": true,
  "rating_insight": "Full fulfillment offsets an 8% premium over the effective sales-weighted comparison average; monopoly sales have no price penalty.",
  "contract_duration_rule": "Evaluate permitted durations of at least two ticks, favoring five-tick contracts in the local preset and explicitly valuing cancellation and terminal refunds.",
  "rolls_or_cancels_contracts": true,
  "supplier_choice": "diversified",
  "game_length_assumption": "Use the organizer's configured playingTicks; 50 is only the local preset.",
  "opponent_modelling": "light",
  "biggest_edge_claimed": "Avoid crowded acquisitions and supply queues while improving delivered-unit economics through precisely timed contract replacement.",
  "files_read": [
    "README.md",
    "docs/GAME_MANUAL.md",
    "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java",
    "game-server/src/main/java/com/hackathon/retail/service/ContractService.java",
    "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java",
    "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java",
    "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java",
    "game-server/src/main/resources/config/zones.yaml",
    "game-server/src/main/resources/config/stores.yaml",
    "game-server/src/main/resources/config/suppliers.yaml"
  ]
}
