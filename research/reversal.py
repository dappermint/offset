"""ETH/BTC reversal probability. Inputs, exact labels and frozen prediction rules."""
import gzip
import json
import math
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from conditional import events_by_day, predictors, pyth_base, radius, volatility
from oracle_selection import decisions, prior_close
import pyth_test_data

HERE = Path(__file__).resolve().parent
MODEL = HERE / "reversal_fit.json"
TRAIN_HASHES = [pyth_base.SHA256, pyth_test_data.SHA256]
BASIC = ("log_abs_eth", "eth_direction", "log_btc_gap", "log_eth_gap",
         "log_scaled_volatility", "overlap", "overlap_log_abs_eth")
EXTRA = ("eth_drift", "eth_span", "btc_drift", "btc_span")
TIE = 2


@dataclass(frozen=True, slots=True)
class Row:
    day: str
    tx: str
    eth_pub: int
    btc_pub: int
    matched_tx: str
    x: tuple  # predictors used by the earlier radius models
    features: tuple
    btc: float | None  # absolute BTC move, for fitting the radius models only
    result: int | None  # 1 reversal, 0 agreement, 2 flat matched ratio, None unknown
    proxy: int | None


def outcome(eth0, eth, btc0, btc):
    """Strict change of sign between the ETH-only and matched ratio moves."""
    if eth == eth0:
        raise ValueError("No direction for a flat ETH update")
    delta = eth * btc0 - eth0 * btc
    if delta == 0:
        return TIE
    return int((eth - eth0) * delta < 0)


def history(stamps, prices, start, last, now, direction):
    """Only complete moves from start through the last price known at decision time."""
    if start >= last.pub:
        return 0.0, 0.0
    first = stamps[bisect_left(stamps, start)]
    if first >= last.pub:
        return 0.0, 0.0
    r = 10000 * (last.price - prices[first]) / prices[first]
    return direction * math.asinh(r), (last.pub - first) / (now - start)


def rows(day, events, unit="transaction", tape=None):
    pub = {"ETH": [], "BTC": []}
    prices = {"ETH": {}, "BTC": {}}
    targets, positions = {}, {}
    for i, e in enumerate(events):
        stamps = pub[e.asset]
        if stamps and e.pub <= stamps[-1]:
            raise ValueError("Expected increasing publication seconds per feed")
        stamps.append(e.pub)
        prices[e.asset][e.pub] = e.price
        if e.asset == "BTC":
            targets[e.pub] = (i, e)
        else:
            positions[e.tx] = i
    sigmas = volatility(events)
    midnight = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
    for t in decisions(events, unit):
        now, b0, e0 = t.eth.pub, t.btc0, t.eth0
        if b0.pub not in sigmas or t.eth.price == e0.price:
            continue
        x = predictors(t, sigmas[b0.pub])
        side = 1 if t.eth.price > e0.price else -1
        gap, elapsed = now - b0.pub, now - e0.pub
        overlap = min(1, gap / elapsed)
        magnitude = math.log1p(x[4])
        features = (magnitude, side, math.log(gap), math.log(elapsed), math.log1p(x[3]),
                    overlap, overlap * magnitude,
                    *history(pub["ETH"], prices["ETH"], b0.pub, e0, now, side),
                    *history(pub["BTC"], prices["BTC"], e0.pub, b0, now, side))

        # Later transactions and exchange prices contribute labels only.
        result = proxy = btc = None
        matched_tx = ""
        if now in targets:
            pos, target = targets[now]
            if pos <= positions[t.eth.tx] or (unit == "block" and target.block <= t.eth.block):
                raise ValueError("BTC target was not a later submission")
            matched_tx = target.tx
            result = outcome(e0.price, t.eth.price, b0.price, target.price)
            btc = 10000 * abs(target.price - b0.price) / b0.price
        if tape is not None:
            start, end = prior_close(tape, midnight, b0.pub), prior_close(tape, midnight, now)
            if start is not None and end is not None:
                proxy = outcome(e0.price, t.eth.price, start, end)
        yield Row(day, t.eth.tx, now, b0.pub, matched_tx, x, features, btc, result, proxy)


def training():
    for data in (pyth_base.verify(gzip.decompress(pyth_base.TAPE.read_bytes())),
                 pyth_test_data.verified_csv()):
        for day, events in events_by_day(data):
            if day > "2025-11-23":
                raise ValueError("Unexpected training date")
            yield from rows(day, events)


def inputs(row, coeff):
    if coeff:
        return (-math.log1p(row.x[4] / radius(row.x, coeff)),)
    return row.features


def logit(row, model):
    slopes = model["slopes"]
    values = inputs(row, model["radius"])[:len(slopes)]
    return model["intercept"] + sum(x * b for x, b in zip(values, slopes, strict=True))


def probability(z):
    small = math.exp(-abs(z))
    return (1 if z >= 0 else small) / (1 + small)


def load_fit():
    fit = json.loads(MODEL.read_text())
    if fit["training_sha256"] != TRAIN_HASHES or tuple(fit["features"]) != BASIC + EXTRA:
        raise ValueError("Unexpected training data or feature order")
    return fit
