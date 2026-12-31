"""Replay isolated BTC delays with an integer test of the log-error bound."""
import argparse
import csv
import hashlib
import io
import json
import math
import struct
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
AGES = (1, 5, 6, 10, 11, 15, 30, 60)
# One second adds 1/1000 to the log radius. The budget is 5/1000.
BUDGET = 5
SCALE = 10**28
# For both baskets multiply prices by 1,000, so 0.03 and 0.003 become 30 and 3.
MARKETS = {"ETH/BTC": 0, "ETH + 0.03 * BTC": 30, "ETH + 0.003 * BTC": 3}


def growth(n):
    """Bracket exp(n/1000) - 1 between g/SCALE and (g+1)/SCALE."""
    x = Fraction(n, 1000)
    term, total = Fraction(1), Fraction(0)
    for k in range(1, 19):
        term *= x / k
        total += term
    # Since x <= 0.06, the entire tail is smaller than the last included term.
    g = int(total * SCALE)
    if not 0 < x <= Fraction(6, 100) or int((total + term) * SCALE) != g:
        raise ArithmeticError("Cannot bracket exponential at this precision")
    return g


LIMIT = growth(BUDGET)


def exceeds(x, y, g):
    """Is |log(x/y)| above the threshold corresponding to g?"""
    if x < y:
        x, y = y, x
    delta = (x - y) * SCALE
    if delta <= y * g:
        return False
    if delta >= y * (g + 1):
        return True
    raise ArithmeticError("Indeterminate error comparison")


def basket_admits(exposure, quote, g):
    # exposure / quote is the observed BTC weight. Never look at fresh BTC here.
    if exposure * (g + 1) <= quote * LIMIT:
        return True
    if exposure * g >= quote * (LIMIT + 1):
        return False
    raise ArithmeticError("Indeterminate admission comparison")


def scan(rows, age):
    g = growth(age)
    fixed = age <= BUDGET  # exact for the ratio, including equality at five seconds
    for name, weight in MARKETS.items():
        total = breaches = misses = admitted = exposed = failed = 0
        for t in range(max(AGES), len(rows)):
            old = rows[t - age][0]
            eth = rows[t][1]
            exposure = weight * old
            quote = 1000 * eth + exposure
            allow = basket_admits(exposure, quote, g) if weight else fixed
            fresh = rows[t][0]
            breach = exceeds(fresh, old, g)
            miss = (exceeds(1000 * eth + weight * fresh, quote, LIMIT) if weight
                    else exceeds(fresh, old, LIMIT))
            if allow and not breach and miss:
                raise ArithmeticError(f"Bound failed on {name}, age {age}, second {t}")
            if fixed and not allow:
                raise ArithmeticError("Basket rejected an age within the ratio limit")
            total += 1
            breaches += breach
            misses += miss
            admitted += allow
            exposed += allow and breach
            failed += allow and miss
        yield (name, age, total, breaches, misses, admitted, exposed, failed,
               total if fixed else 0, misses if fixed else 0)


def example(rows):
    """Report rounded magnitudes for the 60-second rejection discussed in the note."""
    t = 21 * 3600 + 20 * 60 + 6
    fresh, eth, _ = rows[t]
    old = rows[t - 60][0]
    stale, matched = 1000 * eth + 3 * old, 1000 * eth + 3 * fresh
    if basket_admits(3 * old, stale, growth(60)) or not exceeds(stale, matched, LIMIT):
        raise ArithmeticError("Expected a rejection that exceeds the error budget")
    cap = 1000 * math.log1p(math.expm1(BUDGET / 1000) * stale / (3 * old))
    error = 10000 * abs(math.log(matched / stale))
    print(f"21:20:06 UTC, ETH + 0.003 BTC, 60 s old. Limit {cap:.3f} s, error {error:.3f} log bp.")


def tapes():
    manifest = json.loads((DATA / "sources.json").read_text())
    if manifest["columns"] != ["BTCUSDT", "ETHUSDT", "SOLUSDT"]:
        raise ValueError("Unexpected tape order")
    for day, spec in sorted(manifest["days"].items()):
        data = (DATA / spec["file"]).read_bytes()
        if len(data) != 86400 * 12 or hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(f"Bad tape for {day}")
        rows = list(struct.iter_unpack("<III", data))
        if any(b <= 0 or e <= 0 for b, e, _ in rows):
            raise ValueError("Log error requires positive inputs")
        yield day, rows


def study():
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["date", "formula", "age_s", "trials", "btc_breaches", "all_misses",
                     "admitted", "admitted_breaches", "admitted_misses",
                     "fixed_admitted", "fixed_misses"])
    for day, rows in tapes():
        if day == "2025-10-10":
            example(rows)
        for age in AGES:
            writer.writerows((day, *result) for result in scan(rows, age))
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify CSV without rewriting it")
    check = parser.parse_args().check
    path = HERE / "delay_results.csv"
    result = study()
    if check:
        if result != path.read_text():
            raise SystemExit("Results differ from delay_results.csv")
        print("Verified delay_results.csv")
    else:
        path.write_text(result)
        print("Wrote delay_results.csv")
