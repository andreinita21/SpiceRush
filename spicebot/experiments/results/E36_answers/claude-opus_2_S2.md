I've read the rules and the server code and have a full design. I listed directories once with `find` inside the folder; nothing outside it was opened and nothing was run. The numbers assume the default settings: 100k starting cash, 50 ticks, k=3 and the bundled map.

**Strategist brief: the "Sniper-Margin House"**

**Key numbers from the code**
- **Price ceiling:** the average listed supplier price is 153/7 ≈ 21.86, so customers stop buying at 3 × 21.86 ≈ 65.6.
- **Best price:** profit per tick is customers × 1.5 × (1 − p/65.6) × (p − cost). With cost of about 22.5 per delivered unit (cheapest supplier at 18, 5-tick contract, 4 deliveries), profit peaks at **p ≈ 42–44**. That is far above what rivals will charge (cost×1.2 to about 33).
- **Rating cost of a high price:** pricing 40–60% above the zone average costs about −0.02 rating per tick. Over 50 ticks our customer share falls from about 25% to about 17%. Expected profit is still about 45% higher than pricing at 30. The fulfilment reward is at most +0.004 per tick, so the rating-neutral price is about 1.08 × zone average. In long games (more than about 150 ticks) we slide toward that price before the rating hits the 0.5 floor.
- **The price penalty only applies when at least 2 stores actually sell in a zone.** If rivals run out of stock, we can price freely there.

**Auction (24 stores, one after another, highest bid pays its own bid, deadlines never extend)**
- **Value of a store** ≈ 0.6 × expected profit over the game ≈ 0.6 × 10 × customers × (T−3).
- **Top targets are the two multi-zone stores:** Malachite (≈200 customers, 440 shelf) and Badlands Spice Vault (≈198 customers, 400 shelf). The next tier is Addax, Aloe Water Market and Creosote (≈150 customers). Single-zone stores have about 97.
- **Bid caps:** first store up to 40% of cash, second up to 25%. Always keep 20k for supply contracts.
- **Snipe:** place one bid about 1.3 s before the deadline at min(cap, high × 1.15 + 500). Retry once after the 500 ms cooldown if outbid.
- **Patience:** the reference bot bids 30% of its cash and stops after one store, so later rounds get cheaper. Skip early bidding wars on single-zone stores.
- **No-store safeguard:** if we still own nothing when 4 rounds remain, bid up to 60% on anything.

**Pricing**
- Set the price during AUCTION, as soon as we own the store.
- **Trick:** keep the price at 66, at or above the 65.6 ceiling, until the first delivery lands. Nobody wants to buy, so there is no stockout penalty, while rivals lose 0.04–0.08 rating.
- Then price at the profit-maximising level for the ticks that remain, given the expected rating drift.
- Rival prices are hidden by default. We can work out the zone average from our own rating change: subtract the known fulfilment term, and what is left is the price term.
- Watch for rivals selling at price 0. That crashes the zone average, so we cut our price if the penalty spikes.

**Supply**
- Use the longest allowed contract (10% of T, so 5 ticks), because the first tick of every contract is lost to activation.
- Contracts that fit in capacity activate in order of offered price. Offer listed price +3 on the 18 and 19 suppliers (still cheaper than the 22–24 ones). Back this up at listed price on the uncontested 22–24 suppliers (≈3,800 units/tick of spare capacity).
- Order about 1.15 × expected sales and keep about 2 ticks of stock on the shelf. Give each store two contracts with staggered renewals. Never stock out.
- Cancel queued contracts that fail to activate, and anything that would overflow the shelf. Cancelling costs only the 20% penalty.

**Endgame**
- Taper orders in the last 5 ticks.
- Lower the price to clear stock, keeping it above 18: unsold units only score at 18, and contracts running past the end score at 80% of what's left.

```json
{
 "label": "Sniper-Margin Two-Store House",
 "typical_rival_prediction": "Most bots will clone the reference bot: bid about 30% of cash early on one store, price at cost x1.2 up to about 33, and contract at listed price from the cheapest supplier.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 40,
 "second_store_max_bid_pct_of_budget": 25,
 "expected_total_auction_spend_pct": 40,
 "bid_timing": "last_moment_snipe",
 "store_valuation": "expected_profit_over_game",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "Bid on at most slots+1 ranked targets with our highest bid on the top target so it closes first, keep total bids within cash minus the 20k reserve, and rely on FALLBACK wins when leaders run out of slots or cash.",
 "no_store_safeguard": "If we own nothing when 4 rounds remain, bid up to 60% of cash on any store so we are never DNQ.",
 "pricing_rule": "other: price that maximises profit over the remaining ticks, about (reservation+cost)/2 = 42-44, lowered toward 1.08x the zone average as the remaining game gets longer",
 "price_vs_zone_average_pct": 45,
 "uses_rating_mechanics": true,
 "rating_insight": "The fulfilment reward is capped at +0.004 per tick and stockout is judged against willing demand, so pricing at or above the reservation price before the first delivery avoids the penalty, while overpricing costs only about 0.02 per tick, which the extra margin outweighs in short games.",
 "contract_duration_rule": "Always use the maximum duration (floor(0.1 x playingTicks)) with two staggered contracts per store, and shorten the final ones so they end at the last tick.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "Read playingTicks at start; the numbers are tuned for the 50-tick default and bid caps and price scale with the remaining ticks.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Pricing near the profit optimum of about 42 while rivals sell at 22-33, with supply secured by premium offers and the zone average inferred from our own rating changes.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md", "game-server/src/main/java/com/hackathon/retail/service/SimulationEngine.java", "game-server/src/main/java/com/hackathon/retail/service/AuctionService.java", "game-server/src/main/java/com/hackathon/retail/service/ScoringService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractService.java", "game-server/src/main/java/com/hackathon/retail/service/ContractRefundCalculator.java", "game-server/src/main/java/com/hackathon/retail/service/GameService.java", "game-server/src/main/java/com/hackathon/retail/config/GameProperties.java", "game-server/src/main/resources/config/zones.yaml", "game-server/src/main/resources/config/stores.yaml", "game-server/src/main/resources/config/suppliers.yaml", "playbot/internal/strategy/naive.go", "playbot/cmd/bot/main.go"]
}
```
