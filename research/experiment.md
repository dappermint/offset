# Which price arrives late matters

On 10 October 2025, ETH/BTC moved by at least 0.5% in 171 one-second intervals. Reusing the previous BTC close reversed the direction in **10**. Reusing the previous ETH close instead reversed it in **54 different intervals**. This is a replay of simulated delays on [Binance spot closes](https://github.com/binance/binance-public-data#klines), with no measurements of Derpetual's feeds or execution.

## One second under the microscope

At 21:20:16 UTC the [ETHUSDT close](https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1s/ETHUSDT-1s-2025-10-10.zip) rose from 3,450.11 to 3,474.19. The [BTCUSDT close](https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1s/BTCUSDT-1s-2025-10-10.zip) rose faster, from 102,858.15 to 106,174.99. Dividing the two updated prices gave a **2.44779% fall** in ETH/BTC. Keeping the earlier BTC price gave a **0.69795% rise**. This example was selected for its large discrepancy.

For every second after midnight, both calculations start from the same previous pair of closes. We replace one current input for this second only, then reset. A reversal requires strictly opposite signs. Unchanged quotes count separately. All thresholds apply to the absolute return from the previous matched quote. Candle times label the start of each UTC second. Two trades in the same candle need not have occurred at the same instant.

## Changes in the formula and the delayed input

Each row uses the formula's own moves of at least 50 basis points (0.5%) on 10 October. The last column additionally requires the simulated move to reach 10 basis points in magnitude, to exclude tiny sign changes.

| Formula | Delayed input | Qualifying seconds | Reversals | Reversals clearing 10 bp |
| --- | --- | ---: | ---: | ---: |
| ETH / BTC | BTC | 171 | 10 | 6 |
| ETH / BTC | ETH | 171 | 54 | 31 |
| SOL / BTC | BTC | 217 | 8 | 6 |
| SOL / BTC | SOL | 217 | 49 | 15 |
| ETH + 0.03 × BTC | BTC | 52 | 0 | 0 |
| ETH + 0.03 × BTC | ETH | 52 | 6 | 1 |

**Same seconds, same inputs.** ETH/BTC and the ETH basket both cleared 50 bp in 39 seconds. Delaying BTC reversed the ratio five times and the basket zero times. Delaying ETH reversed the ratio 28 times and the basket six times. Each second appears exactly once among these four counts.

There is a simple reason. With positive prices, updating just A in A/B follows A's direction. Updating just B follows the opposite of B's direction. If both prices move the same way and the ratio changes, exactly one partial update points the wrong way. If they move in opposite directions, neither does. In a positive weighted sum, each partial update follows its own input, so the conditions swap. This gives a test for the simulator independent of any chosen delay rate. The [replay](replay.py) checks the identity on every transition, including flat inputs and unchanged outputs.

## A direction test alone rewards frozen prices

Holding the last matched pair always displays zero change. It avoids every strict reversal and misses every genuine move. For the 171 ETH/BTC intervals above, carrying just the previous BTC price was closer to the matched return 159 times, further away 10 times and tied twice. Mean absolute error was **27.72 bp** for carrying BTC and **80.12 bp** for holding both. Selecting large matched moves mechanically penalises holding. Over all 86,399 transitions that day the respective means were **0.73 bp** and **1.25 bp**. A useful preview should show direction, error magnitude and the number of stale or flat quotes together.

## Scope and reproduction

The 10 October session was selected for stress. With BTC delayed, ETH/BTC reversals changed from 57 of 591 at 25 bp to 3 of 33 at 100 bp. The comparison sessions on 3, 11 and 17 October 2025 had **no qualifying moves at 50 bp** for any of the three formulas. Their reversal rates at that threshold are undefined. These adjacent seconds can cluster and actual delay frequencies are unknown. The counts describe the chosen tapes under an injected fault and cannot estimate live failure probabilities.

Run from the repository root with Python 3.

```sh
python3 tools/data.py
python3 research/replay.py --check
```

[Source pins](../data/sources.json) include every archive URL and tape checksum. The independent Python calculation compares integer cross-products of prices in hundredths of USDT. Only reported magnitudes use floating point. Omit `--check` to rebuild [results.csv](results.csv), which includes all seconds at threshold zero and leaves means empty for groups with no observations. `carry_flat` counts zero displayed returns. The difference between `moves` and the two closer counts gives the number of ties.
