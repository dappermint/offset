# The first unsafe price in either direction

A local derivative can be zero even when a short delay matters. For $F(z)=z(2-z)$ at $z=1$, the derivative is zero. A price multiplier budget of $M=2$ allows half to twice the quoted value. The first upper-side failure is just beyond $z=1+1/\sqrt{2}$. An algorithm using only the derivative would miss this limit.

The optional [reference solver](exact_delay.py) finds the full connected admissible interval for one varying feed. It handles arithmetic market formulas of the kind [Derpetual describes](https://www.derpetual.com/writings/beyond-perps-abstract-futures). It does not require the formula to be monotone. The browser runs independently.

## Try it

Run from the project root with uv. The scripts pin SymPy 1.14.0. They accept decimal constants, the three named feeds, parentheses and the four arithmetic operators. To keep the algebra small the parser limits expressions to 256 characters, 96 tokens, 32 levels and 12 appearances of the varying feed.

```sh
uv run research/exact_delay.py 'ETH / BTC'
uv run research/exact_delay.py 'ETH + 0.003 * BTC' --leg BTC --btc 102858.15 --eth 3474.19 --budget 50 --speed 10 --initial 0
uv run research/test_exact_delay.py
```

The defaults use the [10 October 2025 example](experiment.md) at 21:20:16 UTC. BTC is still at the previous close of 102,858.15 USDT. ETH and SOL are at 3,474.19 and 180.76. The assumed maximum log movement is 10 log bp per second, the initial error is zero and the carried quote may differ from the contemporaneous formula value by 50 log bp. One log bp is 0.0001 in natural log units.

| Formula | Lower age (s) | Upper age (s) | Binding condition |
|---|---:|---:|---|
| ETH / BTC | 4.99999999999 | 5.00000000001 | Both price limits, exact age 5 s |
| ETH + 0.03 × BTC | 10.5996618820 | 10.5996618821 | Upper price limit |
| ETH + 0.003 × BTC | 59.6337172479 | 59.6337172480 | Upper price limit |
| (BTC − 103000) / (BTC − 103000) | 1.37813365611 | 1.37813365612 | Original division undefined at 103000 |

The last case has a supremum but no maximum. Every smaller age passes. At the limiting age the price interval includes the original hole, even though the quotient simplifies to one away from it.

## Exact component for a rational multiplier

Fix every other feed. Write the uncertain feed as $p=xz$ with observed $x>0$ and $z>0$. Build $F(z)=A(z)/B(z)$ over rational coefficients, keeping every division’s right-hand numerator as a forbidden-zero polynomial. Nested holes survive inversion and cancellation. Require a defined positive $q=F(1)$. For rational $M>1$ the admissible band is $q/M\le F(z)\le Mq$.

Starting inside the band at 1, the first obstacle in each direction must be one of two things.

1. A forbidden root excludes the endpoint regardless of multiplicity.
2. An odd-multiplicity root of $MA-qB$ or $A-MqB$ crosses a price limit. Equality itself is allowed. An even contact stays inside locally, unless the original formula is undefined there.

For each polynomial $P$ of degree $n$, consider both $P(r)$ and $r^nP(1/r)$ for $r\ge1$. The solver [isolates their real roots jointly](https://docs.sympy.org/latest/modules/polys/reference.html#sympy.polys.polytools.intervals) with rational endpoints. This orders the encounters even if both sides meet their limits at the same factor. A simultaneous hole takes precedence. If the two first factors are $r_-$ and $r_+$, the connected interval runs from $x/r_-$ to $xr_+$ with endpoint inclusivity as above. Use infinity for a missing bound. In Python, `component(parse("ETH / BTC"), Rational(101, 100))` returns these isolators and the first binding factor.

## From a factor to seconds

Assume $|\ln(p/x)|\le c+va$ at age $a$, with $c\ge0$ and $v>0$. This is an input assumption, not a measured property of the exchange. The limiting age is

$$
a_* = \frac{\ln(\min(r_-,r_+))-c}{v}.
$$

A negative value rules out even a fresh quote. Equality only works at a closed boundary. If both sides are unbounded, every finite age passes. For fixed inputs with $v=0$, test the initial interval once instead.

The CLI targets $M=\exp(\tau)$ for a log budget $\tau$. It brackets that multiplier with rationals, solving twice. A larger multiplier can only expand the component. The lower solution therefore gives a conservative age and the upper one bounds the supremum. Exponential and logarithm inputs round outwards at 60 decimal digits. After each [correctly rounded transcendental operation](https://docs.python.org/3/library/decimal.html#decimal.Decimal.exp), the calculation steps one decimal neighbour outwards. Using the lower end of the lower root isolator and the upper end of the upper isolator preserves the bracket. If it straddles zero, the solver reports the ambiguity. Decimal constants are exact here, so very ill-conditioned formulas may differ from binary floating-point replay.
