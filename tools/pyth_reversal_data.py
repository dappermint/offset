"""Verify or reconstruct Base Pyth events from 24 November 2025 to 18 January 2026 inclusive."""
import gzip
from datetime import date, timedelta
from pathlib import Path

if __package__:
    from .pyth_test_data import TEST_DAYS, rebuild_tape, tape_cli, verify
else:
    from pyth_test_data import TEST_DAYS, rebuild_tape, tape_cli, verify

TAPE = Path(__file__).resolve().parents[1] / "data" / "pyth_reversal.csv.gz"
SHA256 = "c114802c2b85247252164e28d36b3611c8be2bdc91d1e70985ecb4e8a59d74bd"  # uncompressed canonical CSV
FIRST = date(2025, 11, 24)
FIRST_BLOCK = TEST_DAYS["2025-11-23"] + 43200
DAYS = {(FIRST + timedelta(days=i)).isoformat(): FIRST_BLOCK + 43200 * i for i in range(56)}


def verified_csv():
    """Read and verify the packaged event tape without network access."""
    return verify(gzip.decompress(TAPE.read_bytes()), SHA256)


def rebuild(rpc, chunk):
    return rebuild_tape(rpc, chunk, DAYS, SHA256, TAPE, "pyth_reversal")


if __name__ == "__main__":
    tape_cli(__doc__, verified_csv, rebuild, SHA256)
