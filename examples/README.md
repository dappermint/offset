# Which markets need attention?

Run from the repository root after `python3 tools/data.py`.

```sh
cargo run --release --example exposure
cargo run --release --example exposure -- ETH 25
cargo test --example exposure
```

The default run tests 100,000 **synthetic** baskets. Of 66,667 that mention BTC, 56,538 differ by at least 50 basis points (0.5%) when we reuse the previous BTC close. The other 10,129 have too little BTC exposure to cross that threshold in this event.

Each basket combines two of `BTC/100000`, `ETH/3500` and `SOL/180` with positive weights summing to one. The generator cycles through the three pairs, increasing the first weight by 1/33,335 each round. Counts depend on that choice of weights. They say nothing about the composition of Derpetual’s markets.

## Test a watchlist

```sh
printf '%s\n' 'ETH / BTC' 'ETH / SOL' 'BTC / BTC' 'ETH + 0.0001 * BTC' > watchlist.txt
cargo run --release --example exposure -- BTC 50 watchlist.txt
```

Use one formula per line. Blank lines and lines starting with `#` are ignored. The command numbers formulas from 1 and reports every hit. Here only `ETH / BTC` crosses the threshold, at 322.47 bp. The BTC terms in `BTC / BTC` cancel.

## What the number measures

At 21:20:16 UTC on 10 October 2025, replace one [Binance spot close](https://github.com/binance/binance-public-data#klines) with its value from the preceding one-second candle. Hold the other two inputs current. The candle time labels the start of the second. The missed update is simulated.

For each formula that references the selected feed, compare the two prices at the **same** instant using `10,000 × |stale − matched| / |matched|`. This differs from comparing two returns relative to the previous second. Negative prices use the absolute reference magnitude. Zero reference prices, singularities and non-finite errors are flagged separately. Tiny reference prices can amplify the relative measure.

The CLI parses each formula once and builds a list of formula IDs per feed. An event only evaluates IDs on the affected list. The initial indexing work still scales with the size of the whole watchlist.
