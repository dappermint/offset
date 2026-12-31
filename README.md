# Offset

**ETH updates. BTC is still showing an older price. Will the ETH/BTC move survive the next update?**

On [7 December 2025 at 16:18:37 UTC](lean/CASES.md), the ETH update alone put the ratio up **0.089%**. The matching BTC price arrived in a later Base block. BTC had risen **0.172%**, so the ratio was actually **down 0.083%** against the original quote.

[Lean 4 proof](lean/Offset.lean) · [Six examples with transactions](lean/CASES.md) · [Eight-week study](research/reversal.md) · [Market formula lab](LAB.md)

## The rule

Start from the displayed E₀/B₀. ETH updates to E₁, then BTC catches up to B₁. Both changes in the ratio are measured against that same starting quote. For positive prices and a non-flat ETH move, the arrow reverses exactly when

$$
(E_1-E_0)(E_1 B_0-E_0 B_1)<0.
$$

Equivalently, BTC moved in the same direction as ETH and further in percentage terms. If BTC's absolute return is bounded by *r* and ETH moves strictly more than *r*, the direction survives. Equality can give a tie.

For a linear bound *r = c + tv* on absolute simple returns, with initial uncertainty *c* ≥ 0 and growth rate *v* > 0, the exact limit is **t < (|e| − c) / v**, where *e* is the ETH return. The [worked example](lean/README.md#the-age-limit) shows how a real price move broke the assumed bound.

[Lean](lean/README.md) proves these claims and the classifier used to replay the labels. It uses exact integer products and rational comparisons. With [elan](https://github.com/leanprover/elan) installed, run

```sh
cd lean
lake build
lake exe replay examples.tsv
```

Expected output is `Checked 6 rows, 3 reversals.` The six examples are deliberately varied. The proof takes the prices as inputs and makes no assumptions about how often a reversal occurs.

## What happened on Base?

We followed Pyth ETH/USD and BTC/USD updates from 24 November 2025 through 18 January 2026. Of **221,496** eligible ETH updates, only **6,413 (2.90%)** had a later BTC update on the same day with exactly the same publication second. The classifier found **2,016 reversals** among those matches. We cannot assign a Pyth outcome to the rest.

The earlier ETH moves during the gap were informative. The original ratio already reflected those moves while BTC was still catching up. Among matches where an earlier non-zero ETH move could be measured, we found this exploratory split.

| Earlier ETH move relative to the newest | Reversals | Rate |
|---|---:|---:|
| Same direction | 877 / 1,371 | 63.97% |
| Opposite direction | 204 / 955 | 21.36% |

The ordering held in each of the eight weeks. A [pre-planned model](research/reversal_protocol.md) using earlier moves also improved mean squared probability error from 0.1838 to 0.1585 on the matched sample. The [full report](research/reversal.md) separates this result from the exploratory split, tests selection effects and shows where the ranking changes under different cutoffs. The data do not establish a live error rate or trading opportunity.

## Check all 6,413 labels

From the repository root, use Python 3.10+ to fetch the verified historical inputs once. The [data guide](research/reversal.md#reproduce) covers RPC limits and offline checks. The raw archives stay outside Git.

```sh
python3 tools/fetch_study.py --rpc https://base.gateway.tenderly.co
python3 tools/replay_examples.py --check --all dist/matches.tsv
(cd lean && lake exe replay ../dist/matches.tsv)
python3 research/reversal_study.py --check
python3 research/reversal_history.py --check
```

The Lean run should print `Checked 6413 rows, 2016 reversals.` It verifies the arithmetic label of every supplied row. The [Python replay](research/reversal.py) handles event ordering, matching, selection and forecasting. The [six browser cases](examples/replay.json) and Lean examples share one [exporter](tools/replay_examples.py). Running `python3 tools/replay_examples.py --check` alone needs no archive.

## Other market equations

The [Rust and WebAssembly lab](LAB.md) replays simulated delays on Binance spot candles. It includes the [maximum-age derivation](research/delay.md) for ratios, baskets and spreads, a [study of failed movement assumptions](research/delay_study.md) and [related work](research/novelty.md). Those derivations and the empirical models are outside the Lean proof.

This is independent work inspired by [Derpetual's abstract futures](https://www.derpetual.com/writings/beyond-perps-abstract-futures). The experiments use public Pyth and Binance data. They do not measure Derpetual's infrastructure.

## Source archives

Run `python3 tools/package.py` to make the standalone Lean project and the combined source tree under `dist/`. Both include GitHub Actions checks. Neither needs a data download to build the proof or verify the six examples.
