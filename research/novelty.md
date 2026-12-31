# What does Offset add?

**The refresh principle and the mathematical tools have clear precedents.** The strongest candidate contribution is an implementation that takes a market formula as written and reports how old its inputs can get before a price, a direction or a division becomes invalid. The strongest empirical result so far is a limitation. On the four replay days a much simpler rule admitted more quotes, including exactly the same set of over-budget quotes.

[Derpetual describes rational market equations](https://www.derpetual.com/writings/beyond-perps-abstract-futures) and [parameters that adapt to the underlying oracles](https://www.derpetual.com/writings/abstract-markets). Those descriptions leave the specific checks open. We have no evidence about their internal implementation.

## Which claims survive a literature check?

| Possible claim | Closest precedent | Assessment |
|---|---|---|
| Use the value of each asset in a portfolio to decide how often to refresh it | [Bhide, Ramamritham & Shenoy (2001), §§2–3](https://web.cs.umass.edu/publication/docs/2001/UM-CS-2001-031.pdf#page=4) allocate tolerances using portfolio weights. [Bhide, Ramamritham & Agrawal (2007), eqs. 1–4](https://www.cse.iitb.ac.in/~krithi/papers/icdcs07-bhide.pdf#page=2) divide an allocated error by an estimated rate of change. | Established. Offset assumes a hard log displacement bound to obtain a conditional worst case. The older refresh policy uses an estimated rate. |
| Infer input tolerances from a nonlinear financial expression | [Shah & Ramamritham (2007)](https://www.cse.iitb.ac.in/~shetals/techrep.pdf) derive state-dependent bounds for polynomial queries. [AutoMon (2022), §§2–3](https://www.cs.toronto.edu/~mgabel/papers/SIGMOD2022_AutoMon_camera.pdf#page=2) derives monitoring constraints from a multivariate function and an output tolerance. | Established for nonlinear functions of several changing inputs. Offset asks for elapsed time along a specified uncertainty model. |
| Grow an uncertainty set until a constraint fails | [Kopetz, §2](https://ptolemy.berkeley.edu/projects/embedded/research/hsc/class.F02/ee249/publications/TTmodelofComp.pdf#page=3) relates age and maximum rate of change to error. [Ben-Haim (2005)](https://info-gap.technion.ac.il/files/2016/09/GPB.pdf#page=18) maximises the horizon of uncertainty satisfying a target. | A standard robustness question. See the distance interpretation below. |
| Get exact extremes for ratios of multi-affine functions by testing corners | [Garulli, Prattichizzo & Vicino (1998), Theorem 1, eqs. 29–33](https://doi.org/10.1109/CDC.1998.758621) use this result for time to contact in computer vision. | Established. Our [short proof](maths.md) requires a denominator of one strict sign and separately checks the original divisions. |
| Use interval subdivision and polynomial roots to certify limits | [Jaulin & Walter (1993), §5](https://webperso.ensta.fr/jaulin/paper_automatica93.pdf#page=8) classify boxes by interval analysis. [SymPy's inequality routines](https://github.com/sympy/sympy/blob/1.14.0/sympy/solvers/inequalities.py#L52-L169) track signs across roots and exclude denominator zeros. | Established techniques. Preserving every original division before simplifying and reporting an open or closed age boundary are useful implementation choices. |
| Maximise tolerable oracle error in DeFi | [Deng et al., OVer (2024), §4.4, eq. 5](https://arxiv.org/pdf/2401.06044#page=7) maximise the deviation a contract constraint tolerates. [Amini & Feinstein (2026 preprint), §3.2](https://arxiv.org/pdf/2609.33799#page=21) study discrete updates and discuss age-dependent oracle sensitivity. | Close precedents. The constraint here concerns a frozen formula quote, with an optional strict direction test. |
| Propagate feed uncertainty or age through a basket | [Pyth's SDK](https://github.com/pyth-network/pyth-sdk-rs/blob/31b6c515193288e60d1855c64566cc5a6e71c282/pyth-sdk/src/price.rs#L351-L527) carries confidence and timestamps. Reserve [widens fallback price intervals with time](https://github.com/reserve-protocol/protocol/blob/96f16b4a5783e525977f0b7d545c7c07e624c691/contracts/plugins/assets/Asset.sol#L114-L165) and [aggregates low and high prices](https://github.com/reserve-protocol/protocol/blob/96f16b4a5783e525977f0b7d545c7c07e624c691/contracts/p1/BasketHandler.sol#L380-L428). | Already in public code. A confidence interval and a deterministic displacement bound have different meanings. |

**What about the actual formulas?** Taking logs makes a monomial linear, so its worst error is the sum of the absolute coefficients times the input radii. For the positive basket and single-leg spread, monotonicity locates both extremes and one scalar inequality gives the [age formula](delay.md#2-closed-forms). Likewise the minimax quote is the midpoint in log space. The search did not turn up every expression in identical notation. These are short deductions from standard facts and weak grounds for a new theorem.

**Why the time limit is familiar.** Start all feeds fresh with zero initial error and positive speeds $v_i$. Write $u_i=\log(p_i/x_i)/v_i$. Let $D$ contain the points $u$ where the original formula is undefined, fails the price test or fails a required direction test. For a valid initial quote,

$$
T_*=\inf_{u\in D}\|u\|_\infty.
$$

At age $t$ the allowed points are exactly the closed box $\|u\|_\infty\le t$. Its first possible failure gives the distance above, with infinity for an empty failure set. Using every equality as a failure would get tangencies wrong. A price may touch the allowed edge and turn back. A division by zero always fails.

## How much does the exact basket calculation buy?

The [original comparison](delay_study.md) used a fixed five-second expiry. A stronger baseline uses the local sensitivity of the quote to BTC. This is our comparison rule, independent of the refresh algorithms cited above.

For $E+kB$ let $w=kB/(E+kB)$ be BTC's observed share, $d=0.001a$ its assumed log displacement after $a$ seconds and $\tau=0.005$ the quote budget. Both rules decide before seeing current BTC.

| Rule | Admit when |
|---|---|
| Local elasticity | $wd\le\tau$ |
| [Exact basket bound](delay.md) | $w(e^d-1)\le e^\tau-1$ |

**At a fixed positive age both rank quotes in exactly the same order by BTC weight.** At matched counts with the same tie handling, they select the same quotes. The exact cutoff $(e^\tau-1)/(e^d-1)$ can even be tabulated once per age. This ranking argument need not hold when pooling different ages. For ETH/BTC both tests reduce to $d\le\tau$.

For baskets, convexity gives $e^{wd}\le 1+w(e^d-1)$, so exact admissions are a subset of linear admissions. At 60 seconds, the exact cutoff is 8.1061% and the linear cutoff is 8.3333%. At the [example snapshot](delay.md#3-a-reproducible-snapshot), hold the observed 8.1574% weight fixed. An allowed upward BTC move of 0.06 log units would give **50.316 log bp** of error against a linear estimate of **48.944**. This is a constructed price movement within the model.

### What actually happened on the tapes

The [paired replay](novelty_check.py) checks each decision against the same matched close. It reproduces all 96 rows of exact admission and miss counts in the [original CSV](delay_results.csv). Only four rows have different admissions.

| UTC date in 2025 | Market | BTC age | Extra quotes admitted by the linear rule | Extra errors above 50 log bp |
|---|---|---:|---:|---:|
| 10 Oct | ETH + 0.03 × BTC | 11 s | 6,213 | 0 |
| 10 Oct | ETH + 0.003 × BTC | 60 s | 5,282 | 0 |
| 11 Oct | ETH + 0.003 × BTC | 60 s | 46,377 | 0 |
| 17 Oct | ETH + 0.03 × BTC | 11 s | 26,609 | 0 |
| **Total** | | | **84,481** | **0** |

The exact rule admitted 4,869,487 cases. The linear rule admitted 4,953,968. **Both admitted the same 473 over-budget quotes**, all during breaches of the assumed BTC bound. Both rejected the 51.516 log bp example highlighted in the earlier study. The extra conservatism bought no observed reduction in misses here. The constructed example explains why replacing the bound with a derivative would still lose the mathematical guarantee.

The 8,288,640 simulations reuse 345,360 timestamps across three formulas and eight ages on four selected Binance spot days. Ages are synthetic, windows overlap and this baseline was added after seeing the initial results. No live oracle failure probability follows from these counts.

```sh
python3 tools/data.py
python3 research/delay_study.py --check
python3 research/novelty_check.py
```

## What remains worth testing?

The candidate contribution is the combination of a [formula evaluator](../src/delay.rs) that preserves original division constraints, separate price and strict direction tests, and an [independent single-feed price solver](exact_delay.md) for checking age boundaries. The browser can report an unresolved interval. The single-feed solver covers price and domain only. We found no single public source in this search with the full combination. Priority remains open.

The more promising question is **whether the movement assumption fails more often when a formula gives a definite direction**. In the separate [direction experiment](coverage.md), the ±0.1% BTC interval failed on 1,020 of 86,399 stress-day transitions (1.18%) and on 596 of the 1,890 definite ETH/BTC calls (31.53%). Of those 596 calls, 142 had the wrong sign. For that ratio the direction test already selects large ETH moves. Measuring errors conditional on answering is established [selective prediction practice](https://proceedings.mlr.press/v97/geifman19a/geifman19a.pdf#page=2).

Record observation, publication and arrival times separately. Freeze the assumptions and policies on earlier days. On unseen days, compare fixed expiry, local sensitivity and the full calculation at matched admission rates. Include spreads, non-monotone formulas and asynchronous legs where the weight-ranking argument no longer settles the comparison. Count price misses, wrong signs, input breaches and unresolved cases separately. A persistent reduction in errors at equal coverage would justify a stronger application claim.

The [Pyth follow-up](oracle_selection.md) now tests the selection effect using observed transaction order and a separate week. Client receipt and individual source observation times remain unknown.

**Scope.** This targeted search covered real-time data freshness, bounded-error streaming queries, robustness margins, interval methods, DeFi oracle research, public protocol code and Derpetual's published design. It does not establish priority for any particular closed form or rule out unpublished implementations.
