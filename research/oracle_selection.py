"""Test the ETH/BTC direction rule on observed Pyth update order on Base."""
import argparse
import csv
import gzip
import hashlib
import json
import struct
import io
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from pathlib import Path

from delay_study import tapes

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from data import CACHE, DATA, SECONDS, series
from pyth_base import HOLDOUT, TAPE, verify


@dataclass(frozen=True)
class Event:
    asset: str
    block: int
    tx: str
    pub: int
    price: int


@dataclass(frozen=True)
class Trial:
    eth0: Event
    btc0: Event
    eth: Event
    call: int  # +1 rise, -1 fall, 0 abstain


def decisions(events, unit):
    """Only use updates already received when a transaction or block ends."""
    if unit not in ("transaction", "block"):
        raise ValueError(unit)
    previous = {}
    for _, group in groupby(events, key=lambda e: e.tx if unit == "transaction" else e.block):
        updates = {e.asset: e for e in group}  # last log for each feed in this unit
        if set(updates) == {"ETH"} and len(previous) == 2:
            eth0, btc0, eth = previous["ETH"], previous["BTC"], updates["ETH"]
            if eth.pub > btc0.pub:
                delta = 1000 * (eth.price - eth0.price)
                call = int(delta > eth0.price) - int(delta < -eth0.price)
                yield Trial(eth0, btc0, eth, call)
        previous.update(updates)


def outside(start, end):
    return int(1000 * abs(end - start) > start)


def score(trial, btc):
    if (btc.asset != "BTC" or btc.pub != trial.eth.pub or btc.tx == trial.eth.tx
            or btc.block < trial.eth.block):
        raise ValueError("Expected a separate BTC transaction with the identical publication second")
    breach = outside(trial.btc0.price, btc.price)
    delta = trial.eth.price * trial.btc0.price - trial.eth0.price * btc.price
    wrong = int(trial.call * delta < 0)
    tie = int(bool(trial.call) and delta == 0)
    if not breach and (wrong or tie):
        raise ArithmeticError("Direction invariant failed")
    return breach, wrong, tie


def prior_close(rows, midnight, stamp):
    # A candle labelled t closes just before t+1. Never read the next second.
    index = stamp - midnight - 1
    return rows[index][0] if 0 <= index < len(rows) else None


def holdout_prices():
    """Download only the missing reference prices, with separate pins from the browser data."""
    spec = json.loads((DATA / "btc_holdout.json").read_text())
    path = DATA / "btc_holdout.bin"
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        raw = bytearray()
        for day in sorted(HOLDOUT):
            values, source = series(day, "BTCUSDT")
            if source != spec["days"][day]:
                raise ValueError(f"Unexpected BTC benchmark source for {day}")
            raw.extend(struct.pack(f"<{SECONDS}I", *values))
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("Unexpected BTC benchmark data")
        path.write_bytes(raw)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
        raise ValueError("Bad BTC benchmark tape")
    size = 4 * SECONDS
    for i, day in enumerate(sorted(HOLDOUT)):
        yield day, list(struct.iter_unpack("<I", raw[i * size:(i + 1) * size]))


def study():
    data = verify(gzip.decompress(TAPE.read_bytes()))
    days = defaultdict(list)
    for r in csv.DictReader(io.StringIO(data.decode("ascii"))):
        days[r["date"]].append(Event(r["asset"], int(r["block"]), r["transaction"],
                                     int(r["publish_time"]), int(r["price_e8"])))
    summary, pairs = io.StringIO(), io.StringIO()
    writer, details = (csv.writer(out, lineterminator="\n") for out in (summary, pairs))
    writer.writerow(["date", "decision_unit", "btc_comparison", "eligible", "eligible_calls",
                     "scored", "breaches", "calls", "call_breaches", "wrong", "ties", "later_block"])
    details.writerow(["date", "unit", "eth0_tx", "btc0_tx", "eth_tx", "btc_tx", "eth_block",
                      "btc_block", "btc0_publish", "pair_publish", "eth0_e8", "btc0_e8",
                      "eth_e8", "btc_e8", "call", "breach", "wrong", "tie"])
    strata = defaultdict(Counter)
    totals = defaultdict(Counter)
    benchmarks = dict(tapes()) | dict(holdout_prices())
    for day, events in days.items():
        period = "holdout" if day in HOLDOUT else "original"
        tape = benchmarks.pop(day)
        midnight = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
        # Used only for scoring. Within a feed, pub strictly increases in the pinned logs.
        targets = {e.pub: e for e in events if e.asset == "BTC"}
        for unit in ("transaction", "block"):
            trials = list(decisions(events, unit))
            calls = sum(bool(t.call) for t in trials)
            for source in ("Pyth", "Binance"):
                counts = Counter()
                for t in trials:
                    stamp = t.eth.pub
                    called = int(bool(t.call))
                    if source == "Pyth":
                        btc = targets.get(stamp)
                        if btc is None:
                            continue
                        breach, wrong, tie = score(t, btc)
                        counts.update(wrong=wrong, ties=tie, later_block=int(btc.block > t.eth.block))
                        details.writerow([day, unit, t.eth0.tx, t.btc0.tx, t.eth.tx, btc.tx,
                                          t.eth.block, btc.block, t.btc0.pub, stamp, t.eth0.price,
                                          t.btc0.price, t.eth.price, btc.price, t.call, breach, wrong, tie])
                    else:
                        start = prior_close(tape, midnight, t.btc0.pub)
                        end = prior_close(tape, midnight, stamp)
                        if start is None or end is None:
                            continue
                        breach = outside(start, end)
                    counts.update(scored=1, breaches=breach, calls=called, call_breaches=called * breach)
                    if unit == "transaction":
                        gap = stamp - t.btc0.pub
                        strata[period, source, stamp // 3600, gap][called, breach] += 1
                totals[period, unit, source].update(counts)
                fields = ("scored", "breaches", "calls", "call_breaches", "wrong", "ties", "later_block")
                writer.writerow([day, unit, source, len(trials), calls, *(counts[k] if k in counts else "" for k in fields)])
    if benchmarks:
        raise ValueError("Missing Pyth days")
    for key, counts in totals.items():
        print(*key, dict(counts))
    for period, source in sorted({(k[0], k[1]) for k in strata}):
        # For each call with controls, average the non-call rate in its own hour and gap.
        included = observed = expected = 0
        for (sample, src, _, _), c in strata.items():
            controls, calls = c[0, 0] + c[0, 1], c[1, 0] + c[1, 1]
            if (sample, src) == (period, source) and controls and calls:
                included += calls
                observed += c[1, 1]
                expected += calls * c[0, 1] / controls
        print(f"{period} {source} same hour and skew: {observed}/{included} = {observed/included:.2%}, "
              f"weighted non-call rate {expected/included:.2%}")
    return summary.getvalue(), pairs.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--pairs", type=Path, help="Also export matched cases with transaction hashes")
    args = parser.parse_args()
    result, matches = study()
    path = HERE / "oracle_results.csv"
    if args.check:
        if result != path.read_text():
            raise ValueError("Oracle study counts changed")
    else:
        path.write_text(result)
    if args.pairs:
        args.pairs.write_text(matches)
