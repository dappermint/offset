"""Reproduce the frozen ETH/BTC conditional range comparison, using only the standard library."""
import argparse
import csv
import gzip
import io
import json
import math
import sys
from collections import deque
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from pathlib import Path

from oracle_selection import Event, decisions, prior_close

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import pyth_base

MODEL = HERE / "conditional_fit.json"
RESULTS = HERE / "conditional_results.csv"
QUANTILE = 0.95
WINDOW = 8
FEATURES = ("constant", "sqrt_btc_gap", "sqrt_eth_gap", "volatility_scaled", "eth_bp", "overlap_bp")
SIZES = {"age": 2, "control": 4, "conditional": 6}


def events_by_day(data):
    reader = csv.DictReader(io.StringIO(data.decode("ascii")))
    for day, rows in groupby(reader, key=lambda r: r["date"]):
        yield day, [Event(r["asset"], int(r["block"]), r["transaction"],
                          int(r["publish_time"]), int(r["price_e8"])) for r in rows]


def absolute_bp(start, end):
    return 10000 * abs(end - start) / start


def volatility(events):
    """Trailing root sum of squared BTC moves per sqrt(second), indexed by last known BTC."""
    history = deque(maxlen=WINDOW + 1)
    result = {}
    for event in events:
        if event.asset != "BTC":
            continue
        if history and event.pub <= history[-1].pub:
            raise ValueError("BTC publication times must increase strictly")
        history.append(event)
        if len(history) > WINDOW:
            ss = sum(absolute_bp(a.price, b.price) ** 2 for a, b in zip(history, list(history)[1:]))
            result[event.pub] = math.sqrt(ss / (event.pub - history[0].pub))
    return result


def predictors(trial, sigma):
    gap = trial.eth.pub - trial.btc0.pub
    elapsed = trial.eth.pub - trial.eth0.pub
    move = absolute_bp(trial.eth0.price, trial.eth.price)
    return (1.0, math.sqrt(gap), math.sqrt(elapsed), sigma * math.sqrt(gap),
            move, move * min(1, gap / elapsed))


@dataclass(frozen=True, slots=True)
class Case:
    day: str
    tx: str
    x: tuple
    btc: float | None   # exact same-second Pyth move in bp, if available
    sign: int | None    # +1 correct, -1 wrong, 0 tie, given a call in ETH's direction
    spot: float | None  # Binance magnitude check only
    eth_pub: int = 0
    btc_pub: int = 0
    matched_tx: str = ""


def cases(day, events, unit, tape=None):
    sigmas = volatility(events)
    lookup = {e.pub: (i, e) for i, e in enumerate(events) if e.asset == "BTC"}
    eth_order = {e.tx: i for i, e in enumerate(events) if e.asset == "ETH"}
    midnight = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
    for t in decisions(events, unit):
        if t.btc0.pub not in sigmas:
            continue
        x = predictors(t, sigmas[t.btc0.pub])
        # Only labels below this line use later submissions or the spot tape.
        btc = sign = spot = None
        match_tx = ""
        if t.eth.pub in lookup:
            pos, target = lookup[t.eth.pub]
            if pos <= eth_order[t.eth.tx] or (unit == "block" and target.block <= t.eth.block):
                raise ValueError("Matched BTC must arrive after the decision")
            match_tx = target.tx
            btc = absolute_bp(t.btc0.price, target.price)
            delta = t.eth.price * t.btc0.price - t.eth0.price * target.price
            product = (t.eth.price - t.eth0.price) * delta
            sign = (product > 0) - (product < 0)
        if tape is not None:
            start = prior_close(tape, midnight, t.btc0.pub)
            end = prior_close(tape, midnight, t.eth.pub)
            if start is not None and end is not None:
                spot = absolute_bp(start, end)
        yield Case(day, t.eth.tx, x, btc, sign, spot, t.eth.pub, t.btc0.pub, match_tx)


def training():
    data = pyth_base.verify(gzip.decompress(pyth_base.TAPE.read_bytes()))
    return [c for day, events in events_by_day(data)
            for c in cases(day, events, "transaction") if c.btc is not None]


def radius(x, coeff):
    value = sum(a * b for a, b in zip(x, coeff))
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Cannot rank cases with a non-positive or invalid fitted radius")
    return value


def loss(move, predicted):
    return (QUANTILE if move >= predicted else 1 - QUANTILE) * abs(move - predicted)


def models():
    fit = json.loads(MODEL.read_text())
    if (fit["training_sha256"] != pyth_base.SHA256 or fit["window"] != WINDOW
            or fit["quantile"] != QUANTILE or tuple(fit["features"]) != FEATURES):
        raise ValueError("Coefficient metadata mismatch")
    coeff = fit["coefficients"]
    if {k: len(v) for k, v in coeff.items()} != SIZES:
        raise ValueError("Wrong number of coefficients")
    return {"fixed": [10.0], **coeff}


def ranked(rows, radii):
    # The replay is chronological. Python's stable sort leaves ties in that order.
    return sorted(range(len(rows)), key=lambda i: rows[i].x[4] / radii[i], reverse=True)


