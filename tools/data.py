"""Rebuild the historical tapes from Binance spot one-second candles."""
import csv
import hashlib
import io
import json
import struct
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE, DATA = ROOT / ".cache", ROOT / "data"
DAYS = ("2025-10-10", "2025-10-03", "2025-10-11", "2025-10-17")
PAIRS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
BASE = "https://data.binance.vision/data/spot/daily/klines"
SECONDS = 86_400


def fetch(url):
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.exists():
        with urllib.request.urlopen(url, timeout=45) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def cents(price):
    whole, _, frac = price.partition(".")
    if not whole.isdecimal() or (frac and not frac.isdecimal()) or frac[2:].strip("0"):
        raise ValueError(f"Not an exact cent price: {price}")
    value = int(whole) * 100 + int((frac + "00")[:2])
    if not 0 < value <= 0xFFFFFFFF:
        raise ValueError(f"Price outside positive uint32 cent range: {price}")
    return value


def series(day, pair):
    name = f"{pair}-1s-{day}"
    url = f"{BASE}/{pair}/1s/{name}.zip"
    archive = fetch(url)
    digest = hashlib.sha256(archive).hexdigest()
    if fetch(url + ".CHECKSUM").decode("ascii").split() != [digest, name + ".zip"]:
        raise ValueError(f"Checksum mismatch for {name}. Check {CACHE} before retrying.")
    start = (date.fromisoformat(day) - date(1970, 1, 1)).days * SECONDS
    closes = []
    with zipfile.ZipFile(io.BytesIO(archive)) as z, z.open(name + ".csv") as f:
        for i, row in enumerate(csv.reader(io.TextIOWrapper(f, encoding="ascii"))):
            stamp = (start + i) * 1_000_000  # Binance spot uses microseconds since 2025.
            if len(row) != 12 or int(row[0]) != stamp or int(row[6]) != stamp + 999_999:
                raise ValueError(f"Unexpected candle in {name} at second {i}")
            closes.append(cents(row[4]))
    if len(closes) != SECONDS:
        raise ValueError(f"{name} contains {len(closes)} candles instead of {SECONDS}")
    return closes, {"url": url, "sha256": digest}


def main():
    CACHE.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)
    manifest = DATA / "sources.json"
    sources = {
        "format": "one row per UTC second, three little-endian uint32 closes in 0.01 USDT",
        "columns": PAIRS,
        "rows": SECONDS,
        "days": {},
    }
    tapes = {}
    for day in DAYS:
        columns, inputs = zip(*(series(day, pair) for pair in PAIRS))
        tape = b"".join(struct.pack("<III", *row) for row in zip(*columns))
        tapes[day] = tape
        sources["days"][day] = {
            "inputs": inputs,
            "file": day + ".bin",
            "sha256": hashlib.sha256(tape).hexdigest(),
        }
    encoded = json.dumps(sources, indent=2) + "\n"
    if manifest.exists() and json.loads(manifest.read_text()) != json.loads(encoded):
        raise ValueError("Source or tape differs from sources.json. Review before replacing pins.")
    for day, tape in tapes.items():
        (DATA / f"{day}.bin").write_bytes(tape)
    manifest.write_text(encoded)
    print(f"Verified {len(DAYS)} days × {SECONDS:,} seconds × {len(PAIRS)} prices.")


if __name__ == "__main__":
    main()
