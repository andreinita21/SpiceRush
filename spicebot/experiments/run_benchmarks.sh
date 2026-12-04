#!/usr/bin/env bash
# Reproduces the tables of docs/BENCHMARKS.md. About 20 minutes on 12 cores.
# Results land in experiments/results/ as JSON (configuration, commit, seed, summary) and
# Markdown (the tables). The numbers depend on the code of the strategy and of the opponents:
# each JSON file records the commit it was produced from.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=experiments/results

# B1: the strategy in use against the frozen baseline, every scenario family.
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
    --no-games --out "$OUT/B2_leave_one_out.json"
