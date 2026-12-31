# Can we predict when the displayed ETH/BTC move will reverse?

**Yes, on the matched Pyth sample.** Over eight previously unused weeks, predicting reversals directly beat both of our range models on probability accuracy every week. At the same 5% call rate, the direct model made three mistakes in 320 calls. The range models made seven and eight. That small difference in mistakes was sensitive to the call cutoff and the source used to score it.

The more consistent finding was the value of earlier price changes during the gap. Adding this history to the direct model reduced probability error by a further 13.8%. Its lowest-risk 320 calls had four mistakes.

## A test on later dates

We fixed the [comparison](reversal_protocol.md) before scoring the new dates. We trained on 39 days through 23 November 2025. There were 8,459 matching transactions and 2,569 reversals. We refitted the earlier range models on those same pairs. All model coefficients and prospective cutoffs stayed fixed for 24 November 2025 through 18 January 2026.

The new tape contains 414,799 Pyth updates on Base. After daily warm-up and excluding flat ETH moves, 221,496 transactions qualified. Only **6,413 (2.90%)** received a later BTC update with exactly the same publication second as ETH. Of these, 2,016 (31.44%) reversed and none tied. The matched sample can be systematically different from the rest. No live error rate follows from it.

| Model | Brier score ↓ | Log loss ↓ | Errors in 64 calls (1%) | Errors in 320 (5%) | Errors in 641 (10%) |
|---|---:|---:|---:|---:|---:|
| Training reversal frequency | 0.2157 | 0.6228 | — | — | — |
| Fixed BTC range | 0.2030 | 0.5893 | 1 | 14 | 51 |
| Gap-only range | 0.2004 | 0.5809 | 1 | 7 | 33 |
| Timing and volatility range | 0.1963 | 0.5697 | 0 | 7 | 27 |
| Range including ETH move | 0.1941 | 0.5615 | 1 | 8 | 13 |
| **Direct reversal model** | **0.1838** | **0.5358** | 0 | **3** | 13 |
| Direct model with earlier moves | 0.1585 | 0.4781 | 0 | 4 | 12 |

The main model reduced mean squared probability error (Brier score) by 6.4% against the timing and volatility range and 5.3% against the range including ETH. All three of the direct model's errors at 5% were shared with both range models. It shared 222 picks with the first and 254 with the second. All the remaining errors belonged to picks unique to the respective range model in that pairwise comparison.

**The low probabilities were optimistic.** The direct model forecast 1.76 mistakes among the 320 it ranked safest. Three occurred. The history model forecast 1.54 and made four. The direct model's average estimated probability across all matches was 29.87%, against 31.44% observed. Its score improved without achieving perfect calibration.

## How much depends on being able to rank the whole sample?

The table ranks matched cases retrospectively by estimated risk and keeps the lowest-risk fraction. Neither the eventual match nor the full distribution is available in advance. We also froze each model's cutoff at the lowest-risk 5% of **all eligible training transactions**. Applying these thresholds one update at a time gave different call rates.

| Model | All calls | Call rate | Wrong / calls we could score |
|---|---:|---:|---:|
| Timing and volatility range | 8,540 | 3.86% | 14 / 487 |
| Range including ETH | 9,637 | 4.35% | 9 / 479 |
| Direct | 10,919 | 4.93% | 10 / 502 |
| With earlier moves | 10,586 | 4.78% | 7 / 488 |

The direct model no longer beat both controls. When we instead kept 11,074 picks per model across **all** eligible updates and scored only the matches, the four rows above yielded 24 / 618, 11 / 540, 10 / 506 and 7 / 513 errors. Those denominators show why neither comparison resolves live performance.

Two further checks used the same frozen models.

