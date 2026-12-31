# When the oracle gives an answer

**The ±0.1% BTC assumption failed more often when ETH/BTC gave a definite direction.** In a separate week of Pyth updates on Base, it failed in 8 of 79 calls (10.13%) against 37 of 1,573 matched cases overall (2.35%). Five calls had the wrong sign. The particular contrast matters more than its magnitude. Only a small, selected fraction of updates could be scored against an exactly time-matched BTC price.

## One reversal you can inspect

On 10 October 2025, the following three successive Base blocks ended with these [Pyth Core](https://docs.pyth.network/pro/contract-addresses) prices. Times are UTC. We checked both values in each block using historical [getPriceUnsafe](https://api-reference.pyth.network/price-feeds/evm/getPriceUnsafe) calls against the Base contract, independently of the event decoder.

| Block | Block time | ETH/USD | ETH published | BTC/USD | BTC published |
|---|---|---:|---|---:|---|
| [36670704](https://basescan.org/block/36670704) | 21:12:35 | 3,832.04283347 | 21:12:29 | 113,799.18467201 | 21:12:19 |
| [36670705, ETH update](https://basescan.org/tx/0x9c6a1a75786b59acf036e8ee2b58dd428c1e08e6303396e4eeb02b10641f9a39) | 21:12:37 | 3,826.14323686 | 21:12:31 | 113,799.18467201 | 21:12:19 |
| [36670706, BTC update](https://basescan.org/tx/0xeca79ccd61cb8654df14211f1000bc48e815985ca16fa4996beaa1703337f6a2) | 21:12:39 | 3,826.14323686 | 21:12:31 | 113,622.00000000 | 21:12:31 |

Taking the first displayed ratio as the reference, ETH alone implied **−0.15395%**. Even allowing a 0.1% decline in BTC still implied a fall in the ratio. The matching BTC price arrived in the next block and was down **0.15570%**. The matched ratio had actually risen **0.00175%**. This reversal is tiny. The example illustrates which assumption failed and says nothing about executable profit.

Two different intervals appear here. The published BTC price in the middle block was 12 seconds behind ETH in publication time. The two updates with identical publication seconds landed in blocks stamped two seconds apart.

## How we made each call

Use signed integer price changes and the same fixed ±0.1% input envelope as the [earlier one-second simulation](coverage.md). This width is our scenario, independent of Pyth's confidence field.

1. Replay [PriceFeedUpdate events](https://github.com/pyth-network/pyth-crosschain/blob/main/target_chains/ethereum/sdk/solidity/IPythEvents.sol#L5-L16) in block, transaction and log order. Initialise each UTC day separately. Wait for both feeds and consider only transactions updating ETH alone, with ETH's publication second strictly newer than the stored BTC second. The last update per feed wins.
2. Let E₀ and B₀ be the prices displayed immediately before the transaction. They can have different publication times. The reference is that **displayed** E₀/B₀. Observe the new E₁. Call a rise if E₁ > 1.001 E₀, a fall if E₁ < 0.999 E₀ and abstain otherwise. The call uses no later BTC data.
3. Only for scoring, look for a later BTC transaction that day with **exactly the same publication second** as E₁. Never substitute the nearest price. A breach means |B₁/B₀ − 1| > 0.001. Score direction by the sign of E₁B₀ − E₀B₁. A breach can still produce the right direction. Ties are separate and none occurred among matched calls.

The original sample uses 3, 10, 11 and 17 October 2025. After examining those days we fixed the rule and chose the next complete Monday–Sunday period, 20–26 October. This is a retrospective holdout. It is short and adjacent to the original period.

| Pyth transaction sample | Eligible | Matched | Breaches among matches | Breaches among definite calls | Wrong signs among calls |
|---|---:|---:|---:|---:|---:|
| Original dates | 25,290 | 1,413 | 35 / 1,413 (2.48%) | 18 / 121 (14.88%) | 3 / 121 |
| Following week | 36,136 | 1,573 | 37 / 1,573 (2.35%) | 8 / 79 (10.13%) | 5 / 79 |

The overall column includes the calls. Restricting the comparison to abstentions gives 17 / 1,292 (1.32%) and 29 / 1,494 (1.94%). The week had only eight breaches among calls. We cannot precisely estimate the increase from these data.

## Three checks on the selection effect

**Could someone have seen that intermediate state?** Only 881 of 2,986 transaction matches received BTC in a later block. For a stricter replay, decide once at block end and exclude blocks updating both feeds. This changes both the reference and the sample. The original dates gave 10 / 325 breaches overall and 6 / 35 among calls. The following week gave 10 / 433 and 4 / 16. Across both periods, four of 51 calls had the wrong sign. These cases overlap the transaction study.

**Does matching select unusual updates?** Only 4.86% of eligible transactions had a later exact match. The contract stores updates submitted on-chain, so both the eligible sample and the availability of a match can depend on market activity. We therefore also measured the [Binance spot BTCUSDT](https://github.com/binance/binance-public-data#klines) return from the stored BTC publication second to the ETH publication second. At each boundary use the last candle ending strictly before it. This compares two Binance prices and never mixes USD and USDT levels. It checks how much BTC moved elsewhere. It cannot score the true Pyth direction.

| Benchmark | Breaches among all scored transactions | Breaches among calls |
|---|---:|---:|
| Original dates | 914 / 25,290 (3.61%) | 319 / 1,525 (20.92%) |
| Following week | 519 / 36,135 (1.44%) | 90 / 903 (9.97%) |

One interval lacked a same-day starting candle. The benchmark rate was higher among calls on each of the eleven days.

**Was BTC simply older when we made a call?** For each transaction call, compare against abstentions in the same dated UTC hour with the same gap in whole seconds between the two publication times. Drop calls with no such controls. Give each remaining call equal weight and use the mean of its controls. This is a descriptive adjustment. It does not equalise the interval between ETH updates, feed confidence, volatility within an hour or demand for updates.

| Comparison | Calls with controls | Breaches among those calls | Weighted abstention rate |
|---|---:|---:|---:|
| Pyth, original | 66 / 121 | 8 / 66 (12.12%) | 1.52% |
| Pyth, following week | 31 / 79 | 4 / 31 (12.90%) | 7.53% |
| Binance, original | 1,298 / 1,525 | 199 / 1,298 (15.33%) | 6.27% |
| Binance, following week | 801 / 903 | 72 / 801 (8.99%) | 2.31% |

A large ETH move triggers the call. If ETH and BTC move together during shocks, conditioning on that trigger can select seconds in which the BTC assumption is especially fragile. The adjustment leaves an association in both periods. Overlapping intervals, clustered shocks and sparse matches limit causal and statistical claims.

The useful next test is to calibrate the BTC range using the size of the observed ETH move as well as the publication gap, then measure wrong signs and abstentions on later data at matched call rates. A wider range that simply silences the system would be a poor result.

The [four-week test](conditional.md) now compares those models on later data.

## What the clocks record

The [Pyth Core contract on Base](https://basescan.org/address/0x8250f4af4b972684f7b336503e2d6dfedeb1487a) emitted 119,065 relevant updates over these eleven UTC days, 49,591 BTC/USD and 69,474 ETH/USD. We fetched all 43,200 blocks per day in contiguous ranges using the two public Base endpoints below. They agreed event by event on block hash, timestamp, indices, transaction, contract, topics and data. The [download script](../tools/pyth_base.py) pins the [feed IDs](https://docs.pyth.network/pro/price-feed-ids), block ranges, event signature and a SHA-256 digest of the decoded CSV. The price and confidence columns are integers in units of 10⁻⁸ USD.

Pyth publication and Base block timestamps are Unix seconds. The median difference between the block timestamp and publication was four seconds. Two ETH publications on 20 October were [eight seconds](https://basescan.org/tx/0x3fe435c3b1f01d2d042f84c61f3e6a4d2a938138023c474290602b8db99c78a8) and [one second](https://basescan.org/tx/0xac2e0f37917bbddffa5db7855499bc19c63e57bfbddbb49e7c1c037cb741defd) ahead of their block timestamps. We verified both against historical block headers and contract state and retained the timestamps. Neither transaction appears in the scored Pyth pairs. Event order comes from block and log order.

Neither clock records when individual sources measured their inputs or when a client received the data. Matching publication seconds does not establish simultaneous source observations. The contract history omits off-chain publications nobody submitted. This study measures a public Base feed. [Derpetual's design](https://www.derpetual.com/writings/abstract-markets) does not establish that it uses these updates. The [derp.trade risk documentation](https://docs.derp.trade/docs/risk#price-oracle-risk) discusses Pyth SOL/USD, a different feed and use case.

## Reproduce

The [daily counts](oracle_results.csv) keep price breaches, directional errors and missing matches separate. The [replay](oracle_selection.py) uses `data/pyth_base.csv.gz`, the [original market tapes](../data/sources.json) and a separately [pinned BTC benchmark](../data/btc_holdout.json). From the repository root, use Python 3.10+ to [fetch the study data](../tools/fetch_study.py) once. The `--all` option includes these earlier dates. Rerun the same command to resume from cached ranges and archives.

```sh
python3 tools/fetch_study.py --all --rpc https://base.gateway.tenderly.co
```

Then verify and replay offline using the Python standard library.

```sh
mkdir -p dist
python3 tools/fetch_study.py --all --check
python3 tools/pyth_base.py --csv dist/pyth_base.csv
python3 research/test_oracle_selection.py
python3 research/oracle_selection.py --check --pairs dist/pyth_matches.csv
```

To reconstruct the Pyth tape directly, either command below replaces the compressed copy only after matching its pinned checksum. Providers can change availability or range limits.

```sh
python3 tools/pyth_base.py --rpc https://base.gateway.tenderly.co
python3 tools/pyth_base.py --rpc https://base.api.pocket.network --chunk 480
```

The matched CSV includes the four transaction hashes behind each comparison. Filter by `unit` before aggregating. A call of −1 means down, 0 abstain and 1 up. The same event may occur in both the transaction and block studies.
