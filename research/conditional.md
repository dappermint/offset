# Does the latest ETH move improve the BTC range?

**It improved the forecast of how far BTC moved. We found no consistent improvement in the direction of ETH/BTC at equal call rates.** Across four unseen weeks, adding the current ETH move lowered the BTC forecast loss by 12.6%. When each model picked its strongest 275 direction calls, the timing and volatility control made zero sign errors and the new model made one. One event is too little to distinguish them reliably.

## The test

We fixed the [test plan](conditional_protocol.md) before scoring 27 October to 23 November 2025. We trained on the eleven days already examined in the [selection study](oracle_selection.md), including its former holdout. Requiring eight prior BTC intervals each UTC day left 2,984 training pairs. The [fitted coefficients](conditional_fit.json) stayed fixed throughout the next 28 days.

The new data comprise 281,310 [Pyth Core update events](https://github.com/pyth-network/pyth-crosschain/blob/main/target_chains/ethereum/sdk/solidity/IPythEvents.sol#L5-L16) on Base. At each ETH-only transaction, use the ETH and BTC prices displayed immediately beforehand as the reference. Require the new ETH publication second to be later than the stored BTC publication second. The prediction uses only updates already submitted.

The replay found 161,182 eligible transactions. In **5,505 (3.42%)** a later BTC transaction that day carried the same publication second as the new ETH price. Those pairs let us evaluate the missed BTC move and the matched ETH/BTC direction. A later match is unknown at decision time. Updates submitted to this contract are a selected sample. Matching publication times does not establish simultaneous source observations, client receipt times or Derpetual's behaviour.

## Forecast quality

Each fitted radius targets the 95th percentile of the absolute BTC return. One basis point here means a simple return of 0.01%. For an actual move y and forecast radius q in basis points, [quantile loss](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.mean_pinball_loss.html) charges 0.95 times the shortfall when y exceeds q and 0.05 times the excess width otherwise. Lower is better. A very wide range can avoid breaches and still score poorly.

| Inputs to the BTC radius | Mean radius (bp) | Mean loss (bp) | BTC outside range |
|---|---:|---:|---:|
| Fixed ±0.1% | 10.00 | 0.5194 | 235 / 5,505 (4.27%) |
| BTC publication gap | 7.83 | 0.4748 | 367 / 5,505 (6.67%) |
| Timing and prior BTC volatility | 7.49 | 0.4014 | 360 / 5,505 (6.54%) |
| Same inputs plus current ETH move | 6.87 | 0.3510 | 346 / 5,505 (6.29%) |

The ETH model reduced loss in **all four weeks and 26 of 28 days**. Its ranges were narrower on average, with 14 fewer breaches than the control. Both fitted models missed the intended 5% breach rate. Neither provides a 95% guarantee.

| Week starting (UTC) | Matched pairs | Control loss | With ETH loss |
|---|---:|---:|---:|
| 27 Oct | 1,293 | 0.2955 | 0.2545 |
| 3 Nov | 1,519 | 0.3897 | 0.3310 |
| 10 Nov | 1,238 | 0.3975 | 0.3622 |
| 17 Nov | 1,455 | 0.5112 | 0.4480 |

For a broader check, compare [Binance BTCUSDT](https://github.com/binance/binance-public-data#klines) closes immediately preceding the stored BTC and new ETH publication seconds. On all 161,182 transactions, loss fell from 0.3756 to 0.3413 (9.1%). Here breaches **rose** from 4.30% to 5.40%. The tighter forecasts improved the score at a cost in coverage. The exchange check measures BTC displacement only.

## Direction at equal call rates

Rank by the absolute ETH move divided by the predicted BTC radius. Both models therefore know the ETH move when deciding whether to give a direction. Only the last model also uses it to predict the BTC range. Choose the same number of highest-ranked cases, breaking ties chronologically. This retrospective [risk and coverage comparison](https://proceedings.mlr.press/v97/geifman19a.html) uses the matched sample. A live system cannot know its future rank or which submissions will have a match.

| Fraction selected | Calls | Fixed errors | Gap-only errors | Control errors | With ETH errors |
|---|---:|---:|---:|---:|---:|
| 1% | 55 | 0 | 0 | 0 | 0 |
| **5% primary test** | **275** | **6** | **1** | **0** | **1** |
| 10% | 550 | 23 | 17 | 5 | 4 |

The two main models agreed on 186 of the 275 picks. All 186 were correct. Of the 89 picks unique to each, the control missed none and the ETH model missed one. Reversing the result at 10% by one call illustrates the uncertainty. The observation windows overlap, so treating every tick as independent would overstate the evidence.

**The deciding case.** On 3 November at 15:29:00 UTC, [ETH fell 8.68 bp](https://basescan.org/tx/0x2083b1807ccf2408d000db42d53063779774286b724cefae0da035478d23d6f7) over five publication seconds. The [matching BTC price](https://basescan.org/tx/0x642af75da07d8280c6375a9cd23266fbe9ac7fb6f6e0c88d18dacd283a13131f) fell 11.15 bp over the final second. ETH/BTC rose 2.47 bp. Both models would call a fall with their unscaled thresholds. The new model ranked it 261st and the control 367th, on opposite sides of the 275-call cutoff.

### What would the frozen rule actually call?

With no ranking, call in ETH's direction whenever the absolute ETH move exceeds the forecast BTC radius. The control called 17,576 times (10.90% of eligible transactions) and the ETH model 16,036 times (9.95%). Among calls with later exact Pyth matches, the control had 38 wrong signs in 989 and the ETH model 15 in 868. BTC broke its range on 165 of those 989 calls (16.68%) and 73 of 868 (8.41%) respectively. **The selection effect weakened but remained.** These policies spoke at different rates and on different cases.

Two further checks clarify what the sample permits.

- Ranking the full eligible set first gave each model 8,059 calls. Only 505 control calls and 446 ETH-model calls could be scored, with four and two wrong signs respectively. The remaining outcomes are unknown.
- Waiting for block end and excluding blocks updating both feeds left 1,076 matched cases. The same fitted models scored 0.4210 and 0.3470. Both made zero mistakes in their top 53. Some transaction-level decisions exist only within a block.

## Why timing changes the result

Let a be the BTC publication gap in seconds, h the time since the prior ETH publication, and x the absolute ETH return in basis points. The two intervals share their end time. Their overlap as a fraction of the ETH interval is f = min(1, a/h). Use the last eight completed BTC returns in basis points to set s = √(sum of squared returns / total seconds).

We fitted non-negative linear quantile regressions with [SciPy's HiGHS solver](https://docs.scipy.org/doc/scipy-1.15.3/reference/optimize.linprog-highs.html). Both main models include a constant, √a, √h and s√a. The last model adds x and fx. The fitted coefficient on √h was zero in both. Rounded formulas are

```text
control   = 1.9833 + 0.2276 √a + 1.5018 s√a
with ETH  = 0.8389 + 0.2698 √a + 1.1246 s√a + (0.0067 + 0.6525 f) x
```

**Exploratory finding.** If the entire ETH move lies inside the BTC gap, f = 1. The predicted radius then grows by about 0.659 bp for every additional basis point of ETH movement. Even an enormous move can only bring the ranking score x/q up towards 1/0.659 ≈ 1.52. The observed top-5% cutoff was 2.015. That excludes all 3,456 fully overlapping cases from the ETH model's top 275. The control still picked 29 of them.

The unscaled rule shows the same shift. In fully overlapping cases the control made 235 calls with 27 wrong signs. The ETH model made 34 with zero wrong. In the other cases it increased calls from 754 to 834 and mistakes from 11 to 15. The aggregate improvement depends on **which situations the model avoids**.

The distinction is mathematical. For signed simple returns e and b, the matched ratio return is (e − b)/(1 + b). A large BTC move against ETH can break the symmetric range while reinforcing the direction. The relevant next target for direction is the probability that BTC moves *the same way and further* than ETH, conditional on information already available. The [direct reversal study](reversal.md) tests that idea on the next eight weeks.

## Reproduce

The [summary CSV](conditional_results.csv) records the two decision timings, both comparison sources, four weekly windows and the pooled results. Within each group, whole-sample forecast metrics repeat across policies. The `scored_5` policy ranks the labelled rows, `eligible_5` ranks before matching, and `frozen` uses the unscaled forecast. The audit export gives each matched transaction's inputs, forecasts and ranks. Direction correctness is +1 for agreement, −1 for disagreement and 0 for a flat leg or tie. Filter by decision unit before counting.

The [test data reader](../tools/pyth_test_data.py) pins the CSV hash across 168 contiguous block ranges. A second provider agreed on four Monday samples. We preserved one [ETH](https://basescan.org/tx/0x8dde088745e4c0b9145d983f32400435436d91065d5cfa4042bf149f292cf112) and one [BTC](https://basescan.org/tx/0xabbd00ac9c1a83939663d5c19f7e9f1e936e72b8bd39c3d083699e6af8971c3c) update whose publication times were two seconds ahead of the block clock. The replay uses transaction order and differences between publication seconds. The [BTC manifest](../data/btc_test.json) pins each daily archive and the decoded tape.

The fitted models are in the repository. From its root, use Python 3.10+ to [fetch the study data](../tools/fetch_study.py) once. The `--all` option includes this four-week test and the earlier training period. Rerun the same command to resume from cached ranges and archives.

```sh
python3 tools/fetch_study.py --all --rpc https://base.gateway.tenderly.co
```

Then verify and replay offline using the Python standard library.

```sh
mkdir -p dist
python3 tools/pyth_test_data.py --check
python3 tools/btc_test_data.py --check
python3 research/test_conditional.py
python3 research/conditional.py --check --audit dist/conditional_cases.csv
```

To independently refit the models, run `uv run research/fit_ranges.py --check`. That optional command uses SciPy 1.15.3 and the older Pyth tape only. The [analysis code](conditional.py) and [fit code](fit_ranges.py) are separate.
