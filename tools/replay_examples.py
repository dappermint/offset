"""Export the matched ETH/BTC inputs for Lean and the six illustrated site examples."""
import argparse
import csv
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
from oracle_selection import decisions
from pyth_reversal_data import verified_csv
from reversal import events_by_day, load_fit, logit, probability, rows

# ETH transaction prefixes, selected for contrast. Do not score models on this selection.
PICKS = ("73814612", "071f785d", "17583504", "925badd1", "6b98cd58", "2d540b1a")


def extract():
    models = load_fit()["models"]
    examples = {}
    full = []
    for day, events in events_by_day(verified_csv()):
        matches = {r.tx: r for r in rows(day, events) if r.result is not None}
        btc = {e.pub: e for e in events if e.asset == "BTC"}
        eth = [e for e in events if e.asset == "ETH"]
        for t in decisions(events, "transaction"):
            r = matches.pop(t.eth.tx, None)
            if r is None:
                continue
            target = btc[r.eth_pub]
            values = [t.eth0.price, t.eth.price, t.btc0.price, target.price, r.result]
            full.append(values)
            key = t.eth.tx[2:10]
            if key in PICKS:
                if key in examples or target.block <= t.eth.block:
                    raise ValueError("Ambiguous selection or same-block update")
                first = next(e for e in eth if e.pub >= t.btc0.pub)
                examples[key] = {
                    "published": r.eth_pub, "btcPublished": t.btc0.pub,
                    "ethTx": r.tx, "btcTx": r.matched_tx,
                    "ticks": values[:4],
                    "earlierETH": first.price if first.pub < t.eth0.pub else None,
                    "direct": round(probability(logit(r, models["direct"])), 6),
                    "history": round(probability(logit(r, models["history"])), 6),
                    "label": r.result,
                }
        if matches:
            raise ValueError("Unresolved transaction")
    if len(full) != 6413 or sum(r[-1] == 1 for r in full) != 2016:
        raise ValueError("The matched sample changed")
    return [examples[k] for k in PICKS], full


def tsv(values):
    buf = io.StringIO()
    csv.writer(buf, delimiter="\t", lineterminator="\n").writerows(values)
    return buf.getvalue()


def provenance(examples):
    lines = [
        "# Six ETH/BTC updates on Base",
        "",
        "Each row corresponds to the same line in [examples.tsv](examples.tsv). "
        "The two Pyth prices have the same publication second. The BTC update reached "
        "Base in a later block. The gap compares publication times **before** that BTC "
        "update. It does not measure transmission time.",
        "",
        "Prices are USD multiplied by 100,000,000. These six cases were hand-picked "
        "from 6,413 matches between 24 November 2025 and 18 January 2026.",
        "",
        "| Row | Published (UTC) | Gap | Transactions | Outcome |",
        "|---:|---|---:|---|---|",
    ]
    for i, row in enumerate(examples, 1):
        date = datetime.fromtimestamp(row["published"], timezone.utc)
        gap = row["published"] - row["btcPublished"]
        links = " · ".join(f"[{a}](https://basescan.org/tx/{row[a.lower() + 'Tx']})"
                           for a in ("ETH", "BTC"))
        label = ("Agreement", "Reversal", "Tie")[row["label"]]
        lines.append(f"| {i} | {date:%Y-%m-%d %H:%M:%S} | {gap}s | {links} | {label} |")
    return "\n".join(lines) + "\n"


def check_examples(examples):
    if len(examples) != len(PICKS):
        raise ValueError("Wrong number of examples")
    for key, row in zip(PICKS, examples):
        a, b, c, d = row["ticks"]
        delta = b * c - a * d
        label = 2 if delta == 0 else int((b - a) * delta < 0)
        if min(a, b, c, d) <= 0 or a == b or label != row["label"] or row["ethTx"][2:10] != key:
            raise ValueError("Invalid case " + key)
    return tsv([(*row["ticks"], row["label"]) for row in examples])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check curated cases without the tape")
    parser.add_argument("--all", type=Path, help="Export all matched rows from the pinned Pyth tape")
    args = parser.parse_args()
    json_path = ROOT / "examples/replay.json"
    lean_path = ROOT / "lean/examples.tsv"
    if not args.check or args.all:
        examples, full = extract()
        if args.all:
            args.all.parent.mkdir(parents=True, exist_ok=True)
            args.all.write_text(tsv(full))
            print(f"Exported {len(full):,} matches")
    else:
        examples = json.loads(json_path.read_text())
    files = {
        json_path: json.dumps(examples, indent="\t") + "\n",
        lean_path: check_examples(examples),
        ROOT / "lean/CASES.md": provenance(examples),
    }
    for path, data in files.items():
        if args.check:
            if path.read_text() != data:
                raise ValueError(f"Stale fixture {path.name}")
        else:
            path.write_text(data)
    print(f"Checked {len(examples)} illustrated cases")
