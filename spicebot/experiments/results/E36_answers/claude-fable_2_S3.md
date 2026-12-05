**Typical rival.** Most AI-built bots will rank stores by zone population per competing store and outbid incrementally up to about 30–45% of budget per store, holding back a large "cash for stock" reserve because the manual says so twice. They will buy from the cheapest supplier at list price for the maximum duration, open near half the reservation price (~33) and then hill-climb downward, undercutting the zone average to "win rating".

**Our bot** (numbers are for the default config; the bot reads everything at runtime; nothing was run, all figures are derived from the source)

Auction (100k cash, 24 stores, ~20 teams, cap 2):
- **Stores are worth more than cash.** A 100-customer store earns roughly 1,000–1,300 per tick, so 50 ticks repay about 50k and 1,800 ticks are worth millions. Working capital is only ~3 ticks of supply, so we reserve 12% and spend up to 88% on two stores.
- **Valuation.** Value = Σ (zone population ÷ owned stores in zone) × margin × ticks. Multi-zone stores come first: Malachite 200 customers, Badlands 197, Addax/Aloe/Creosote 152, against ~100 for the rest. Shelf size is ignored (shelves hold 3+ ticks of demand). The second store should ideally share a 3-store zone with the first.
- **Caps.** First store ≤55%, second ≤45%, total ≤88%. The price-per-customer threshold starts at 0.28% of budget and rises to 0.45% once half the stores are sold.
- **Timing.** One safety bid at −1.5 s, then a final bid ~350 ms plus round-trip before `endsAtEpochMs`, at current high × 1.05. Deadlines never extend, leaders cannot re-raise, and rivals have a 500 ms cooldown.
- **Rival tracking.** Each rival's cash and slots come from `/leaderboard` and store owners; nobody can bid above their balance.

Supply:
- **Start early.** Poll `/game/state` at 10 Hz after the last round and submit contracts before tick 1. An oversized `durationTicks` returns the limit (floor(0.1·T)) in the 400 error at no cost, which reveals game length.
- **Supplier.** Cheapest supplier with free capacity, offered at list +1 to +3 (below the next supplier's list price), in chunks of ≤60 units so they fit residual capacity. Never queue behind a full supplier: cancelling a QUEUED contract costs 20%, expiry costs 100%.
- **Rolling.** Every contract pays one dead tick before its first delivery. Use the longest duration cash allows and cancel one tick before the last delivery (refund of 1.6 ticks for one delivery forgone). At 5-tick contracts this cuts unit cost from 1.25× to 1.13× list. Final contracts end at T+1.
- **Buffer.** Keep ~2 ticks of stock; leftover inventory is scored at 18, so it is nearly free.

Pricing (reservation 65.6; profit optimum (65.6 + cost)/2 ≈ 42–44):
- **Before stock arrives, price 66.** Zero willing demand means no stockout penalty, while rivals take −0.04 on tick 1.
- **Rating maths.** The price effect is 0.05 × relative gap to the sales-weighted zone average per tick. Full fulfilment adds +0.004, and ratings cap at 5.0. So +8% over the average costs nothing, and undercutters gain nothing lasting once at 5.0.
- **Hidden average.** Infer it from our own rating delta each tick, since our fulfilment is known exactly.
- **Rule.** If T ≤ 150, price 42–44 all game (rating can move about 0.5 at most). In a long game, price at the average while climbing, +8% once at 5.0 (nudge up until the rating dips, then step back), and ramp to 42 over the final ~5% of ticks.
- **Short stock.** Raise price until willing demand equals stock.

```json
{
 "label": "Cash-light two-store tolerance pricer",
 "typical_rival_prediction": "Most bots rank stores by population per competitor, bid incrementally to ~30-45% of budget per store while hoarding a reserve, buy from the cheapest supplier at list price for max duration, and start near half the reservation price (~33) then undercut the zone average to chase rating.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 55,
 "second_store_max_bid_pct_of_budget": 45,
 "expected_total_auction_spend_pct": 85,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "In ZONE_PARALLEL, snipe the preferred store of each batch with the highest bid, add an either-or fallback bid on a second store sized above the cash left after the first (so it fails automatically if the first wins), and keep lowball bids on the other rounds to catch FALLBACK awards when leaders cannot pay.",
 "no_store_safeguard": "If we own no store when 6 or fewer stores remain (or remaining stores are no more than store-less teams plus one), the cap rises to all spendable cash (88%) on any store, with an early jump bid plus the snipe, because DNQ ranks below every unclassified team in combined standings.",
 "pricing_rule": "above_average_within_rating_tolerance",
 "price_vs_zone_average_pct": 8,
 "uses_rating_mechanics": true,
 "rating_insight": "The price penalty is only 0.05 x the relative gap to the sales-weighted zone average per tick, the +0.004 full-fulfilment reward cancels an 8% premium, ratings cap at 5.0 so undercutting buys nothing lasting, and pricing at or above the reservation price (66) gives zero willing demand and therefore no stockout penalty before stock arrives.",
 "contract_duration_rule": "Use the longest duration cash allows up to floor(0.1 x T), never ending later than T+1, because every contract pays one dead activation tick and short contracts cost 1.25-2x list per unit.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "Assume a long round (~1,800 ticks, final score far above starting cash) when bidding, take playingTicks as a launch flag from the organizers, confirm it at tick 0 from the contract-duration limit in the 400 error, and switch to the profit-optimum price (42-44) all game if T is 150 or less.",
 "opponent_modelling": "heavy",
 "biggest_edge_claimed": "Rivals hold back ~40% of their cash and then give margin away chasing rating, while we turn ~87% of cash into two stores (about twice the average customer base) and sell 8-25% above the pack at no rating cost.",
 "files_read": [
  "README.md",
  "docs/GAME_MANUAL.md",
  "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java",
  "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java",
  "game-server/src/main/java/com/hackathon/retail/service/ContractService.java",
  "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java",
  "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java",
  "game-server/src/main/java/com/hackathon/retail/service/GameStateService.java",
  "game-server/src/main/java/com/hackathon/retail/service/GameService.java",
  "game-server/src/main/java/com/hackathon/retail/service/PricingService.java",
  "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java",
  "game-server/src/main/java/com/hackathon/retail/config/AuctionBidLimiter.java",
  "game-server/src/main/java/com/hackathon/retail/config/GlobalExceptionHandler.java",
  "game-server/src/main/java/com/hackathon/retail/api/GameController.java",
  "game-server/src/main/java/com/hackathon/retail/api/ContractController.java",
  "game-server/src/main/java/com/hackathon/retail/api/AuctionController.java",
  "game-server/src/main/java/com/hackathon/retail/dto/GameInitRequest.java",
  "game-server/src/main/java/com/hackathon/retail/dto/ContractRequest.java",
  "game-server/src/main/java/com/hackathon/retail/dto/AuctionSettings.java",
  "game-server/src/main/resources/application.yml",
  "game-server/src/main/resources/config/zones.yaml",
  "game-server/src/main/resources/config/stores.yaml",
  "game-server/src/main/resources/config/suppliers.yaml",
  "playbot/README.md",
  "playbot/cmd/bot/main.go",
  "playbot/internal/strategy/naive.go"
 ]
}
```
