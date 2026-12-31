# What the delay limit would have admitted

At 21:20:06 UTC on 10 October 2025, the maximum modelled BTC age for ETH + 0.003 × BTC was **56.620 seconds**. A minute-old BTC input would have produced a 51.516 log basis point error, above the 50 point budget. The rule rejected that quote. It accepted 80,790 other minute-old inputs that day without a miss.

## Test before revealing the current BTC close

Use the [pinned Binance spot candles](../data/sources.json), with [times labelling the start of each UTC second](https://github.com/binance/binance-public-data#klines). For each age $a$ use current ETH $E$ and BTC $B$ from $a$ seconds earlier. Set the carried price $q=F(E,B)$. Assume zero initial error and a bound of $0.001a$ on the absolute log displacement of BTC. This assumed rate of 10 log bp per second is a scenario, not a measured speed limit.

Admit only if the worst absolute log error is at most $0.005$. ETH/BTC admits up to and including 5 seconds. For $E+kB$ with $k>0$, put $w=kB/q$. The upward BTC endpoint gives the larger absolute log error, so admit if

$$
w(\exp(0.001a)-1)\le\exp(0.005)-1.
$$

Now reveal current BTC and compare the carried price with the matched price. A **breach** means BTC left the assumed endpoint range. A **miss** means the price exceeded the error budget. The [independent calculation](delay_study.py) checks that every admitted miss occurred during a breach. That implication held in all 8,288,640 trials. It makes no claim about intermediate prices along a path.

## Comparing against a fixed five-second limit

Every formula uses the same 86,340 timestamps per day, from 00:01:00 UTC onwards, at ages 1, 5, 6, 10, 11, 15, 30 and 60 seconds. Each row below covers 690,720 trials on 10 October 2025. The fixed rule admits 172,680 in each row.

| Formula | Fixed misses | Formula admissions | Breaches among admissions | Misses among admissions |
|---|---:|---:|---:|---:|
| ETH / BTC | 288 | 172,680 | 1,260 | 288 |
| ETH + 0.03 × BTC | 38 | 345,360 | 1,596 | 185 |
| ETH + 0.003 × BTC | 0 | 685,170 | 1,793 | 0 |

The heavier basket doubled admissions and more than quadrupled misses. At 10 seconds it admitted every trial, and 101 of 122 BTC breaches caused a miss. Even at one second, the ratio missed 49 times. On the comparison days of 3, 11 and 17 October neither policy admitted a miss.

These are simulated ages. Overlapping trials cluster, the grid weights ages arbitrarily and admission depends on the observed inputs. The totals cannot estimate live failure rates. In particular, rejecting delayed inputs can reduce misses simply by showing fewer quotes.

A [follow-up comparison with local elasticity](novelty.md#what-actually-happened-on-the-tapes) found that a simple BTC weight rule also rejected the opening example. It admitted 84,481 additional cases across the four days without an additional miss.

## Reproduce

Run from the repository root. The [full results](delay_results.csv) include all misses before filtering. Admission and error tests use integer cents and rational bounds on exponentials. The script stops on any ambiguous comparison. Only the worked example rounds for display.

```sh
python3 tools/data.py
python3 research/delay_study.py --check
```
