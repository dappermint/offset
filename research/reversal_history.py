"""Exploratory breakdown of earlier ETH movement during the stale BTC interval."""
import argparse
import csv
import io
from bisect import bisect_right
from collections import Counter, defaultdict

from reversal import HERE, events_by_day, rows
from btc_reversal_data import prices
from pyth_reversal_data import DAYS, verified_csv

PATH = HERE / "reversal_history.csv"


def breakdown():
    by_week = defaultdict(Counter)
    strata = defaultdict(Counter)
    for i, (day, (d, events), (s, tape)) in enumerate(zip(
            DAYS, events_by_day(verified_csv()), prices(), strict=True)):
        if not day == d == s:
            raise ValueError("Mismatched dates")
        week = list(DAYS)[i - i % 7]
        for row in rows(day, events, tape=tape):
            earlier = row.features[-4]  # ETH change before the triggering update, aligned to its sign
            if earlier == 0:
                continue
            aligned = earlier > 0
            group = (round(row.x[1] ** 2), round(row.x[2] ** 2), bisect_right((1, 3, 10), row.x[4]))
            for src, outcome in (("Pyth", row.result), ("proxy", row.proxy)):
                if outcome is not None:
                    for period in ("all", week):
                        by_week[src, period][aligned, outcome == 1] += 1
                    strata[src, group][aligned, outcome == 1] += 1
    out = io.StringIO()
    write = csv.writer(out, lineterminator="\n").writerow
    write(["source", "period", "same_n", "same_reversals", "opposite_n", "opposite_reversals",
           "overlap_weight", "standardised_same_rate", "standardised_opposite_rate"])
    for (src, period), c in by_week.items():
        values = [src, period, c[True, True] + c[True, False], c[True, True],
                  c[False, True] + c[False, False], c[False, True]]
        if period == "all":
            weight = same = other = 0
            for (name, _), g in strata.items():
                if name != src:
                    continue
                a, b = g[True, True] + g[True, False], g[False, True] + g[False, False]
                w = min(a, b)
                if w:
                    weight += w
                    same += w * g[True, True] / a
                    other += w * g[False, True] / b
            values.extend([weight, round(same / weight, 8), round(other / weight, 8)])
        else:
            values.extend(["", "", ""])
        write(values)
    return out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = breakdown()
    if args.check:
        if PATH.read_text() != data:
            raise ValueError("History counts changed")
        print(f"Verified {PATH.name}")
    else:
        PATH.write_text(data)
