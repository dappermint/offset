# Offset in Lean 4

**How long can BTC lag before the direction of ETH/BTC becomes uncertain?**

On [7 December 2025](CASES.md), the ETH update put the ratio up **0.089%**. BTC was 63 seconds behind in publication time. When its matching update reached Base, BTC had risen **0.172%**. The ratio was **down 0.083%** against the original quote.

This project proves exactly when that reversal occurs and how much delay a strict direction can tolerate under a given movement bound. It uses Lean 4.37.1 and its standard library.

## The age limit

Let *e* be ETH's simple return. Suppose the absolute BTC return over a gap of *t* seconds is at most *c + tv*, where *c* ≥ 0 is the initial uncertainty and *v* > 0 is the assumed rate of growth of the bound. For all positive BTC prices in that range, the direction is guaranteed exactly when

$$
t < \frac{|e| - c}{v}.
$$

The endpoint is strict. Once the bound includes ETH's return, BTC can match it exactly and leave the ratio flat. If the right-hand side is non-positive, even a zero-second gap fails the strict test.

In the first example, suppose *c* = 0 and *v* = 0.001% per second. The last admissible whole second is 88. The 63-second gap passes that test, but BTC's 0.172% move exceeded the assumed 0.063% bound. This is why a proof with an explicit assumption matters.

## Run the proof and the examples

With Lean's toolchain manager `elan` installed, start at the root of the standalone Lean repository. In the full Offset checkout, run `cd lean` first. The first build may download the version pinned in [lean-toolchain](lean-toolchain).

```sh
lake build
lake exe replay examples.tsv
```

The [six historical snapshots](CASES.md) in [examples.tsv](examples.tsv) include three reversals. A successful run prints `Checked 6 rows, 3 reversals.` These examples illustrate the classifier. They were selected for contrast and cannot estimate how often reversals occur.

To check your own data, run `lake exe replay PATH`, replacing `PATH` with a headerless TSV file. Each line contains five fields in this order.

| Field | Meaning |
|---|---|
| e₀ | Previous ETH price in integer ticks |
| e₁ | New ETH price |
| b₀ | BTC price still on display |
| b₁ | BTC price matching the new ETH publication second |
| label | 0 for agreement, 1 for reversal, 2 for a flat matched ratio |

Each price must be positive. Keep the tick scale fixed within each feed. A flat ETH update has no direction to check. The program rejects it, an empty file, malformed input or a mismatching label with a nonzero exit status.

## What is proved

The reference is e₀/b₀. The intermediate quote is e₁/b₀. The matched quote is e₁/b₁. [Offset.lean](Offset.lean) compares these as exact rationals and computes with unbounded signed integers.

| Theorem in `Offset` | Statement |
|---|---|
| `reversal_iff_product` | The displayed and matched changes have opposite signs exactly when (e₁ − e₀)(e₁b₀ − e₀b₁) < 0. |
| `matched_tie_iff` | The matched ratio equals the reference exactly when e₁b₀ − e₀b₁ = 0. |
| `reversal_iff_moves` | BTC must move in the same direction as ETH and strictly further in simple return terms, and that condition suffices. |
| `direction_of_bound`, `product_pos_of_bound` | For any rational radius r ≥ 0, a BTC return in [−r, r] and an ETH return strictly outside it imply strict agreement and a positive product. |
| `safe_iff`, `safe_iff_age` | The bound must exclude the ETH return. For a linear bound on simple returns this gives the strict age limit above. |
| `product_pos_of_age` | A BTC move inside that bound before the limit implies a strictly positive integer product. |
| `label_spec` | The classifier used by [Main.lean](Main.lean) returns the three labels above for every non-flat ETH update with positive BTC prices. |

The bounds theorem assumes the BTC range holds. At equality ETH cannot support a strict call. For example, both prices moving from 1,000 to 1,001 produce a flat ratio even though ETH rose. The file checks that boundary and an actual reversal from [10 October 2025 on Base](https://basescan.org/tx/0xeca79ccd61cb8654df14211f1000bc48e815985ca16fa4996beaa1703337f6a2).

The accompanying Pyth study used this executable to check 6,413 matched updates from 221,496 eligible transactions. It found 2,016 reversals in the matched subset. Replaying a file checks the supplied labels. Feed authenticity, time alignment, sampling, the Python implementation and the statistical results remain outside the proof.
