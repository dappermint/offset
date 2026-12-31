"""Fetch missing reversal study data or verify it offline. Use --all for earlier studies."""
import argparse
import gzip
import hashlib
import json
import struct

if __package__:
    from . import btc_reversal_data, btc_test_data, data, pyth_base, pyth_reversal_data, pyth_test_data
else:
    import btc_reversal_data
    import btc_test_data
    import data
    import pyth_base
    import pyth_reversal_data
    import pyth_test_data


def missing(path, args):
    if path.is_file():
        return False
    if args.check:
        scope = "--all " if args.all else ""
        raise ValueError(f"Missing {path.name}. Run python3 tools/fetch_study.py {scope}--rpc <Base URL>")
    print(f"Building {path.name} (rerun to resume)...", flush=True)
    return True


def pyth(args, module, days, cache):
    if missing(module.TAPE, args):
        pyth_test_data.rebuild_tape(args.rpc, args.chunk, days, module.SHA256, module.TAPE, cache)
    else:
        raw = gzip.decompress(module.TAPE.read_bytes())
        if hashlib.sha256(raw).hexdigest() != module.SHA256:
            raise ValueError(f"{module.TAPE.name} differs from the pinned CSV")
    print(f"Verified {module.TAPE.name}", flush=True)


def btc(args, days, manifest, tape):
    missing(tape, args)
    btc_test_data.verified_tape(days, manifest, tape)
    print(f"Verified {tape.name}", flush=True)


def markets(args):
    # Rebuild one day at a time so a partial checkout never needs the other archives.
    spec = json.loads((data.DATA / "sources.json").read_text())
    if (spec["columns"] != list(data.PAIRS) or spec["rows"] != data.SECONDS
            or tuple(spec["days"]) != data.DAYS):
        raise ValueError("Unexpected market dates, columns or row count")
    for day, entry in spec["days"].items():
        tape = data.DATA / f"{day}.bin"
        build = missing(tape, args)
        if build:
            data.CACHE.mkdir(exist_ok=True)
            columns, sources = zip(*(data.series(day, pair) for pair in data.PAIRS))
            if list(sources) != entry["inputs"]:
                raise ValueError(f"Unexpected market sources for {day}")
            raw = b"".join(struct.pack("<III", *row) for row in zip(*columns, strict=True))
        else:
            raw = tape.read_bytes()
        if tape.name != entry["file"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"{tape.name} differs from sources.json")
        if build:
            tape.write_bytes(raw)
        print(f"Verified {tape.name}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="Verify existing files offline")
    action.add_argument("--rpc", help="Base archive RPC URL for missing Pyth events")
    parser.add_argument("--chunk", type=int, default=7200, metavar="BLOCKS", help="Blocks per request (default 7200)")
    parser.add_argument("--all", action="store_true", help="Include training data and earlier studies")
    args = parser.parse_args()
    if not 1 <= args.chunk <= 43200:
        parser.error("--chunk must be between 1 and 43200")
    try:
        pyth(args, pyth_reversal_data, pyth_reversal_data.DAYS, "pyth_reversal")
        btc(args, btc_reversal_data.DAYS, btc_reversal_data.MANIFEST, btc_reversal_data.TAPE)
        if args.all:
            pyth(args, pyth_test_data, pyth_test_data.TEST_DAYS, "pyth_fresh")
            btc(args, btc_test_data.DAYS, btc_test_data.MANIFEST, btc_test_data.TAPE)
            pyth(args, pyth_base, pyth_base.STARTS | pyth_base.HOLDOUT, "pyth_base")
            btc(args, sorted(pyth_base.HOLDOUT), data.DATA / "btc_holdout.json", data.DATA / "btc_holdout.bin")
            markets(args)
    except (OSError, EOFError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
