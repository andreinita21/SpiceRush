"""Build the second-round prompts (O2) for the OpenAI models: each model gets back its own plan's
bots, how they were implemented, and the results of the simulated tournaments, and is asked to
improve them. Every model gets the same text except the part naming its own bots.

    .venv/bin/python experiments/openai_feedback_prompts.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "prompts"

MODELS = {
    "gpt-6.2": {
        "label": "GPT-6.2",
        "bots": {"gpt62_apex": "APEX", "gpt62_sovereign": "SOVEREIGN", "gpt62_blackout": "BLACKOUT"},
    },
    "gpt-6": {
        "label": "GPT-6",
        "bots": {"gpt6_atlas": "Atlas", "gpt6_fortress": "Fortress", "gpt6_vampire": "Vampire"},
    },
    "gpt-6-astra": {
        "label": "gpt-6-astra",
        "bots": {"astra_merchant": "Adaptive Merchant / Adaptive Survivor",
                 "astra_cap_breaker": "Cap Breaker / Budget Breaker",
                 "astra_capacity_raider": "Capacity Raider"},
    },
    "gpt-6.1-sol": {
        "label": "gpt-6.1-sol",
        "bots": {"sol_compounder": "Adaptive Compounder / Capital Disciplined Adaptive Trader",
                 "sol_capacity_fortress": "Capacity Fortress",
                 "sol_zone_pincer": "Zone Pincer"},
    },
}

#: How each bot was implemented, in the knobs of the shared implementation (openai_plans.py).
IMPLEMENTATION = {
    "gpt62_apex": "last-call snipe at max(best + 2% of cap, 1.15 x median of the last 5 closing prices); caps 62% / 35% of cash and 85% of estimated value; reserve 8 ticks of supply + 12,000; up to 3 simultaneous leads in parallel; price ceiling x zone average 1.00 (rating<3), 1.04 (<4.5), 1.06 (<4.9), 1.08; contracts 10 then 24 ticks, premium up to +3 when the supplier is >80% used; stock target 0.25 tick of sales",
    "gpt62_sovereign": "opens each round (when storeless) with a jump to 60% of the richest rival's cash + 1, cap 72% and 92% of value, only stores >= 90% of the best still to come; second store <= 22%; price ceiling 0.95 / 1.04 / 1.08 / 1.12 by rating (2.5 / 2.8 / 3.0); contracts 10 then 20 ticks, <= 65% of cash per tick on new contracts",
    "gpt62_blackout": "open incremental bids (+0.5%), caps 48% / 35% and 75% of value, reserve 20,000; price 0.90 x zone average until tick 200 or rating 4.9, then 0.97 / 1.03; floor cost + 5; contracts 10 then 40 ticks at list +3 always; stock target 0.4 tick",
    "gpt6_atlas": "last-call snipe at max(best + 1%, 1.1 x recent closings); caps 72% / 48% and 30% of value; up to 3 leads in parallel; price ceiling 0.90 / 0.95 / 0.98 / 1.02 by rating (2.5 / 4.2 / 4.85); floor cost + 6; contracts 10 then 45 ticks at list +3, chunks <= 40% of supplier capacity",
    "gpt6_fortress": "one store; opens with 60% of the richest rival's cash + 1, then at the last call bids its full cap (88% of cash, 35% of value), only stores >= 90% of the best still to come; price <= 1.04 x zone average (0.98 below rating 2.8); contracts 8 then 48 ticks at list +6",
    "gpt6_vampire": "last-call snipe, caps 78% / 45%; prefers contested zones (value x1.2); price 0.72 x zone average until tick 230, then 0.99; floor cost + 6; contracts 8 then 40 ticks at +3",
    "astra_merchant": "bids its full cap at the last call; caps 55% / 20% and 35% of value, reserve 8 ticks + 8,000; anti-DNQ 75% / 95%; price ceiling A x (1.08 - 20g), g = clip((4.5 - rating)/100, 0, 0.012); floor cost + 2; contracts 10 then 50 ticks, tranches of 20% of supplier capacity, stock target 1 tick",
    "astra_cap_breaker": "when storeless, opens each round on a store >= 85% of the best still to come with 60% of the richest rival's cash + 1 (cap 75%, 50% of value); second store <= 15%; price <= 1.07 x zone average (0.98 below rating 3.5); contracts 8 then 50 ticks at +2",
    "astra_capacity_raider": "one store, last-call snipe, cap 35% and 30% of value, any store >= 50% of the best to come; price 0.88 x zone average until tick 300 or rating 4.8, then 1.06; supply at list +3 (+5 if its contract at that supplier is queued), 50-tick contracts, 115% of expected sales, chunks of 15%",
    "sol_compounder": "last-call snipe at best + 2% of cap; caps 55% / 20% and 35% of value, reserve 12 ticks + 2,000; price ceiling 0.96 / 1.06 / 1.08 by rating (2.5 / 4.3); contracts 12 then 32 ticks, premium +1; stock target 2 ticks capped at 35% of shelf",
    "sol_capacity_fortress": "one store; early bid of 5% of cash, last call up to 30%; price 0.98 / 1.04 x zone average; 50-tick contracts at list +1 in chunks of 10% of supplier capacity, up to 80% of cash committed",
    "sol_zone_pincer": "caps 40% / 35%; value x1.6 for a store sharing a zone with ours, x1.2 for a first store whose zone has >= 2 unsold stores to come; price 0.94 x zone average for 60 ticks (while rating < 4), then 1.06; 20-tick contracts, stock target 2.5 ticks",
}

COMMON = """\
Shared implementation of every bot (one Python class per bot):
- It sees only what the real API shows: zones with populations and store lists, stores with owner and rating (every tick), its own stores' stock and price, its own contracts, suppliers (list price, capacity, used capacity), every team's cash/score/revenue each tick, open auction rounds (store, current best bid, leader), closing price of each finished round. Rival prices, stock and contracts are hidden.
- The zone-average price is inferred as you suggested: avg = myPrice / (1 - (dRating - 0.004) / 0.05) on ticks where our shelf was not empty, the rating was not clamped and a price term was present; EWMA 0.25. A price ceiling only applies in zones with a rival store.
- Store value V = expected customers (population split over owned + likely-to-be-sold stores) x profit per customer at the optimal price x game length. The bid limit is min(cap % of cash, value share x V, cash - working-capital reserve); in parallel auctions the cash committed in other rounds we lead is also subtracted.
- Auction calls: the bot is asked when a round opens or its best bid changes ("early"), and once at the final call (rivals cannot react). "1.5-2 s before closing" was implemented as the early call.
- Anti-DNQ: with no store and few lots left (thresholds from your plan), the bot bids its emergency cap at once, both early and at the final call.
- Price never goes below the price that exactly empties the shelf, nor below effective cost + floor; empty shelf = closed price; last tick sells to the inventory value.
- Supply: orders cover expected sales at the chosen price plus a stock target, split across the cheapest suppliers in chunks, rolled (replacement signed 2 ticks before the end, old contract cancelled 1 tick before), queued contracts cancelled after 2 ticks.
"""

QUESTION = """\
Your task now, as the same strategist: improve YOUR three bots so that they beat the winner of these games (the team's own bot, entered as "SpiceBot enhanced_v2"; "SpiceBot adaptive" is its earlier version). You see the same tables any team would see after test games; nothing else about that bot is disclosed.

1. For each of your bots, a short diagnosis (2-3 sentences): why did it finish where it did? Use the numbers (rank, net worth / budget, stores, share of budget paid at auction).
2. For each of your bots, an improved version: keep or change the idea, and give every rule with concrete numbers (auction caps and timing, valuation, anti-DNQ, price rule vs the inferred zone average and rating, supply, endgame). Prefer changes expressible with the knobs above; if you add a new rule, write it as exact pseudo-code that only uses the observable data listed.
3. Optionally, one new bot of yours if you think a different idea would beat the winner.
4. End with one JSON array, one object per improved (or new) bot, with keys: name, based_on, cash_share_first, cash_share_next, value_share, reserve_ticks, reserve_floor, bid_timing (last_call_snipe | early_jump | incremental | full_cap_at_last_call), early_jump_rule, snipe_step_pct, closing_markup, min_quality, max_leads_parallel, anti_dnq, price_ceiling_by_rating (list of [rating_below, multiple_of_zone_average]), attack_phase (null or {multiple, until_tick, until_rating}), cost_floor_add, startup_duration, steady_duration, premium, chunk_share, stock_target_ticks, new_rules (pseudo-code or null).
"""


def table(summary: dict, mine: set[str]) -> str:
    rows = ["| Bot | avg rank | wins | top 7 | DNQ | net worth / budget (mean ± 95% CI) | worst game | stores | paid at auction |",
            "|---|---|---|---|---|---|---|---|---|"]
    for e in summary["entries"]:
        name = f"**{e['entry']} (yours)**" if e["entry"] in mine else e["entry"]
        rows.append(f"| {name} | {e['rank']:.1f} | {e['win']:.0%} | {e['top7']:.0%} | {e['dnq']:.0%} | "
                    f"{e['nw']:.2f} ± {e['nw_ci']:.2f} | {e['nw_worst']:.2f} | {e['stores']:.2f} | {e['paid']:.0%} |")
    return "\n".join(rows)


FORMAT_TEXT = {
    "generated-seq": "generated map (about 60 stores, 18 zones), SEQUENTIAL auction",
    "generated-par": "generated map, ZONE_PARALLEL auction",
    "default-seq": "Default map (24 stores, 8 zones, so stores are scarce for 20 teams), SEQUENTIAL auction",
}


def build(model: str) -> str:
    spec = MODELS[model]
    mine = set(spec["bots"])
    mixed = json.loads((ROOT / "var/arena/openai/summary.json").read_text())
    hostile = json.loads((ROOT / "var/arena/openai-hostile/summary.json").read_text())
    parts = [
        "Follow-up on the Spice Rush bot designs you gave earlier (same game, same rules as before: ~20 teams, "
        "~500 ticks, 100,000 starting cash, first-price auction with last-moment sniping, net worth ranking, "
        "DNQ is catastrophic).",
        "",
        "Your plan was turned into these bots, implemented as written:",
    ]
    for bot, original in spec["bots"].items():
        parts.append(f"- `{bot}` = your \"{original}\": {IMPLEMENTATION[bot]}.")
    parts += ["", COMMON, "",
              "The other OpenAI-designed bots in the field (from other runs) are gpt62_*, gpt6_*, astra_*, sol_*; "
              "claude_plan, gemini_plan, shark, monopolist, kelly_bidder and zone_average_follower are other archetypes.",
              "",
              "RESULTS. Simulator verified tick-by-tick against the real server; 20 teams, 500 ticks, 40 games per "
              "table, seats and maps vary between games. Rank 1 is best; net worth is in multiples of the starting budget.",
              ""]
    for name, res in mixed["results"].items():
        parts += [f"Mixed field (all 12 OpenAI bots + 6 archetypes + the 2 team bots), {FORMAT_TEXT[name]}:", "",
                  table(res["summary"], mine), ""]
    for name, res in hostile["results"].items():
        parts += [f"Hostile field (3 copies each of gpt62_sovereign, astra_cap_breaker, gpt6_fortress, gpt6_vampire; "
                  f"2 each of gpt62_blackout, sol_zone_pincer, gpt6_atlas; + the 2 team bots), {FORMAT_TEXT[name]}:", "",
                  table(res["summary"], mine), ""]
    parts.append(QUESTION)
    return "\n".join(parts)


def main() -> int:
    for model in MODELS:
        path = OUT / f"O2_{model}.txt"
        path.write_text(build(model), encoding="utf-8")
        print(path.relative_to(ROOT), len(path.read_text()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
