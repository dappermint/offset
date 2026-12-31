"""Check conditional direction calls for ETH/BTC. Outputs counts to stdout."""
import argparse
import csv
import hashlib
import json
import struct
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
RADII_BP = (0, 10, 50, 100, 400)
BP = 10_000


def decision(eth0, eth1, radius):
    """Compare both endpoints of the possible ratio with the previous ratio."""
    delta = (eth1 - eth0) * BP
    margin = eth0 * radius
    return (delta > margin) - (delta < -margin)


def check_boundaries():
    for r in RADII_BP:
        # Exactly touching the previous ratio at either end requires abstention.
        for sign in (-1, 1):
            if decision(BP, BP + sign * r, r) != 0:
                raise ArithmeticError("Endpoint incorrectly treated as strictly separated")
            if decision(BP, BP + sign * (r + 1), r) != sign:
                raise ArithmeticError("Strictly separated intervals require a direction")


def measure(rows, radius, large):
    total = breaches = calls = exposed = wrong = tied = flat = 0
    b0, e0, _ = rows[0]
    for b1, e1, _ in rows[1:]:
        call = decision(e0, e1, radius)
        outside = abs(b1 - b0) * BP > radius * b0
        change = e1 * b0 - e0 * b1
        if call and not outside and call * change <= 0:
            raise ArithmeticError("Direction theorem failed with BTC inside the box")
        if not large or abs(change) * 200 >= e0 * b1:
            total += 1
            flat += change == 0
            breaches += outside
            if call:
                calls += 1
                exposed += outside
                wrong += call * change < 0
                tied += change == 0
        b0, e0 = b1, e1
    return (total, flat, breaches, calls, exposed, calls - wrong - tied, wrong, tied, total - calls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large", action="store_true",
                        help="secondary analysis, only matched moves of at least 50 bp")
    args = parser.parse_args()
    check_boundaries()
    manifest = json.loads((DATA / "sources.json").read_text())
    if manifest["columns"] != ["BTCUSDT", "ETHUSDT", "SOLUSDT"]:
        raise ValueError("Unexpected tape columns")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["date", "radius_bp", "total", "matched_flat", "outside", "calls",
                     "calls_outside", "correct", "wrong", "called_on_flat", "abstained"])
    for day, source in sorted(manifest["days"].items()):
        tape = (DATA / source["file"]).read_bytes()
        if len(tape) != 86400 * 12 or hashlib.sha256(tape).hexdigest() != source["sha256"]:
            raise ValueError(f"Bad tape for {day}")
        rows = list(struct.iter_unpack("<III", tape))
        if any(b <= 0 or e <= 0 for b, e, _ in rows):
            raise ValueError(f"Non-positive BTC or ETH price on {day}")
        for radius in RADII_BP:
            writer.writerow([day, radius, *measure(rows, radius, args.large)])


if __name__ == "__main__":
    main()
