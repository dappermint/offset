# When can a late feed still tell us which way a market moved?

If BTC misses an update, the same price data can establish that one basket rose while leaving the direction of ETH/BTC undecidable. The difference comes from the formula. A single time limit on BTC treats both markets alike.

Derpetual [defines market prices as rational functions of feeds](https://www.derpetual.com/writings/beyond-perps-abstract-futures) and [proposes adapting market parameters to the underlying oracles](https://www.derpetual.com/writings/abstract-markets). Here is one possible extension. Give each quote an interval of plausible values, then test the **direction** and **precision** separately. These are conditional mathematical tests. Derpetual's public descriptions do not establish which checks its implementation uses.

## Why the direction reverses

Let $A_0,B_0>0$ be the last matched prices. The next prices are $A_1=A_0(1+a)$ and $B_1=B_0(1+b)$, both positive. Suppose only $A_1$ arrives. Compare each quote with the same previous market value.

* For $A/B$, the matched return is $(a-b)/(1+b)$ and carrying $B_0$ gives $a$. The signs strictly disagree exactly when $a(a-b)<0$. Both assets must move the same way and B must move further in percentage terms.
* For $A+kB$ with $k>0$, the two changes in price units are $A_0a+kB_0b$ and $A_0a$. A reversal requires opposite moves and $kB_0|b|>A_0|a|$, with $a\ne0$.

The [replay study](experiment.md) tests both delay directions. A reversal depends on which input arrived and how the formula uses it. A zero change is a separate outcome.

## A decision before the missing update arrives

Assume the possible current inputs form a box around the latest observations $x_i>0$, with $|\log(p_i/x_i)|\le d_i$. A feed age only becomes a price bound under an additional assumption. For example, a bound $v_i$ on absolute log movement per second and an initial log error bound $c_i$ give $d_i=c_i+v_i\,\mathrm{age}_i$. A jump can invalidate the assumption. An empirical quantile gives a scenario with exceptions.

Suppose all defined prices $F(p)$ lie in $[L,U]$ and every division is valid throughout the box. Relative to a known previous value $m$, report a strict rise only if $L>m$ and a strict fall only if $U<m$. Otherwise withhold the direction. An uncertain previous value needs its own interval and strict separation of the two intervals.

For $0<L\le U$, a proposed price $q>0$ meets log error budget $\tau$ throughout this interval exactly when

$$
\max\left(\left|\log(q/L)\right|,\left|\log(q/U)\right|\right)\le\tau.
$$

The maximum is at an endpoint because absolute distance on the log line increases away from the quote. The midpoint on that line minimises the maximum, giving $q_*=\sqrt{LU}$ and error $\tfrac12\log(U/L)$. If the endpoints are attainable and this error exceeds the budget, **no single quote can meet it**. With a loose enclosure, failure only means the test is inconclusive. The midpoint is a benchmark for uncertainty, with no assumption about which outcome is most likely.

## One missed second, three answers

At 21:20:16 UTC on 10 October 2025, the [ETH](https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1s/ETHUSDT-1s-2025-10-10.zip) and [BTC](https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1s/BTCUSDT-1s-2025-10-10.zip) one-second Binance spot candles closed at 3,474.19 and 106,174.99 USDT. The preceding closes were 3,450.11 and 102,858.15. Times label candle starts.

Hide the new BTC close. In Offset, set the assumed error to 4%, so $B_1\in [0.96B_0,1.04B_0]$. This illustrative range was chosen after seeing the data. Each expression is monotone in BTC, so substitution of the two endpoints gives the exact range. The last two columns measure worst absolute log errors multiplied by 10,000. Carrying uses the old BTC value and the current ETH value. The minimax column uses the geometric mean of the price endpoints, as shown in the app.

| Market | Possible simple return | Direction | Carry | Minimax |
|---|---:|---|---:|---:|
| ETH / BTC | −3.175% to +4.894% | Uncertain | 408.22 | 400.21 |
| ETH + 0.03 × BTC | −1.520% to +2.257% | Uncertain | 189.95 | 188.18 |
| ETH + 0.003 × BTC | +0.312% to +0.969% | Up | 32.68 | 32.63 |

With $\tau=0.005$, only the smaller BTC allocation passes both tests. For the ratio, even the best single quote needs $\tau\approx0.04002$. Revealing BTC gives a matched ratio change of −2.448%, against +0.698% with BTC held back. The [coverage study](coverage.md) measures how often the assumed range fails on the seconds when the test actually gives an answer.

## Computing bounds for other formulas

**Sensitivity.** For a positive differentiable price without poles on the box, put $K_i=\sup_p |p_i\,\partial_i F(p)/F(p)|$. Integrate $\log F$ along the straight segment from $\log x$ to $\log p$ in log coordinates. The chain rule and triangle inequality give

$$
|\log F(p)-\log F(x)|\le\sum_i K_i d_i.
$$

For a ratio both coefficients are one. For a positive basket each local coefficient is that asset's share of the basket. A derivative at the observed point alone cannot certify a finite move. Near a zero of $F$, use absolute error in price units. If a divisor can vanish, first resolve the domain.

**General expressions.** Evaluate each operation on intervals with outward rounding, as in [Tucker's discussion of interval extensions, §5.4](https://pi.math.cornell.edu/~warwick/tmp/interval.pdf#page=41). Treat a divisor interval containing zero as unresolved. Repeated inputs can make a bound loose. For $x\in[1,2]$, evaluating $x-x$ this way gives $[-1,1]$ although the value is always zero.

**An exact shortcut.** [Garulli, Prattichizzo and Vicino (1998), Theorem 1](https://doi.org/10.1109/CDC.1998.758621) use the same corner result for time to contact in computer vision. Here is the argument for market prices. Suppose $F=P/Q$ and both polynomials are multi-affine, meaning affine in each uncertain input separately. Check all original intermediate divisions, even if terms cancel. If $Q$ has one strict sign at all corners, extrema occur at corners. To see why, [interpolation one coordinate at a time](https://calinbelta.com/wp-content/uploads/2023/12/reachability-analysis-of-multi-affine-systems-journal.pdf#page=9) expresses both polynomials with the same nonnegative corner weights $w_v$ summing to one. Then

$$
F(p)=\sum_v \frac{w_v Q(v)}{Q(p)} F(v).
$$

The new weights are nonnegative and sum to one. This handles repeated feeds such as $A/(A+B)$ with at most eight corners for three inputs. General rational functions can have interior extrema, as $x(2-x)$ on $[0,2]$ illustrates.

The [maximum age calculation](delay.md) now uses this shortcut where the expression qualifies. A separate [single-input calculation](exact_delay.md) also covers interior extrema.

## What would settle the practical question?

[Hayashi and Yoshida](https://www.ism.ac.jp/editsec/aism/pdf/060_2_0367.pdf) study covariance from asynchronous observations. [Deng and colleagues](https://arxiv.org/abs/2401.06044) analyse how oracle deviations affect smart contract constraints. The narrower question here is whether a formula can support a directional claim at a particular instant.

Record feed observation, publication and local arrival times separately. [Pyth's timestamp semantics](https://docs.pyth.network/pro/faq) illustrate how a fresh message can contain an older value. Matched exchange candles cannot measure those delays.

Freeze the envelopes and an age-only baseline on a training period. At equal fractions of updates displaying a direction, does the formula rule lower the fraction of wrong signs on unseen days? Report ties, abstentions, envelope breaches and results by formula, including volatile days. A failure to improve on the age rule would count against the extra complexity.
