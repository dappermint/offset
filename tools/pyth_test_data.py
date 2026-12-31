"""Check or rebuild the Base Pyth test tape for 27 October to 23 November 2025."""
import argparse
import gzip
import hashlib
import json
import time
from datetime import date, timedelta
from pathlib import Path

if __package__:
    from .pyth_base import STARTS, canonical, get_logs
else:
    from pyth_base import STARTS, canonical, get_logs

ROOT = Path(__file__).resolve().parents[1]
TAPE = ROOT / "data" / "pyth_test.csv.gz"
SHA256 = "ea20999735f286ab79882ba1b1764eb5850adecc00fe5db931a6a5f3ac625440"  # uncompressed canonical CSV
FIRST = date(2025, 10, 27)
ANCHOR = date(2025, 10, 17)
TEST_DAYS = {
    day.isoformat(): STARTS[ANCHOR.isoformat()] + 43200 * (day - ANCHOR).days
    for day in (FIRST + timedelta(days=i) for i in range(28))
}


def verify(data, digest=SHA256):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Base Pyth test data differ from the pinned CSV")
    return data


def verified_csv():
    """Read and verify the bundled event data offline."""
    return verify(gzip.decompress(TAPE.read_bytes()))


def rebuild_tape(rpc, chunk, days, digest, tape, cache_name):
    """Fetch contiguous Base log ranges and replace a tape only after verifying its digest."""
    namespace = hashlib.sha256(rpc.encode()).hexdigest()[:16]
    cache = ROOT / ".cache" / cache_name / namespace
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(start, end):
        path = cache / f"{start}-{end}.json.gz"
        if path.exists():
            return json.loads(gzip.decompress(path.read_bytes()))
        rows = get_logs(rpc, start, end)
        time.sleep(0.5)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(gzip.compress(json.dumps(rows).encode(), mtime=0))
        temp.replace(path)
        return rows

    data = verify(canonical(fetch, chunk, days), digest)
    temp = tape.with_suffix(".tmp")
    temp.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    temp.replace(tape)
    return data


def rebuild(rpc, chunk):
    return rebuild_tape(rpc, chunk, TEST_DAYS, SHA256, TAPE, "pyth_fresh")


def tape_cli(description, read_tape, build_tape, digest):
    parser = argparse.ArgumentParser(description=description)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="Verify the bundled tape offline (default)")
    action.add_argument("--rpc", help="Rebuild via a Base archive RPC, reusing cached block ranges")
    parser.add_argument("--chunk", type=int, default=7200, metavar="BLOCKS")
    parser.add_argument("--csv", type=Path, help="Export the uncompressed event data")
    args = parser.parse_args()
    if not 1 <= args.chunk <= 43200:
        parser.error("--chunk must be between 1 and 43200")
    data = build_tape(args.rpc, args.chunk) if args.rpc else read_tape()
    if args.csv:
        args.csv.write_bytes(data)
    print(f"Verified {len(data.splitlines()) - 1:,} events, CSV SHA-256 {digest}")


if __name__ == "__main__":
    tape_cli(__doc__, verified_csv, rebuild, SHA256)
