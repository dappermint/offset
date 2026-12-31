# Offset

An offline lab for finding out how a market formula behaves when a price arrives late. Edit a formula, replay a day, then open a second where the direction changed. A single HTML file contains the Rust engine compiled to WebAssembly, the interface and four days of compressed one-second price data. No exchange connection, wallet, server, telemetry or external scripts.

The idea comes from [Derpetual’s description of abstract futures](https://www.derpetual.com/writings/beyond-perps-abstract-futures). This is independent work. We simulate faults in [Binance spot candles](https://github.com/binance/binance-public-data#klines). The results do not measure Derpetual’s oracle latency, implementation, safeguards, fills, liquidations or returns.

## Maximum oracle age

Choose **Late update** or **Freeze**. Under **Maximum oracle age**, enter a price error budget, an assumed movement cap per second and an initial uncertainty. One log basis point is 0.0001 in natural log units. Switch between the selected input and all feeds, or require the sign of the move to survive as well. The estimate is a total age at that snapshot. The controls are saved with the case.

With the example assumptions, the displayed ETH/BTC price tolerates five seconds of BTC age or 2.5 seconds if both components can age together. At the opening example the observed BTC move broke the assumed cap in just one second. No displayed age is a recommended live timeout.

- [Derivation and worked examples](research/delay.md) cover ratios, positive baskets, spreads, directional claims and joint limits.
- [Independent single-feed solver](research/exact_delay.md) isolates the first price or domain failure. Its optional Python scripts use uv and SymPy.
- [Delay study](research/delay_study.md) tests the assumed cap against 8,288,640 simulated cases. [Download the counts](research/delay_results.csv).

## A 30-second demonstration

1. Open `dist/offset.html` in a modern browser. The file can be opened directly from disk. If you have only the source, build it first.
2. Start at 21:20:16 UTC, 10 October 2025. ETH and BTC both rose. BTC rose faster. Updating ETH first would show **+0.70%** for ETH/BTC. With both closes updated the change was **−2.45%**.
3. Under **Can we trust the direction?** change the assumed feed error from 0.1% to 4%. The ratio can move either way, while `ETH + 0.003 * BTC` rises for every BTC price in that same interval. Click its formula in the comparison to inspect it.
4. Use **Save case** for a self-contained copy that opens at the current second. **Export CSV** writes every trial for the selected feed, including invalid prices. Neither sends anything.

## Research

- [Predicting direction reversals directly](research/reversal.md) tests eight unused weeks on Base. The direct model improved probability accuracy all eight weeks. At 5% coverage it made three mistakes in 320 matched calls, against seven and eight for two range models. [Full results](research/reversal_results.csv) and [offline replay](research/reversal.md#reproduce).
- [Does the latest ETH move improve the BTC range?](research/conditional.md) tests four new weeks on Base. Forecast loss fell 12.6%, with no consistent improvement in direction at equal call rates. [Results](research/conditional_results.csv) and [offline replay](research/conditional.md#reproduce).
- [Real oracle timestamps and selection](research/oracle_selection.md) tests the direction rule on 119,065 Pyth updates on Base. In a separate week the BTC range failed in 8 of 79 calls and 37 of 1,573 matched cases overall. [Daily counts](research/oracle_results.csv) and [reproduction steps](research/oracle_selection.md#reproduce) are included. The browser continues to use simulated delays on Binance data.
- [What does Offset add?](research/novelty.md) compares the derivation with earlier research and protocol code. A simple BTC weight rule admitted 84,481 more quotes with the same 473 misses in the replay.
- [Reversals and controls](research/experiment.md) shows why switching the late input reversed 54 different ETH/BTC moves instead of 10. It tests ratios and a basket over the same timestamps, and measures the cost of simply freezing both inputs.
- [When the assumed bound fails](research/coverage.md) finds a 1.18% breach rate across all seconds and 31.53% among calls for a ±0.1% BTC interval on the stress day. A breach need not give the wrong sign. The study reports both.
- [Mathematical argument](research/maths.md) derives sign conditions, a minimax quote under absolute log error and a corner test for ratios of multi-affine polynomials. It proposes a test using actual observation and arrival times.
- [Dependency scanner](examples/README.md) checks a watchlist or 100,000 synthetic baskets. Textual dependency and material price error are different quantities.
- [Input manifest](data/sources.json) · [Independent counts and error measurements](research/results.csv)

## How the engine interprets a formula

The three inputs are BTC, ETH and SOL, all priced in USDT. Write numbers, parentheses, unary signs and `+ - * /` with ordinary precedence. The parser accepts up to 256 bytes and a recursion depth of 32. Each occurrence of a feed uses the same price. No user expression is executed as code.

One day has 86,400 one-second candles, named by their opening UTC times. A late update substitutes a single price from the chosen number of seconds earlier. A bad tick scales one price at the current second. Both are independent trials from the previous matched quote. For a freeze, the selected input stays fixed at its last pre-outage value and the reference quote stays at that second too. The freeze ends at the requested duration or midnight. A time outside the tape is never filled from a future observation.

A flip requires opposite, non-zero changes and a matched absolute move reaching the filter. The gap is in percentage points. Undefined, non-positive or unrepresentable prices cannot support percentage comparisons and are flagged separately. The formula engine uses binary64, with a 10⁻¹² percentage point allowance at filter boundaries. The separate Python studies use exact integer comparisons. Extreme cancellation can still make arbitrary floating-point expressions unreliable.

The bounds hold other feeds fixed and vary one observed price by a user-supplied percentage. They enclose the result of the expression over that input interval using outward rounding. A divisor interval touching zero makes the bound unresolved. Repeated variables can overstate uncertainty. Elasticities come from forward-mode differentiation at the simulated input and describe infinitesimal changes only. The age solver also proves some bounds via the multi-affine corner test and interval subdivision. Its log movement model is separate from the symmetric percentage range used in the single-tick direction panel.

## Build

Python 3.10+ and stable Rust 1.86+ with the WebAssembly target are sufficient. From a fresh checkout with rustup installed, run

```sh
rustup target add wasm32-unknown-unknown
python3 tools/data.py
python3 tools/build.py
```

The first data run downloads twelve public daily archives and checksums. The script verifies each source hash, every timestamp, exact cent precision and every reconstructed tape hash against the manifest. Raw archives stay in `.cache/`. The builder fetches missing tapes via the same script, verifies the tape hashes again and writes `dist/offset.html`. Later builds work offline with cached inputs. No npm packages are needed to build the app.

## Reproduce and test

```sh
cargo test --all-targets
python3 research/replay.py --check
python3 research/coverage.py
python3 research/delay_study.py --check
python3 research/novelty_check.py
cargo run --release --example exposure
```

The optional independent reference calculation runs with uv.

```sh
uv run research/exact_delay.py 'ETH + 0.003 * BTC'
uv run research/test_exact_delay.py
```

The integration test cross-checks 96 combinations of date, formula, delayed leg and threshold against independent integer calculations. The optional browser test uses Node 20+ and Playwright to run the built file with the network disabled.

```sh
npm ci
npx playwright install chromium --only-shell
npm test
```
