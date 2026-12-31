"""Verify the four-week BTCUSDT benchmark, rebuilding missing data from Binance."""
import argparse
import hashlib
import json
import struct
from datetime import date, timedelta

if __package__:
    from .data import CACHE, DATA, SECONDS, series
else:
    from data import CACHE, DATA, SECONDS, series

DAYS = tuple((date(2025, 10, 27) + timedelta(days=i)).isoformat() for i in range(28))
MANIFEST = DATA / "btc_test.json"
TAPE = DATA / "btc_test.bin"
DAY_BYTES = 4 * SECONDS


def verified_tape(days=DAYS, manifest=MANIFEST, tape=TAPE):
    spec = json.loads(manifest.read_text())
    if sorted(spec["days"]) != list(days):
        raise ValueError("Unexpected BTC benchmark dates")
    if tape.exists():
        raw = tape.read_bytes()
    else:
        CACHE.mkdir(exist_ok=True)
        raw = bytearray()
        for day in days:
            closes, source = series(day, "BTCUSDT")
            if source != spec["days"][day]:
                raise ValueError(f"Unexpected BTC benchmark source for {day}")
            raw.extend(struct.pack(f"<{SECONDS}I", *closes))
    if len(raw) != DAY_BYTES * len(days) or hashlib.sha256(raw).hexdigest() != spec["sha256"]:
        raise ValueError("BTC benchmark does not match the pinned tape")
    if not tape.exists():
        tape.write_bytes(raw)
    return raw


def daily_prices(raw, days):
    """Yield UTC day and one tuple per second containing the BTCUSDT close in cents."""
    for i, day in enumerate(days):
        yield day, list(struct.iter_unpack("<I", raw[i * DAY_BYTES:(i + 1) * DAY_BYTES]))


def test_prices():
    yield from daily_prices(verified_tape(), DAYS)


def main(description, days=DAYS, manifest=MANIFEST, tape=TAPE):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--check", action="store_true", help="Verify the existing tape offline")
    if parser.parse_args().check and not tape.exists():
        parser.error(f"Missing {tape.name}. Run without --check to build it.")
    raw = verified_tape(days, manifest, tape)
    print(f"Verified {len(raw) // 4:,} BTCUSDT closes, SHA-256 {hashlib.sha256(raw).hexdigest()}")


if __name__ == "__main__":
    main(__doc__)
