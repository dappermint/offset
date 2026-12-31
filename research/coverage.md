# Does the bound hold when the market shows a direction?

On 10 October 2025, a ±0.1% interval around the last BTC price missed the next close **1.18%** of the time. Among seconds when the [direction test](maths.md) gave a definite answer about ETH/BTC, that figure was **31.53%**. The assumption failed 26.7 times as often in the very seconds when someone might rely on it.

## A decision before seeing BTC

For each of the 86,399 transitions in a UTC day, start with the last matched ETH and BTC closes $E_0,B_0$. Reveal the new ETH close $E_1$ and temporarily withhold $B_1$. With a fixed fractional radius $0 \le r < 1$, assume BTC lies between $B_0(1-r)$ and $B_0(1+r)$.

The smallest possible new ratio exceeds $E_0/B_0$ exactly when $E_1>E_0(1+r)$. Call a rise then. Call a fall when $E_1<E_0(1-r)$. Otherwise abstain, including equality. This is simply a threshold on the size of the observed ETH move. The hidden BTC price plays no part in the decision.

Now reveal BTC. Check its containment independently and score the call against the sign of $E_1B_0-E_0B_1$. Reset both inputs before the next second. A call is guaranteed correct **only under the assumed bound**. All calls inside their bounds passed this check across the five fixed radii and four days.

## Every second counts

“Outside” counts all BTC breaches. “Exposed” counts calls during breaches. The comparison rows pool 3, 11 and 17 October 2025. Each of the three widest intervals gave identical comparison counts.

| Session | Radius | Outside | Calls | Exposed | Correct | Wrong | Abstained |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10 Oct | 0% | 53,285 | 59,195 | 40,413 | 52,426 | 6,769 | 27,204 |
| 10 Oct | 0.1% | 1,020 | 1,890 | 596 | 1,748 | 142 | 84,509 |
| 10 Oct | 0.5% | 49 | 137 | 6 | 135 | 2 | 86,262 |
| 10 Oct | 1% | 4 | 23 | 0 | 23 | 0 | 86,376 |
| 10 Oct | 4% | 0 | 0 | 0 | 0 | 0 | 86,399 |
| Comparison | 0% | 155,427 | 179,930 | 116,832 | 159,734 | 20,196 | 79,267 |
| Comparison | 0.1% | 18 | 185 | 4 | 182 | 3 | 259,012 |
| Comparison | 0.5%, 1%, 4% each | 0 | 0 | 0 | 0 | 0 | 259,197 |

The matched ratio was unchanged in 14,332 stress transitions and 40,672 comparison transitions. Every rule abstained on these. At 0.1% on 10 October, all 1,294 calls inside the bound were right. Of the 596 exposed calls, 142 were wrong. Across all calls that gives 92.49% accuracy, yet only 2.02% of all transitions received a correct direction. Accuracy is undefined for zero calls.

A useful follow-up would calibrate the BTC bound against the size of the **observed ETH move** on earlier days, freeze the rule, then compare breaches among calls at equal call rates on unseen days. This selected stress session and three comparisons cannot establish live oracle behaviour.

The [follow-up study](oracle_selection.md) replays actual Pyth update order on Base, scores later BTC updates carrying the same publication second and checks the result on a separate week.

## Reproduce

Run [the data preparation](../tools/data.py) then [the check](coverage.py) from the repository root. It verifies [pinned Binance spot data](../data/sources.json), uses integer comparisons and checks exact boundary cases. Optional `--large` restricts scoring to realised ratio moves of at least 0.5% for comparison with [the delay study](experiment.md). The table above uses no such filter.

```sh
python3 tools/data.py
python3 research/coverage.py
```
