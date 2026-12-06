# apex_predator, module `supply`

Code: `src/spicebot/strategy/apex/supply.py` (`SupplyMixin`), settings `supply_*` in
`[strategy.apex_predator]` (`config/defaults.toml`) and `ApexPredatorConfig`, tests
`tests/unit/test_apex_supply.py`, mechanism probe `arena/supply_probe.py`.

Everything below was measured in the simulator, against our own model opponents, with seeds
`supply-dev*` (exploring) and `supply-confirm*` (confirming). Section 7 says which conclusions
depend on those opponents.

## 1. The contract rules, as arithmetic

Notation: a contract of `q` units per tick, offer `o`, length `D`, signed in the decision after
tick `S`. `c = o·q` is the price of one tick, `ρ` the share of an unused tick that a cancellation
gives back (`ρ = 0.8` with the documented 20% penalty), `E = S + D` the end tick.

* It pays `D·c` at once. It goes through its first queue step at tick `S + 1`; if it activates at
  `A = S + 1 + k` (`k` = queue steps missed), it delivers at `A + 1 … E`.
* The refund clock starts at activation: cancelled in the decision after tick `t`, an ACTIVE
  contract gets back `ρ·(D − (t − A))·c`; a QUEUED one gets back `ρ·D·c` at any time before `E`
  and nothing at `E`.

From this, one identity: **a contract cancelled before its end costs `n·c + (1 − ρ)·(D − n)·c`,
where `n` is the number of deliveries it made.** Every prepaid tick that does not deliver costs
20% of its price if the contract is cancelled and all of it if the contract is left to run out.

