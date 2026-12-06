"""Who bids when: distinct teams with an accepted bid per round, by block of rounds (1-10, 11-26,
27-40), and per team the number of rounds it bid in, real (the exports) against simulated auctions in
the real order of the stores (a simulated bid counts if it was above the visible price when made).

    PYTHONPATH=src python experiments/realfield/bidders.py game13 [--seeds 10] [--seed realfield-dev]
"""

import argparse
import collections
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]

import auction_check as ac  # noqa: E402
import timing  # noqa: E402

BLOCKS = ((1, 10), (11, 26), (27, 40))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("match", choices=sorted(ac.MATCHES))
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed", default="realfield-dev")
    args = ap.parse_args()
    recs, _, _ = timing.load(args.match)
    real = collections.defaultdict(set)
    for r in recs:
        real[r["round"]].add(r["team"])
    log: dict[tuple[int, int], set[str]] = collections.defaultdict(set)
    current = [0]
    build = ac.build_agent

    def logged(spec, strategy, rng):
        agent = build(spec, strategy, rng)
        bid = agent.auction_bid

        def wrapped(obs, rnd, *, final, _bid=bid):
            amount = _bid(obs, rnd, final=final)
            if amount is not None and amount > rnd.high_bid:
                log[(current[0], rnd.store_id)].add(obs.me)
            return amount

        agent.auction_bid = wrapped
        return agent

    ac.build_agent = logged
    orders = []
    for i in range(args.seeds):
        current[0] = i
        _, _, rounds = ac.play(args.match, f"{args.seed}/{args.match}/auction/{i}")
        orders.append([sid for sid, _, _ in rounds])
    for a, b in BLOCKS:
        rv = st.fmean(len(real[k]) for k in range(a, b + 1))
        sv = st.fmean(st.fmean(len(log[(i, orders[i][k - 1])]) for k in range(a, b + 1)) for i in range(args.seeds))
        print(f"{args.match} rounds {a}-{b}: distinct bidders per round real {rv:.2f} sim {sv:.2f}")
    teams = sorted({t for s in real.values() for t in s} | {t for s in log.values() for t in s})
    print("team: rounds with an accepted bid in rounds 1-10 / 11-26 / 27-40, real -> simulated mean")
    for t in teams:
        rr = [sum(1 for k in range(a, b + 1) if t in real[k]) for a, b in BLOCKS]
        ss = [st.fmean(sum(1 for k in range(a, b + 1) if t in log[(i, orders[i][k - 1])]) for i in range(args.seeds))
              for a, b in BLOCKS]
        print(f"  {t[:14]:14s} {rr[0]:2d} {rr[1]:2d} {rr[2]:2d} -> {ss[0]:4.1f} {ss[1]:4.1f} {ss[2]:4.1f}")


if __name__ == "__main__":
    main()
