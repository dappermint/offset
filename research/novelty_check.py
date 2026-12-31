"""Compare exact BTC age limits with local elasticity on the delay study tapes."""
import csv

from delay_study import AGES, BUDGET, HERE, LIMIT, MARKETS, basket_admits, exceeds, growth, tapes


def compare(rows, age, weight):
    """Return exact admissions, admitted misses, extra linear admissions and their misses."""
    g = growth(age)
    admitted = misses = extra = extra_misses = 0
    for t in range(max(AGES), len(rows)):
        old = rows[t - age][0]
        eth = 1000 * rows[t][1]
        if weight:
            exposure = weight * old
            quote = eth + exposure
            exact = basket_admits(exposure, quote, g)
            linear = age * exposure <= BUDGET * quote
        else:
            # ETH/BTC has unit absolute log elasticity everywhere.
            exact = linear = age <= BUDGET
        if exact and not linear:
            raise ArithmeticError("Exact admission outside the linear set")
        if not linear:
            continue
        fresh = rows[t][0]
        miss = (exceeds(eth + weight * fresh, quote, LIMIT) if weight
                else exceeds(fresh, old, LIMIT))
        if exact:
            admitted += 1
            misses += miss
        else:
            extra += 1
            extra_misses += miss
    return admitted, misses, extra, extra_misses


def main():
    with (HERE / "delay_results.csv").open() as source:
        expected = {(r["date"], r["formula"], int(r["age_s"])): r for r in csv.DictReader(source)}
    trials = admitted = misses = extra = extra_misses = 0
    for day, rows in tapes():
        for age in AGES:
            for name, weight in MARKETS.items():
                key = day, name, age
                n, m, added, failed = compare(rows, age, weight)
                row = expected.pop(key)
                count = len(rows) - max(AGES)
                if (count, n, m) != tuple(int(row[k]) for k in ("trials", "admitted", "admitted_misses")):
                    raise ArithmeticError(f"Delay study mismatch at {key}")
                if added:
                    print(f"{day}  {name}  {age}s  {n:,} exact  {added:,} extra  {failed:,} extra misses")
                trials += count
                admitted += n
                misses += m
                extra += added
                extra_misses += failed
    if expected:
        raise ValueError("Unmatched delay study rows")
    print(f"{trials:,} trials. Exact admitted {admitted:,} with {misses:,} misses.")
    print(f"Linear admitted {admitted + extra:,} with {misses + extra_misses:,} misses.")
    print(f"Linear alone admitted {extra:,} with {extra_misses:,} misses.")


if __name__ == "__main__":
    main()
