## Strategy: Spice Rush bot (derived from reading the code; nothing was run)

**Numbers that drive everything (default map and settings)**
- Reservation price R = 3 × mean supplier list price = 3 × 21.86 = 65.6.
- Customers are captive: price never moves them between stores directly, only through rating. The profit-maximising price is (R + unit cost)/2 ≈ 42–43. That is above the manual's "half the reservation price" hint (33) and the reference bot's cost × 1.2 (22–29).
- The map has 2,680 customers, about 32k profit per tick in total, so an average store earns about 1,350 per tick. Past roughly 75 ticks a store out-earns the whole 100k budget, so the auction is budget-limited, not value-limited.

**Auction**
- Value each store as Σ(zone population / stores in zone) × profit per customer × ticks. Multi-zone stores are worth double: Malachite 200 customers, Badlands 198, against 55–112 for single-zone stores.
- Target two stores: cap 55% of budget on the first, 35% on the second, and keep 10% for stock.
- Place one bid per round about 350 ms before the deadline. Deadlines never extend, the cooldown is 500 ms, and a leader cannot raise.
- Size the bid from the price per customer in closed rounds and from rivals' cash and free slots, which are public via `/leaderboard` and `/game/state`.
- DNQ guard: a team with no store ranks below every classified team, so if we are storeless the cap ramps to 90% of cash over the last third of rounds.

**Supply**
- A contract submitted at tick s delivers only on s+2…s+D, so one prepaid tick is always lost. Use the longest affordable duration (cap = 10% of game length).
- Roll with a one-tick overlap and cancel the old contract just before its last delivery. The refund counts 2 remaining ticks × 80% = 1.6 ticks of cash for 1 tick of goods, so unit cost is ×1.13 instead of ×1.25 at D=5.
- Buy from the 18 and 19 suppliers, offering +1–2 when they are oversubscribed (still below the 22 tier).
- Order about 1.1 × willing demand. Leftover stock scores at 18, so over-ordering is nearly free.
- Time the last contract to end one tick after the game, so it scores its refund value instead of expiring at zero.

**Rating and pricing**
- Park the price at 66 or above while the shelf is empty (tick 1, any gap). Willing demand is then 0, which avoids the −0.04 stockout hit an unpriced or normally priced empty store takes.
- Always fulfil 100% (+0.004 per tick). That exactly offsets pricing 8% above the zone's sales-weighted average (0.05 × 0.08 = 0.004). In terms of rivals' prices that is about +11% at a 25% sales share and about +30% if we hold two of three stores in a zone.
- Rivals' prices are hidden, but for a single-zone store our own rating change reveals the zone average each tick: A = p / (1 − (Δrating − 0.004)/0.05). Multi-zone stores need an estimate.
- Price at min(43, 1.08 × A). Go straight to 43 when we are the only seller in a zone, and for the last ~30 ticks, when lost rating no longer pays back.

**Caveats**
- Game length (`playingTicks`) is not exposed during the auction, so get it from the organizers. At tick 0 an over-long contract request returns a 400 that names the duration cap, which confirms it.
- Test the cancel-refund arithmetic and the cancel timing on the local server before relying on them.
- Compute everything from the live map at runtime; the organizers can swap it.

```json
{
 "label": "Rating-neutral ceiling pricing, two-store snipe",
 "typical_rival_prediction": "Most bots will be tuned copies of the reference bot: bid about 30% of balance for one store, price between cost x1.2 and half the reservation price (22-33), order fixed quantities at list price, and suffer stockouts at tick 1 and at contract expiry.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 55,
 "second_store_max_bid_pct_of_budget": 35,
 "expected_total_auction_spend_pct": 70,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "In ZONE_PARALLEL, place early modest bids on every round of the batch to sit in the fallback chain (awards close highest-first and exhausted leaders are skipped), then snipe the best one or two stores by value per price with bids spaced 500 ms apart and summing to no more than cash minus reserve.",
 "no_store_safeguard": "If still storeless, the bid cap ramps from 55% to 90% of cash over the last third of rounds, and to cash minus two ticks of stock in the final round, because DNQ ranks below every classified team.",
 "pricing_rule": "above_average_within_rating_tolerance",
 "price_vs_zone_average_pct": 8,
 "uses_rating_mechanics": true,
 "rating_insight": "Full fulfilment earns +0.004 per tick, which exactly cancels the penalty for pricing 8% above the zone's sales-weighted average, an average we can back out of our own rating delta each tick; a parking price at or above the reservation price while the shelf is empty avoids the -0.04 stockout hit.",
 "contract_duration_rule": "Use the longest affordable duration up to the cap (10% of playingTicks) because the first prepaid tick never delivers (overhead D/(D-1)), and time the final contract to end one tick after the game.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "playingTicks is not in the API during the auction, so take it from the organizers as a flag and otherwise assume a 10-15 minute round of several hundred to 1,800 ticks (store profit far above budget), then confirm at tick 0 from the 400 error of an over-long contract, which names the cap.",
 "opponent_modelling": "heavy",
 "biggest_edge_claimed": "Reading the hidden zone price average out of public rating deltas lets us price about 30% above typical rivals at the exact rating-neutral ceiling, with full stock at a lower effective unit cost from the cancel-before-last-delivery roll.",
 "files_read": [
  "README.md",
  "docs/GAME_MANUAL.md",
  "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java",
  "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java",
  "game-server/src/main/java/com/hackathon/retail/service/ContractService.java",
  "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java",
  "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java",
  "game-server/src/main/java/com/hackathon/retail/service/PricingService.java",
  "game-server/src/main/java/com/hackathon/retail/service/GameStateService.java",
  "game-server/src/main/java/com/hackathon/retail/service/GameService.java",
  "game-server/src/main/java/com/hackathon/retail/api/GameController.java",
  "game-server/src/main/java/com/hackathon/retail/api/ContractController.java",
  "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java",
  "game-server/src/main/java/com/hackathon/retail/config/AuctionBidLimiter.java",
  "game-server/src/main/java/com/hackathon/retail/dto/GameInitRequest.java",
  "game-server/src/main/java/com/hackathon/retail/dto/ContractRequest.java",
  "game-server/src/main/resources/application.yml",
  "game-server/src/main/resources/config/zones.yaml",
  "game-server/src/main/resources/config/stores.yaml",
  "game-server/src/main/resources/config/suppliers.yaml",
  "playbot/internal/strategy/naive.go",
  "playbot/cmd/bot/main.go"
 ]
}
```
