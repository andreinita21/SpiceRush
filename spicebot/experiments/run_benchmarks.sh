#!/usr/bin/env bash
# Reproduces the development tables of docs/BENCHMARKS.md (B1, B2) and experiment E22.
# About 15 minutes on 12 cores. Results land in experiments/results/ as JSON (configuration,
# commit, seed, summary) and Markdown (the tables). The numbers depend on the code of the strategy
# and of the opponents: each JSON file records the commit it was produced from.
#
# The held-out evaluation (B3) is a separate script on purpose, experiments/run_evaluation.sh, and
# so is what the strategy does after the repairs that evaluation led to (B5):
# experiments/run_confirmation.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=experiments/results

# B1: the strategy in use against the frozen baseline, every development scenario family.
uv run spicebot benchmark --games 30 --variant "baseline:name=baseline" \
    --no-games --out "$OUT/B1_all_families.json"

# B2: each addition switched off on its own (leave-one-out).
uv run spicebot benchmark --games 24 \
    --family organizers --family blind --family organizers-parallel --family misbelief \
    --family scarce-mirror \
    --variant "no_learning:learn_demand=false" \
    --variant "no_rolling:roll_contracts=false" \
    --variant "no_rating:rating_weight=0" \
    --variant "no_cash_length:cash_aware_duration=false" \
    --variant "no_unseen:estimate_unseen_stores=false" \
    --variant "no_parallel:parallel_select=false" \
    --variant "first_store_escalation:first_store_cover=2.0" \
    --variant "no_reserve_cap:max_reserve_share=1.0" \
    --variant "no_snipe_price:snipe_markup=0" \
    --variant "less_picky:min_quality=0.6,quality_slack_full=1.0" \
    --variant "no_value_ceiling:value_bid_share=0" \
    --variant "no_stock_guard:rating_within_stock=false" \
    --variant "no_first_store_protection:first_store_protection=false,parallel_safety_bids=false" \
    --variant "no_margin_length:margin_aware_duration=false" \
    --variant "no_cash_cap:cap_at_rival_cash=false" \
    --no-games --out "$OUT/B2_leave_one_out.json"

# E22: does anything depend on the price level or on the size of the market? Scenarios with
# goods ten times dearer, four times cheaper, and a market twenty times smaller.
SCALE=experiments/scenarios/scale.toml
uv run spicebot benchmark --scenarios "$SCALE" --games 30 \
    --variant "no_value_ceiling:value_bid_share=0" \
    --variant "ceiling_050:value_bid_share=0.5" \
    --variant "ceiling_100:value_bid_share=1.0" \
    --no-games --out "$OUT/E22_value_ceiling.json"
# Parameters expressed in absolute units, rescaled to each scenario's price level or volume.
uv run spicebot benchmark --scenarios "$SCALE" --family dear-goods --games 30 \
    --variant "spread_scaled:demand_min_spread=20" --no-games --out "$OUT/E22_spread_dear_goods.json"
uv run spicebot benchmark --scenarios "$SCALE" --family cheap-goods --games 30 \
    --variant "spread_scaled:demand_min_spread=0.55" --no-games --out "$OUT/E22_spread_cheap_goods.json"
uv run spicebot benchmark --scenarios "$SCALE" --family tiny-market --games 30 \
    --variant "min_order_1:min_order_qty=1" --no-games --out "$OUT/E22_min_order_tiny_market.json"
