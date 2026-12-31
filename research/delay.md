# How old can an input be?

**A market equation determines an error tolerance in price space. A model for price movement turns that tolerance into seconds.** At one observed snapshot a 50 log basis point budget gives a five-second BTC limit for ETH/BTC and nearly a minute for ETH + 0.003 × BTC, assuming the same hypothetical BTC speed. Neither number is a universal timeout.

[Derpetual describes rational market equations](https://www.derpetual.com/writings/beyond-perps-abstract-futures) and [parameters that can depend on their price feeds](https://www.derpetual.com/writings/abstract-markets). Here we study one possible rule for the accuracy of a displayed price. It is independent of Derpetual's implementation, liquidity, funding and liquidation rules.

The general idea of turning a portfolio accuracy requirement into refresh times goes back at least to [Bhide and colleagues (2001)](https://web.cs.umass.edu/publication/docs/2001/UM-CS-2001-031.pdf#page=4). The [prior work and baseline comparison](novelty.md) explains how far that analogy goes.

The [Lean proof for a strict ETH/BTC direction](../lean/README.md#the-age-limit) treats a linear bound on **simple returns**. This broader derivation uses a linear bound on **log returns**. Their numerical rates are not interchangeable.

## 1. Specify what must survive a delay

Let $x_i>0$ be the available observations and $q=F(x)>0$ the price displayed using those observations. Hold this quote fixed. The unknown contemporaneous prices $p_i$ satisfy the assumed bounds

$$
|\log(p_i/x_i)|\le d_i(t)=c_i+v_i(a_i+t).
$$

Here $c_i$ bounds initial log error, $v_i$ is a bound on absolute log displacement per second, $a_i$ is age already accumulated and $t$ is additional elapsed time. All are non-negative. For a fresh input held exact throughout the calculation, set $c_i=v_i=0$. A bound on displacement from the observation suffices. No assumption about differentiability of the price path is required. A jump outside the envelope breaks the premise.

Use age since the price observation, including publication and transport delays. A newly received message may carry an older observation, as illustrated by [Pyth's timestamp semantics](https://docs.pyth.network/pro/faq). The tape in this project measures neither network delay nor publish time.

Write $X(t)$ for the Cartesian product of the intervals $[x_i e^{-d_i(t)},x_i e^{d_i(t)}]$. Every combination in this box is allowed, even when unlikely. Let $G(t)$ mean that at **every** point in $X(t)$ all original divisions are defined, the output is positive and

$$
q e^{-\tau}\le F(p)\le q e^{\tau}.
$$

The log error budget is $\tau$. One log bp is $10^{-4}$, so 50 log bp allow approximately −0.499% to +0.501% around the displayed price. For a directional claim relative to a known benchmark $m>0$, additionally require $(F(p)-m)(q-m)>0$. A flat quote cannot make that strict claim.

If $G(0)$ fails, no delay is admissible. Otherwise the limiting time is

$$
T_* = \sup\{t\ge0:G(t)\}.
$$

The boxes are nested. A point that fails at $t$ remains in every later box, so acceptable ages form an initial interval. This justifies bisection even for nonmonotone formulas. Price equality is allowed. A zero divisor or a tie under the strict direction test excludes the endpoint. A supremum need not be an attained maximum. If the inputs can jump arbitrarily far within any positive time, an equation that can leave the band has no unconditional positive guarantee.

**Total age versus extra time.** Offset starts with $a_i=0$ and displays a total age. With a single ageing feed, deduct its existing age from the limit to get the remaining time at this fixed snapshot. A negative difference means the limit is already exceeded. With several timestamps, put $c_i+v_i a_i$ into the initial term before solving. Recompute when any observed price changes. A flow of new quotes is not a single frozen snapshot.

## 2. Closed forms

### Products and ratios

For $F=C\prod_i p_i^{\alpha_i}$, $C>0$, the worst absolute log error is exactly

$$
W(t)=\sum_i |\alpha_i|d_i(t).
$$

Taking logs gives a linear form over a symmetric box. Choosing each log displacement with the sign of its exponent attains its upper extreme. Combine exponents of the same feed first. Put $b=W(0)$ and $s=\sum_i|\alpha_i|v_i$. For $b\le\tau$ and $s>0$,

$$
T_*=(\tau-b)/s.
$$

When $s=0$ an initially admissible quote stays admissible under this model. To protect direction too, intersect $W(t)\le\tau$ with $W(t)<|\log(q/m)|$. In particular, ETH/BTC with independent delays has the frontier $d_{ETH}+d_{BTC}\le\tau$. Giving both feeds their individual five-second allowance would spend the same error budget twice. With zero initial errors and 10 log bp/s each, the allowable ages sum to at most five seconds.

### Positive baskets

For $F=\sum_i k_i p_i$, $k_i\ge0$, use the observed weights $w_i=k_i x_i/q$. A positive constant can be a term with zero movement. The minimum and maximum price ratios are $R_-=\sum_i w_i e^{-d_i}$ and $R_+=\sum_i w_i e^{d_i}$. Cauchy–Schwarz gives $R_-R_+\ge(\sum w_i)^2=1$. The upper endpoint therefore controls absolute log error. Find the largest time for which $R_+(t)\le e^\tau$.

With one moving component of weight $w>0$, initially fresh and with $v>0$,

$$
T_* = \frac{\log\big(1+(e^\tau-1)/w\big)-c}{v}.
$$

A negative numerator means that even time zero fails. A zero weight removes the dependence. The linear approximation $\tau/(wv)$ can be optimistic. At the lighter basket below it gives 61.29 s, beyond the actual 59.63 s limit.

### Spreads

For $F=A-kB>0$ with $k>0$, vary only $B$. Put $w=kB/(A-kB)>0$ at the observation. The worst side is the falling price at the upper input endpoint. It loses $w(e^d-1)$ of the quote, greater than the gain $w(1-e^{-d})$ on the other side. The permitted loss $1-e^{-\tau}$ is also smaller than the permitted gain. Thus

$$
d\le\log\big(1+(1-e^{-\tau})/w\big).
$$

As the spread approaches zero the permissible displacement approaches zero, even if both assets are liquid. For a reciprocal spread the absolute log error is identical wherever the spread remains positive.

## 3. A reproducible snapshot

At 21:20:16 UTC on 10 October 2025, use ETH = 3,474.19 and the one-second-old BTC = 102,858.15 USDT. The [source manifest](../data/sources.json) pins the input candles. Set $\tau=0.005$, $c=0$ and $v=0.001$ per second for BTC alone. These are illustrative inputs.

| Formula | BTC share of basket | Limiting BTC age |
|---|---:|---:|
| ETH / BTC | — | 5.000000 s |
| ETH + 0.03 × BTC | 47.0393% | 10.599662 s |
| ETH + 0.003 × BTC | 8.1574% | 59.633717 s |

All three use the same observation. Now reveal the withheld BTC price of 106,174.99. Its move was **317.38 log bp** in a second, well beyond the assumed 10. The model would admit the ratio, but the price error exceeded the budget. The [four-day replay](delay_study.md) separates breaches of the assumed input model from failures of the displayed price. These comparisons are stress tests, not estimates of production failure probabilities.

## 4. Solving an arbitrary expression

**One variable.** The [independent polynomial solver](exact_delay.md) finds the first exit of the original rational expression in each direction. It isolates roots for price thresholds and all original divisors. It handles touches, cancelled factors and disconnected admissible regions. For example, $(B-103000)/(B-103000)$ first becomes undefined after about 1.378134 s at this snapshot. Every smaller age passes. Simplifying it to one would lose that boundary.

**Several variables.** The [Rust engine](../src/delay.rs) works with the parsed binary64 inputs as exact real constants. It constructs an outward box for proofs and an inward box for finding counterexamples. Exponentials use [bounded Taylor arithmetic](../src/exp_bound.rs). The carried price, reference and candidate market values use interval enclosures. The acceptance band is rounded inwards when proving containment and outwards when proving a violation.

When normal interval arithmetic is too loose, the engine tests whether the unreduced numerator and denominator are multi-affine in the varying feeds. Provided all divisions are valid over the box, their ratio has extrema at corners by the [corner argument](maths.md). Other expressions use bounded subdivision. A signed change in an original divisor between two admissible endpoints proves a domain failure somewhere on the joining segment. Sampling alone can disprove a bound, never prove one.

The browser searches up to 300 seconds. The lower endpoint passed for all admissible inputs. An upper endpoint requires a counterexample. If the two differ by about a microsecond or less, the main display rounds an estimate. Otherwise it gives a lower bound or reports unresolved. Open **Assumptions and numerical bounds** for the bracket. The time precision describes the numerical solve, not the one-second observations. The browser controls use the same initial error and speed for each selected feed. The Rust API accepts separate per-feed values.

## 5. What to measure next

The assumption requiring evidence is $d_i(t)$. Record source observation, publication and arrival times along with prices. Fit movement envelopes on an earlier period and freeze them before evaluation. Compare a fixed timeout and the formula rule at matched admission rates, including periods of rapid movement. Report budget misses, rejected quotes and [input breaches conditional on giving an answer](coverage.md). A sample quantile is a probabilistic assumption. It cannot establish a hard speed bound. For multiple feeds, measure joint coverage rather than assuming independent errors.
