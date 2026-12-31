"""Reconstruct the pinned Pyth Core BTC/USD and ETH/USD event tape on Base."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import time
import urllib.request
from datetime import date
from pathlib import Path

TAPE = Path(__file__).resolve().parents[1] / "data" / "pyth_base.csv.gz"
SHA256 = "45e1ff738bbbe6f310a00ed2e4985fca6b105949c8867c5f3074db778bbd9f21"  # uncompressed canonical CSV
STARTS = {"2025-10-03": 36330127, "2025-10-10": 36632527,
          "2025-10-11": 36675727, "2025-10-17": 36934927}
HOLDOUT = {f"2025-10-{d}": STARTS["2025-10-17"] + 43200 * (d - 17) for d in range(20, 27)}
PROXY = "0x8250f4af4b972684f7b336503e2d6dfedeb1487a"
EVENT = "0xd06a6b7f4918494b3719217d1802786c1f5112a6c1d88fe2cfec00b4584f6aec"
FEEDS = {
    "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43": "BTC",
    "0xff61491a931112ddf1bd8147cd1b641375f79f5825126d665480874634fd0ace": "ETH",
}
COLUMNS = ("date", "block", "block_time", "tx_index", "log_index", "transaction", "asset",
           "publish_time", "price_e8", "conf_e8")


def get_logs(url, start, end):
    params = {"address": PROXY, "fromBlock": hex(start), "toBlock": hex(end),
              "topics": [EVENT, list(FEEDS)]}
    query = {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [params]}
    request = urllib.request.Request(url, data=json.dumps(query).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.load(response)
    if "error" in result:
        raise ValueError(result["error"])
    time.sleep(0.5)
    return result["result"]


def decode(row, day, first):
    if row.get("removed") or row["address"].lower() != PROXY or row["topics"][0] != EVENT:
        raise ValueError("Unexpected or removed event")
    asset = FEEDS[row["topics"][1]]
    data = bytes.fromhex(row["data"][2:])
    if len(data) != 96:
        raise ValueError("Invalid PriceFeedUpdate length")
    pub, price, conf = (int.from_bytes(data[i:i + 32], "big") for i in (0, 32, 64))
    block, tx, log = (int(row[k], 16) for k in ("blockNumber", "transactionIndex", "logIndex"))
    # These Base blocks are two seconds apart. The first block of each day is at 00:00:01.
    midnight = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
    stamp = midnight + 1 + 2 * (block - first)
    if "blockTimestamp" in row and int(row["blockTimestamp"], 16) != stamp:
        raise ValueError("Unexpected Base block time")
    # Published seconds can run ahead of the block clock. Preserve both fields verbatim.
    if not (midnight <= stamp < midnight + 86400 and 0 < pub < 2**64
            and 0 < price < 2**63 and conf < 2**64):
        raise ValueError("Invalid block or Pyth data")
    return (day, block, stamp, tx, log, row["transactionHash"], asset, pub, price, conf)


def canonical(fetch, chunk, days=None):
    if days is None:
        days = STARTS | HOLDOUT
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(COLUMNS)
    for day, first in days.items():
        previous = {}
        last = (-1, -1, -1)
        for start in range(first, first + 43200, chunk):
            end = min(first + 43200, start + chunk) - 1
            rows = [decode(r, day, first) for r in fetch(start, end)]
            for row in sorted(rows):
                _, block, _, tx, log, _, asset, pub, _, _ = row
                if not start <= block <= end or (block, tx, log) <= last:
                    raise ValueError("Out-of-range or duplicate log")
                if pub <= previous.get(asset, 0):
                    raise ValueError("Publication seconds must increase strictly within each feed")
                last = block, tx, log
                previous[asset] = pub
                writer.writerow(row)
    return output.getvalue().encode("ascii")


def verify(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Pyth tape differs from the pinned event history")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", help="Refetch from a Base archive RPC. Default checks the bundled tape offline.")
    parser.add_argument("--chunk", type=int, default=7200, metavar="BLOCKS")
    parser.add_argument("--csv", type=Path, help="Export verified, decompressed events")
    args = parser.parse_args()
    if not 1 <= args.chunk <= 43200:
        parser.error("--chunk must be between 1 and 43200")
    if args.rpc:
        data = verify(canonical(lambda start, end: get_logs(args.rpc, start, end), args.chunk))
        TAPE.write_bytes(gzip.compress(data, mtime=0))
    else:
        data = verify(gzip.decompress(TAPE.read_bytes()))
    if args.csv:
        args.csv.write_bytes(data)
    print(f"Verified {len(data.splitlines()) - 1:,} events, CSV SHA-256 {SHA256}")
