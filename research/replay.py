"""Independent one-tick experiment. Run after tools/data.py, with --check to verify."""
import argparse
import csv
import hashlib
import io
import json
import struct
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
FLOORS = (0, 25, 50, 100)  # minimum absolute matched move in basis points


def ratio(a0, a1, b0, b1):
    """Matched, BTC late, asset A late, common positive denominator for all returns."""
    return a1 * b0 - a0 * b1, (a1 - a0) * b1, a0 * (b0 - b1), a0 * b1


def basket(a0, a1, b0, b1):
    """Multiply A + 0.03 BTC by 100 to keep the weights integral."""
    da, db = 100 * (a1 - a0), 3 * (b1 - b0)
    return da + db, da, db, 100 * a0 + 3 * b0


@dataclass
class Counts:
    moves: int = 0
    flips: int = 0
    flips_min_10bp: int = 0
    flat: int = 0
    hold_wins: int = 0
    carry_wins: int = 0
    hold_sum: float = 0.0
    carry_sum: float = 0.0

    def add(self, matched, carried, denominator):
        # All thresholds and comparisons are exact. Only error summaries use floats.
        flip = matched * carried < 0
        self.moves += 1
        self.flips += flip
        self.flips_min_10bp += flip and abs(carried) * 10_000 >= 10 * denominator
        self.flat += carried == 0
        hold_error = abs(matched)  # holding both prices reports a zero move
        carry_error = abs(carried - matched)
        self.hold_wins += hold_error < carry_error
        self.carry_wins += carry_error < hold_error
        self.hold_sum += hold_error * 10_000 / denominator
        self.carry_sum += carry_error * 10_000 / denominator

    def row(self):
        def mean(total):
            return f"{total / self.moves:.6f}" if self.moves else ""

        return (self.moves, self.flips, self.flips_min_10bp, self.flat,
                self.hold_wins, self.carry_wins, mean(self.hold_sum), mean(self.carry_sum))


def scan(rows, formula, column):
    counts = {floor: (Counts(), Counts()) for floor in FLOORS}
    previous = rows[0]
    for current in rows[1:]:
        a0, a1 = previous[column], current[column]
        b0, b1 = previous[0], current[0]
        matched, btc_late, a_late, denominator = formula(a0, a1, b0, b1)
        # Sign identity from experiment.md, including flat legs and exact cancellation.
        leg_product = (a1 - a0) * (b1 - b0)
        opposite = leg_product > 0 if formula is ratio else leg_product < 0
        flips = (matched * btc_late < 0) + (matched * a_late < 0)
        if flips != int(opposite and matched != 0):
            raise ArithmeticError("Unexpected direction under one-leg delay")
        for floor, (first, second) in counts.items():
            if abs(matched) * 10_000 < floor * denominator:
                break
            first.add(matched, btc_late, denominator)
            second.add(matched, a_late, denominator)
        previous = current
    return counts


def paired_control(rows):
    """Hold the seconds fixed as well as the inputs when comparing two formulas."""
    cases = 0
    flips = [0, 0, 0, 0]
    for (b0, a0, _), (b1, a1, _) in zip(rows, rows[1:]):
        q, qb, qa, qd = ratio(a0, a1, b0, b1)
        w, wb, wa, wd = basket(a0, a1, b0, b1)
        if abs(q) * 200 < qd or abs(w) * 200 < wd:
            continue
        cases += 1
        for i, product in enumerate((q * qb, q * qa, w * wb, w * wa)):
            flips[i] += product < 0
    print(f"ETH/BTC and basket both moved at least 50 bp in {cases} seconds.")
    print(f"Reversals (BTC late, ETH late): ratio {flips[:2]}, basket {flips[2:]}")


def experiment():
    manifest = json.loads((DATA / "sources.json").read_text())
    if manifest["columns"] != ["BTCUSDT", "ETHUSDT", "SOLUSDT"]:
        raise ValueError("Unexpected column order")
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["date", "formula", "late", "min_move_bp", "moves", "reversals",
                     "reversals_min_10bp", "carry_flat", "hold_closer", "carry_closer",
                     "hold_mae_bp", "carry_mae_bp"])
    for day, source in sorted(manifest["days"].items()):
        data = (DATA / source["file"]).read_bytes()
        if len(data) != 86_400 * 12 or hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError(f"Bad tape for {day}")
        rows = list(struct.iter_unpack("<III", data))
        for name, formula, column in (("ETH/BTC", ratio, 1), ("SOL/BTC", ratio, 2),
                                      ("ETH + 0.03 * BTC", basket, 1)):
            for floor, cases in scan(rows, formula, column).items():
                for late, counts in zip(("BTC", name[:3]), cases):
                    writer.writerow([day, name, late, floor, *counts.row()])
        if day == "2025-10-10":
            paired_control(rows)
            t = 21 * 3600 + 20 * 60 + 16
            m, c, _, d = ratio(rows[t - 1][1], rows[t][1], rows[t - 1][0], rows[t][0])
            print(f"{day} 21:20:16 UTC ETH/BTC matched {m/d:+.5%}, BTC late {c/d:+.5%}")
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the saved CSV without writing")
    check = parser.parse_args().check
    result = experiment()
    path = HERE / "results.csv"
    if check:
        if path.read_text() != result:
            raise SystemExit("Results differ from results.csv")
        print("Verified results.csv")
    else:
        path.write_text(result)
        print("Wrote results.csv")
