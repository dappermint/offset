"""Verify the eight-week BTCUSDT reversal benchmark or assemble it from pinned archives."""
from datetime import date, timedelta

if __package__:
    from .btc_test_data import DATA, daily_prices, main, verified_tape
else:
    from btc_test_data import DATA, daily_prices, main, verified_tape

DAYS = tuple((date(2025, 11, 24) + timedelta(days=i)).isoformat() for i in range(56))
MANIFEST = DATA / "btc_reversal.json"
TAPE = DATA / "btc_reversal.bin"


def prices():
    """Yield each UTC date and its BTCUSDT closes in integer cents."""
    yield from daily_prices(verified_tape(DAYS, MANIFEST, TAPE), DAYS)


if __name__ == "__main__":
    main(__doc__, DAYS, MANIFEST, TAPE)
