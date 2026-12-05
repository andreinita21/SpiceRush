**Strategy: "Two stores, lean undercut, rolling contracts"**

Rivals will probably copy the reference bot. They grab early stores, sign short list-price contracts, set rough prices, and some overspend in the auction.

**Auction.**
- Bid on 2 stores, the maximum allowed. Score each store by (sum of its zones' population ÷ number of stores competing in those zones) × shelf capacity. Multi-zone stores in thinly contested zones are best.
- Cap the first store at about 25% of the starting cash (25k) and the second at about 20% (20k). Expect total spend of 30–40%, 45% at most.
- Keep about 55k for stock (about 2,600 units at ~21 each).
- Bid incrementally in small steps, plus a last-second raise in the final ~1.5 s. Allow for the 500 ms cooldown and latency.
- If rounds run in parallel, bid on a first-choice and a backup store at once. Bids don't reserve cash, so keep the combined worst case under 60% of cash.
- Winning no store means DNQ and no score. As a safeguard, raise the first-choice cap to 40% of cash near the deadline, and keep bidding on any unowned store until I own two.

**Pricing.**
- The reservation price is about 3 × the average listed supplier price (~21), so about 63. Revenue peaks around half of that, roughly 31.
- Price 2–4% below the sales-weighted zone average, starting at 30. That earns a small rating bonus each tick without giving away margin, and ratings compound into more customers.
- Set the price during the auction, before the first delivery, because unpriced stock sells for free.
- Re-price every few ticks from observed sales and sell-through.

**Contracts.**
- Use the maximum duration, which is 5 ticks in the default 50-tick game (10% of game length). Read the cap from the server rather than hardcoding it.
- Sign at the cheapest suppliers at exactly the listed price. If a contract stays queued, cancel it quickly and re-bid 1–2 above list.
- Quantity per tick equals expected sales (willing demand across the store's zones), never above shelf capacity. Overflow is lost and still paid for.
- Submit the replacement contract 2 ticks before expiry so the shelf never empties. A stockout costs up to 0.04 rating per tick when nothing sells.
- In the last ~5 ticks, stop signing new contracts. Unspent inventory still counts at ~18 per unit, and live contracts count at refund value.

**Game length and opponents.** I assume 50 ticks at 2 s but read `playingTicks` at runtime. Opponent modelling is light: I only read zone-stats ratings and owners.

```json
{
 "label": "Two stores, lean undercut, rolling contracts",
 "typical_rival_prediction": "Most bots copy the reference bot: grab early stores, sign short list-price contracts, set rough prices, and some overspend in the auction.",
 "stores_targeted": 2,
 "first_store_max_bid_pct_of_budget": 25,
 "second_store_max_bid_pct_of_budget": 20,
 "expected_total_auction_spend_pct": 35,
 "bid_timing": "mixed",
 "store_valuation": "other: sum of zone population divided by competing stores in those zones, times shelf capacity",
 "prefers": "multi_zone_stores",
 "parallel_auction_plan": "Bid on a first-choice and a backup store at once, keep the combined worst case under 60% of cash, and check the owner after each close.",
 "no_store_safeguard": "Raise the first-choice cap to 40% of cash near the deadline and keep bidding on any unowned store until I own two.",
 "pricing_rule": "undercut_zone_average",
 "price_vs_zone_average_pct": -3,
 "uses_rating_mechanics": true,
 "rating_insight": "Selling slightly below the sales-weighted zone average and never stocking out raises rating each tick, and a higher rating compounds into more customers.",
 "contract_duration_rule": "Use the maximum allowed duration (5 ticks in the default 50-tick game), read from the server, and stop signing new contracts in the last ~5 ticks.",
 "rolls_or_cancels_contracts": true,
 "supplier_choice": "cheapest_with_premium_bids",
 "game_length_assumption": "50 ticks of 2 s each by default, but read playingTicks and the contract duration cap from the server at runtime.",
 "opponent_modelling": "light",
 "biggest_edge_claimed": "Disciplined auction caps keep cash for stock, and rating-aware pricing with rolling contracts prevents stockouts that cost rivals rating.",
 "files_read": ["README.md", "docs/GAME_MANUAL.md"]
}
```