- **At block end**, 1,499 cases matched. The direct model's Brier score was 0.1809 against 0.1936 and 0.1919. In the safest 74 calls, the direct model made zero mistakes and the two range controls each made one.
- **On the broader exchange check**, we replaced the missing BTC return with the [Binance BTCUSDT](https://github.com/binance/binance-public-data#klines) move between the last completed candles preceding the two publication seconds. This hybrid outcome is available on all 221,496 transactions. The direct model still improved Brier score, but made 80 mistakes in 11,074 picks against 206 and 70. The history model made 61. The exchange comparison cannot establish a Pyth outcome.

## What happened while BTC was stale?

The history model was planned. The following breakdown is exploratory. Suppose ETH updated several times while the BTC mark stayed put. Take the first ETH price published at or after that BTC mark and the last ETH price available **before** the new ETH update. Compare the direction between them with that of the new ETH move. Cases without a measurable non-zero earlier move drop out of this breakdown.

| Direction of earlier ETH move relative to latest | Matched reversals | Rate | Exchange proxy rate |
|---|---:|---:|---:|
| Same | 877 / 1,371 | 63.97% | 61.56% |
| Opposite | 204 / 955 | 21.36% | 19.32% |

The same-direction group had the higher reversal rate in each of the eight weeks on both sources. To compare similar timings, group transactions by exact BTC gap, exact ETH interval and current absolute ETH size in bands split at 1, 3 and 10 bp. Give both groups the same weight in each stratum, equal to the smaller group count. The matched rates were 65.70% and 21.86% with 324 units of overlap weight per group. [Weekly counts and standardised rates](reversal_history.csv) are reproducible from the [breakdown script](reversal_history.py).

There is a mechanical reason to investigate this. The reference already contains the earlier ETH changes. The next ETH-only move covers just one interval, while BTC may still have several intervals to catch up on. A reversal in this study is a correction relative to that asynchronous reference. It does not imply an executable profit or show that ETH causes BTC to move.

## What we predicted

Suppose the displayed price is E₀/B₀. ETH updates to E₁ while BTC still reads B₀. Let e = E₁/E₀ − 1 and b = B₁/B₀ − 1, where B₁ will be revealed later. The matched ETH/BTC return is (e − b)/(1 + b). For positive prices and a non-flat ETH move, a strict reversal occurs precisely when **e(e − b) < 0**. A large BTC move against ETH reinforces the direction. A large move the same way can overturn it.

The [replay](reversal.py) uses integer cross-products for that event. It excludes flat ETH moves and counts matched flat ratios separately. The stored reference can have asynchronous prices. The call always follows ETH or abstains. The experiment never trades against a predicted reversal.

**Timing.** Use the daily event order from [Pyth Core on Base](https://docs.pyth.network/pro/contract-addresses). Wait for eight completed BTC returns. Decide at the end of ETH-only transactions when ETH's publication second is newer than the stored BTC mark. Score against the first later BTC update that same day with exactly ETH's publication second. A missing match is unlabelled. [Publication timestamps](https://github.com/pyth-network/pyth-crosschain/blob/main/target_chains/ethereum/sdk/solidity/IPythEvents.sol#L5-L16) identify updates, without establishing simultaneous source observations or client receipt. Transactions inside one block may be impossible to act on individually.

**Models.** We refitted the [earlier ranges](conditional.md) on the same training pairs. Each range ranking uses absolute ETH movement divided by the predicted BTC radius. A logistic fit on minus log(1 + score) maps that ranking to reversal probability. Its slope is positive for all four baselines, preserving their order. The control uses both publication gaps and trailing BTC volatility. The conditional range adds the current ETH move and its overlap with the BTC gap.

The direct model fits a logistic regression to the reversal outcome. Its features are the direction and log-transformed size of the ETH move, both log publication gaps, prior BTC volatility scaled to the BTC gap, the fraction of the ETH interval overlapping that gap, and an interaction between that fraction and ETH magnitude. The history variant adds the earlier movement already seen in either feed during the other's stale interval, oriented in the current ETH direction, with its duration. Both endpoints must be known before the new ETH update. All logistic fits use training-only standardisation, a free intercept, unit ridge penalty and no class weighting. The [fit script](fit_reversal.py) stores [coefficients](reversal_fit.json) in the original feature units.

**Scoring.** [Brier score](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) is the mean squared difference between predicted probability and the binary reversal label. Smaller is better. Log loss penalises confident mistakes particularly heavily. Neither ensures [calibration](https://scikit-learn.org/stable/modules/calibration.html) among the lowest-risk calls. We check their actual mistakes against the sum of their predicted probabilities. Overlapping observations and only eight weeks limit statistical inference.

## Reproduce

[Full results](reversal_results.csv) give pooled and separate weekly rankings for each decision timing and price source. The unit is either a transaction or a block. The two replays overlap. Periods labelled by date are seven days starting that UTC date. In the audit, outcome 1 means reversal, 0 agreement and 2 a tie. Each risk is a probability and rank 1 is the lowest risk. History fields are signed inverse-hyperbolic-sine moves in basis points and fractions of the stale interval covered.

The [Pyth data reader](../tools/pyth_reversal_data.py) verifies the pinned event tape from 336 contiguous ranges. A second provider agreed on all 805 events sampled across eight Mondays. Two ETH publications led their block clocks by [seven](https://basescan.org/tx/0xbc1482d2b475b3c245c723e755e84b7095ad6660a182d98b4defb96d4c5dac45) and [six](https://basescan.org/tx/0x67272d77b6a47264202a4e06da9361a11b8c4c81b40e31313e62c849e322b7c7) seconds. We retained both. Event order comes from the chain. The [BTC benchmark manifest](../data/btc_reversal.json) pins the 56 exchange archives and the decoded file.

From the repository root, use Python 3.10+ to [fetch the two tapes](../tools/fetch_study.py) once. The script verifies the decoded data against pinned SHA-256 hashes and caches Base ranges and Binance archives under `.cache/`. Rerun the same command to resume. The public RPC is an example. If your Base archive provider limits ranges, add `--chunk 480`.

```sh
python3 tools/fetch_study.py --rpc https://base.gateway.tenderly.co
```

Then verify and replay offline using the Python standard library.

```sh
mkdir -p dist
python3 tools/fetch_study.py --check
python3 research/test_reversal.py
python3 research/reversal_study.py --check --audit dist/reversal_cases.csv
python3 research/reversal_history.py --check
```

The [scoring script](reversal_study.py) uses only frozen coefficients. To independently refit all models, fetch the older data with `python3 tools/fetch_study.py --all --rpc https://base.gateway.tenderly.co`, then run `uv run research/fit_reversal.py --check` with SciPy 1.15.3.