def select(rows, radii, percent):
    chosen = ranked(rows, radii)[:len(rows) * percent // 100]
    if chosen and rows[chosen[-1]].x[4] == 0:
        raise ValueError("A zero ETH move cannot give a direction")
    return chosen


def summarise(writer, unit, period, rows, coeffs, audit=None):
    pyth = [c for c in rows if c.btc is not None]
    spot = [c for c in rows if c.spot is not None]
    if not pyth or not spot:
        raise ValueError("Missing test labels")
    audit_fields = []
    for model, beta in coeffs.items():
        radii = [radius(c.x, beta) for c in rows]
        live = [c for c, q in zip(rows, radii) if c.x[4] > q]
        top = [rows[i] for i in select(rows, radii, 5)]
        for source, scored in (("Pyth", pyth), ("Binance", spot)):
            q = [radius(c.x, beta) for c in scored]
            y = [c.btc if source == "Pyth" else c.spot for c in scored]
            n = len(scored)
            fields = [unit, period, model, source, len(rows), n,
                      round(sum(q) / n, 6), round(sum(loss(v, r) for v, r in zip(y, q)) / n, 8),
                      sum(v > r for v, r in zip(y, q))]
            # Live-style and eligible top 5% selection never uses eventual match status.
            policies = [("frozen", live), ("eligible_5", top)]
            order = ranked(scored, q)
            for pct in (1, 5, 10):
                chosen = order[:n * pct // 100]
                if chosen and scored[chosen[-1]].x[4] <= 0:
                    raise ValueError("Too few non-flat trials")
                policies.append((f"scored_{pct}", [scored[i] for i in chosen]))
            if audit is not None and source == "Pyth":
                ranks = {idx: rank for rank, idx in enumerate(order, 1)}
                audit_fields.append([(round(q[i], 8), ranks[i]) for i in range(n)])
            for method, chosen in policies:
                selected = [c for c in chosen if (c.btc if source == "Pyth" else c.spot) is not None]
                breaches = sum((c.btc if source == "Pyth" else c.spot) > radius(c.x, beta)
                               for c in selected)
                wrong = ties = ""
                if source == "Pyth":
                    wrong = sum(c.sign == -1 for c in selected)
                    ties = sum(c.sign == 0 for c in selected)
                    if method == "frozen" and wrong + ties > breaches:
                        raise ArithmeticError("Wrong sign or tie without a BTC breach")
                writer.writerow(fields + [method, len(chosen), len(selected), breaches, wrong, ties])
    if audit is not None:
        for idx, c in enumerate(pyth):
            audit.writerow([unit, c.day, c.tx, c.eth_pub, c.btc_pub, c.matched_tx,
                            *(round(v, 8) for v in c.x[1:]),
                            round(c.btc, 8), c.sign, *(v for fields in audit_fields for v in fields[idx])])


def diagnostics(rows, coeffs):
    """Paired changes and an exploratory breakdown by timing overlap."""
    kept = []
    by_day = []
    for name in ("control", "conditional"):
        q = [radius(c.x, coeffs[name]) for c in rows]
        picked = select(rows, q, 5)
        kept.append(set(picked))
        lowest = picked[-1]
        daily = {}
        for c, bound in zip(rows, q):
            daily[c.day] = daily.get(c.day, 0) + loss(c.btc, bound)
        by_day.append(daily)
        print(f"{name} top 5% cutoff {rows[lowest].x[4] / q[lowest]:.6f}")
        for full in (True, False):
            group = [i for i, c in enumerate(rows) if (c.x[1] >= c.x[2]) == full]
            frozen = [i for i in group if rows[i].x[4] > q[i]]
            wrong = sum(rows[i].sign == -1 for i in frozen)
            print(f"  {'Full' if full else 'Partial'} overlap: {len(group)} matches, "
                  f"{len(kept[-1].intersection(group))} top calls, {wrong}/{len(frozen)} frozen wrong.")
    print(f"Both selected {len(kept[0] & kept[1])} of {len(kept[0])}.")
    for i, name in enumerate(("control", "conditional")):
        exclusive = kept[i] - kept[1 - i]
        print(f"{name} alone: {sum(rows[j].sign == -1 for j in exclusive)} wrong in {len(exclusive)}.")
    print("Days with lower conditional loss:", sum(by_day[1][d] < v for d, v in by_day[0].items()))


def evaluate(audit_path=None):
    from btc_test_data import test_prices
    from pyth_test_data import TEST_DAYS, verified_csv

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["unit", "period", "model", "source", "eligible", "scored", "mean_radius_bp",
                     "mean_loss_bp", "breaches", "policy", "selected", "scored_calls",
                     "call_breaches", "wrong", "ties"])
    coeffs = models()
    audit_data = io.StringIO()
    audit = csv.writer(audit_data, lineterminator="\n")
    audit.writerow(["unit", "day", "eth_tx", "eth_publish", "prior_btc_publish", "matched_btc_tx",
                    *FEATURES[1:], "btc_move_bp", "direction_correct",
                    *(k + suffix for k in coeffs for suffix in ("_radius_bp", "_rank"))])
    units = {"transaction": [], "block": []}
    days = events_by_day(verified_csv())
    for day, (event_day, events), (spot_day, tape) in zip(TEST_DAYS, days, test_prices(), strict=True):
        if day != event_day or day != spot_day or day <= max(pyth_base.HOLDOUT):
            raise ValueError("Missing, misaligned or overlapping test days")
        for unit, rows in units.items():
            rows.extend(cases(day, events, unit, tape))
    for unit, rows in units.items():
        summarise(writer, unit, "all", rows, coeffs, audit)
        for i in range(0, 28, 7):
            week = list(TEST_DAYS)[i:i+7]
            summarise(writer, unit, week[0], [c for c in rows if c.day in week], coeffs)
    diagnostics([c for c in units["transaction"] if c.btc is not None], coeffs)
    if audit_path:
        audit_path.write_text(audit_data.getvalue())
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the frozen study without overwriting it")
    parser.add_argument("--audit", type=Path, help="also write per-case Pyth forecasts and ranks")
    args = parser.parse_args()
    result = evaluate(args.audit)
    if args.check:
        if result != RESULTS.read_text():
            raise ValueError("Conditional comparison changed")
        print(f"Verified {RESULTS.name}")
    else:
        RESULTS.write_text(result)