| what happens to the contract | deliveries | net cost | wasted |
|---|---|---|---|
| activates at once, runs out | `D − 1` | `D·c` | `1.0·c` |
| activates at once, ended one tick before its end (the base's roll) | `D − 2` | `(D − 2ρ)·c` | `2(1 − ρ)·c = 0.4·c` |
| activates `k` ticks late, runs out | `D − 1 − k` | `D·c` | `(1 + k)·c` |
| activates `k` ticks late, ended one tick before its end | `D − 2 − k` | `(D − ρ(k + 2))·c` | `(1 − ρ)(k + 2)·c = 0.4·c + 0.2·c` per tick waited |
| cancelled while queued, whenever | 0 | `(1 − ρ)·D·c` | `0.2·D·c` |
| still queued at its end tick | 0 | `D·c` | `D·c` |

Cost per delivered unit, as a multiple of the offer: `D/(D − 1)` run out, `(D − 1.6)/(D − 2)`
rolled: 1.40 for `D = 3`, 1.13 for 5, 1.07 for 8, 1.05 for 10, 1.022 for 20, 1.0083 for 50.

Five consequences, each of which became a behaviour or a decision not to build one.

### 1.1 Waiting in a queue is cheap, leaving it is dear

Cancelling a queued contract loses `0.2·D·c` whenever it is done: ten ticks' worth for `D = 50`.
Waiting and then activating `k` ticks late loses `0.2·k·c` (provided the contract is then ended a
tick before its end, so that the waited ticks are refunded). The loss of leaving is therefore
sunk at signing: for the contract's own money, waiting weakly dominates cancelling at every tick
before `E − 1`, and it is strictly better as soon as the contract will deliver once.

What waiting costs lies outside the contract: the cash it locks (`ρ·D·c`, which matters only
while capital is short) and the units that do not arrive. One more tick of waiting is worth it
when `h · (1 − ρ) · (L − 2) > m`, with `h` the chance per tick that capacity comes, `L` the ticks
the contract still has, and `m` what a missed delivery costs in ticks of the contract's price
(0 while the shelf buffer covers it, about 0.7 when sales are lost). With the measured `h` (37%
of the contracts that miss their first queue step activate at the next one, about 20% per tick
after that) a long contract should wait many ticks and a contract with ten ticks left should not
wait at all. The base cancels every queued contract after `queue_patience_ticks = 2`.

A contract that did activate late must always be ended one tick before its end: the refund of
`k + 2` ticks at 80% is worth more than its last delivery as soon as `k ≥ 1`. The base ends it
only when the shelf covers the missing delivery.

### 1.2 A premium buys a place in one queue, once

At a queue step the requests at a supplier are served highest offer first, then oldest. With
room `R` and requests for `X ≤ R` everybody is served and a premium bought nothing. The most
capacity at supplier `s` is worth is what the alternative costs: the list price `f` of the
cheapest dearer supplier that has room. An offer of `f` at `s` gains nothing and adds queue risk,
so the offer has to stay strictly under `f`.

### 1.3 Capacity that is cancelled goes to the queue before anybody sees it

Cancelling an ACTIVE contract frees its capacity at once; the next queue step hands it to the
requests already queued at that supplier, and only what they leave is visible at the next
decision. An ACTIVE contract is never displaced. Hence:

* A contract at a full supplier can be renewed **at that supplier** by cancelling it one tick
  before its end and signing its successor in the same decision ("swap"). Nobody sees the
  capacity free; only requests already queued there (higher offer, or same offer and older) can
  take the slot. The price per delivered unit is the roll's. The slice misses one delivery per
  cycle (the successor delivers from `E + 1`, the old contract's last delivery was `E − 1`), so
  the cycle is `D − 1` ticks for `D − 2` deliveries: 2% fewer units per slot at `D = 50`, 14% at
  `D = 8`, 25% at `D = 5`. The missing tick comes from the shelf buffer.
* The base's roll orders the successor two ticks early, where there is room. At a full supplier
  that is a dearer one, and the cheap capacity it then cancels is shown to everybody. Letting the
  contract run out shows it too, and loses the roll's refund.
* A request that already waits in the queue of a full supplier is served before anybody who
  orders after seeing room. Being in line early beats predicting a release: priority among equal
  offers is by age, a rival's contract end cannot be read from `used`, and the price of being
  early is `0.2·c` per tick. It pays when `π·[(f − o)(D − 2 − k) − 0.2·o·k] > (1 − π)·0.2·o·D`
  (`π` the chance that it gets capacity, `k` the wait): with a gap of 3 credits, `o = 18`,
  `D = 25` and `k = 5` it needs `π > 71%` for one contract alone, and far less once the slot is
  kept through renewals.

### 1.4 Short of capital, the length that grows fastest is not the shortest

In a steady regime of contracts of length `D` renewed without a gap, one unit of flow keeps
`tied(D)` ticks of its price paid in advance: the whole price for the two ticks before the first
delivery, one tick less after each delivery, averaged over the ticks between two signings.
`tied(D) = (D² + 3D − 2) / (2(D − 2))` rolled (8.0, 6.5, 6.3, 6.5, 7.2, 8.0, 12.7, 27.6 for
`D` = 3, 4, 5, 6, 8, 10, 20, 50) and `(D² + 3D) / (2(D − 1))` run out (4.5, 4.7, 5.0 for 3, 4, 5).
Capital `K` carries `q = K / (p · tied(D))` units per tick; they sell at the price `P(q)` that
clears `q` and cost `p · overhead(D)` each, so the regime earns `q · (P(q) − p · overhead(D))` per
tick.

* With very little capital (`P` near the reservation price) the best rolled length is 5, not 3:
  a 3-tick contract ties as much capital per unit as a 10-tick one, because it pays three ticks
  for one delivery.
* As capital grows, `q` reaches what the stores can sell and the best length is the longest the
  capital carries. With 320 units per tick at 19 credits: `K` = 40,000 carries `D` ≈ 5-6, 60,000
  ≈ 14, 100,000 ≈ 27, 168,000 = 50. This is the ladder of the leaders of the practice games
  (median 5-6 in ticks 0-10, 6-10 in 11-30, 12-25 in 31-60, then 50).
* The base (`AdaptiveAgent._duration`) values every unit at the reservation price, so short of
  cash it maximises units and takes the shortest length. Internal rate of return per tick of one
  contract at retail/offer = 1.6 (retail 30 against 19): 3.3% for `D = 3` rolled, 8.0% for 5-6,
  7.4% for 8, 1.9% for 50.

### 1.5 What is worth less than 0.5% of the score

* **End of the game.** A contract that ends `j ≥ 1` ticks after the last tick wastes
  `0.2·(j + 1)·c`; one that ends exactly at the last tick wastes `1.0·c`. Ending one tick after
  the last tick is the optimum (`0.4·c`), which is what the base aims at. The length is known to
  within ten ticks; aiming at the upper bound instead of the lower one would save about
  `0.3%` of the score in the worst case (four to five extra ticks bought with 3-tick contracts
  at 1.4 times the price). Not built.
* **Shelf overflow.** 0.02% to 0.3% of the units in the simulator, 0.6% in the practice games:
  under 0.1% of the score. Not built.
* **Cancelling a dear contract in mid-life to take cheap capacity.** It loses 20% of the
  remaining value to save `(21 − 18)/21 = 14%` of it. Never worth it with the documented penalty;
  dear capacity is bought short instead (section 2.5).
