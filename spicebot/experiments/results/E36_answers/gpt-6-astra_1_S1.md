I’d build a **one-store, profit-first bot** with reliable supply and strict auction limits. I expect most rivals to chase large or multi-zone stores, buy from the cheapest supplier, and use simple markup pricing.

Use one SSE-driven state machine with reconnect recovery. Discover the map and supplier capacities at startup. Budget the day: 2 hours for connectivity, 2 for auctions, 3 for supply/pricing, 1 for integration.

Target **one store**. Estimate customers using population and rating shares, conservatively assuming all neighboring stores become owned. Value each candidate by operating profit over the configured game, including shelf limits, supply costs and delivery gaps. Prefer uncontested zones when available; exclusivity eliminates price-comparison rating penalties, but demand remains price-elastic.

Normally cap bids at the smaller of **30% of starting cash** and **60% of estimated operating profit**. Expect approximately **25% total auction spending**. If still storeless entering the final third of auctions, consider every remaining store and raise the cash ceiling to **40%**: no store means DNQ. Stores have **zero resale value**. Bid minimally early, then selectively outbid near closing, allowing at least **750 ms** for latency and respecting cooldowns. In parallel auctions, keep accepted bids confined to one unresolved round.

Set prices immediately after winning. Let reservation price \(R=3\times\) average listed wholesale price, using configured elasticity when different. Start near **\((R+c_{\text{effective}})/2\)**, then evaluate nearby integer prices against predicted demand and available stock. For wholesale cost 20, reservation price 60, and a five-tick contract delivering four times, effective cost is 25: start at **43**. There is no fixed premium or discount to zone averages, which are generally unobservable.

Aim to fulfill **100% of willing demand**, with **one tick of inventory buffer** when shelves permit. Full fulfillment adds only **0.004 rating/tick**; competitive pricing effects can outweigh it. Track actual rating shares rather than assuming ratings stay constant.

Source across **two suppliers**, initially **60/40**, selecting cheap available capacity and paying at most **one unit above list** for contested capacity when margins justify it. Use the maximum legal contract duration, normally **five ticks**, shortened near game end; never submit duration one. Inspect queues every tick and cancel/re-source after one failed activation opportunity. Plan replacements two ticks before expiry, accounting for overlapping deliveries and shelf space.

Use the organizer’s actual horizon: **50 ticks is the local default, not 1,800**. Stop orders that cannot profitably deliver before the finish. My claimed edge is avoiding auction overpayment and prepaid supply waste while competitors optimize headline revenue.

{
  "label": "One Store Disciplined Profit",
  "typical_rival_prediction": "Most rivals will chase large or multi-zone stores, choose the cheapest supplier, and use simple markup pricing.",
  "stores_targeted": 1,
  "first_store_max_bid_pct_of_budget": 40,
  "second_store_max_bid_pct_of_budget": 0,
  "expected_total_auction_spend_pct": 25,
  "bid_timing": "mixed",
  "store_valuation": "expected_profit_over_game",
  "prefers": "uncontested_zones",
  "parallel_auction_plan": "Keep accepted bids confined to one unresolved round, respect the shared cooldown, and verify awarded ownership before bidding elsewhere.",
  "no_store_safeguard": "If storeless in the final third of auctions, consider every remaining store and raise the normal 30% budget ceiling to 40% while retaining working capital.",
  "pricing_rule": "other: maximize estimated operating profit using elastic demand, effective procurement cost and available stock, with no fixed zone-average offset",
  "price_vs_zone_average_pct": 0,
  "uses_rating_mechanics": true,
  "rating_insight": "Full fulfillment earns only 0.004 rating per tick at defaults, while price comparisons use actual sales and vanish in zones with only one selling store.",
  "contract_duration_rule": "Use the maximum legal duration, normally five ticks, capped by remaining game ticks, and skip contracts shorter than two ticks or lacking profitable delivery opportunities.",
  "rolls_or_cancels_contracts": true,
  "supplier_choice": "diversified",
  "game_length_assumption": "Read the organizer-provided playingTicks and settings; use 50 ticks only as the local default and never assume the 1800-tick README example.",
  "opponent_modelling": "light",
  "biggest_edge_claimed": "Preserve net worth by limiting sunk auction spending and preventing queued-contract losses, stockouts and discarded deliveries.",
  "files_read": ["README.md", "docs/GAME_MANUAL.md"]
}
