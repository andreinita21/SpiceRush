# Red team of `apex_predator`: opponents that play against us on purpose

Branch `apex-redteam`. Code: `src/spicebot/sim/opponents/hostile.py` (arena group `hostile`),
line-ups `hostile_*` in `arena/duel.py`, measuring tool `arena/hostile_probe.py`, tests
`tests/unit/test_opponents_hostile.py`. Nothing in the strategy files or in the simulator was changed.

## Commands

Everything is run from `spicebot/` of this worktree with the worktree on the path
(`PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python`, `export PYTHONPATH=src:.`).

```bash
# The tests of the group (43 tests, about 30 s)
$PY -m pytest tests/unit/test_opponents_hostile.py -q

# One attack against one bot: the same games with the ordinary line-up and with the attackers in it.
# Reports our rank and score in both, the paired difference with its 95% interval, the attackers'
# own rank and score against the rival whose seat they took, and the numbers behind the result.
$PY -m arena.hostile_probe --focus '{"kind":"spicebot","strategy":"enhanced_v3"}' \
    --base arena20 --hostile hostile_plain19,hostile_zone19 \
    --map sunday40 --auction seq --ticks 500 --games 8 --workers 2 --seed redteam-confirm

# The same line-ups in the benchmark of the candidates (A against B in the focus seat)
$PY -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' \
    --cells hostile_mix19:sunday40:seq,hostile_zone19:sunday40:par,hostile_coalition19:default:seq

# Shadow another strategy than enhanced_v3 (the attackers' model of the target), e.g. the merged candidate
SPICEBOT_HOSTILE_SHADOW=apex_predator $PY -m arena.hostile_probe \
    --focus '{"kind":"spicebot","strategy":"apex_predator"}' --base arena20 --hostile hostile_auction19 ...
```

Line-ups: `hostile_<attack>19` on `arena20`, `hostile_<attack>_openai` on `openai2`,
`hostile_<attack>_strong` on `strong19`, with `<attack>` one of `plain` (control), `plain4`, `auction`
(sniper), `shill`, `zone`, `zone2`, `predator`, `supply`, `supply4`, `coalition2`, `coalition3`,
`coalition` (four members), `mix`. Opponents built on SpiceBot itself (`hostile_sniper`,
`hostile_shill`) take the seat of the plain copy of our bot where the line-up has one; the others
take the seats of the weakest ordinary rivals (`WEAK` in `arena/duel.py`).

Seeds: `redteam-dev*` for exploring, `redteam-confirm*` for the numbers reported.

(Findings follow; this file is being written as the measurements come in.)
