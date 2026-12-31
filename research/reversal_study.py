"""Score frozen reversal estimates. Requires the two pinned tapes for 24 Nov to 18 Jan."""
import argparse
import csv
import io
import math
from dataclasses import dataclass
from pathlib import Path

from reversal import HERE, TIE, events_by_day, load_fit, logit, probability, rows

RESULTS = HERE / "reversal_results.csv"
FIELDS = ["unit", "period", "source", "model", "eligible", "scored", "reversals", "ties",
          "mean_probability", "brier", "log_loss", "calls_1", "wrong_1", "calls_5", "wrong_5",
          "calls_10", "wrong_10", "ties_5", "expected_5", "common_direct_5", "both_wrong_5",
          "eligible_top5", "eligible_top5_scored", "eligible_top5_wrong", "eligible_top5_ties",
          "frozen_calls", "frozen_scored", "frozen_wrong", "frozen_ties"]


@dataclass(slots=True)
class Prediction:
    day: str
    tx: str
    matched_tx: str
    result: int | None
    proxy: int | None
    scores: dict
    history: tuple = ()


def predict(row, models):
    return Prediction(row.day, row.tx, row.matched_tx, row.result, row.proxy,
                      {name: logit(row, model) for name, model in models.items()},
                      row.features[-4:] if row.result is not None else ())


def proper_scores(z, labels):
    """Scores for strict reversal against all other outcomes, including ratio ties."""
    n = len(labels)
    total = brier = cross_entropy = 0.0
    for value, label in zip(z, labels, strict=True):
        p = probability(value)
        y = int(label == 1)
        total += p
        brier += (p - y) ** 2
        cross_entropy += max(0.0, value) - y * value + math.log1p(math.exp(-abs(value)))
    return [round(t / n, 9) for t in (total, brier, cross_entropy)]


def policy_counts(selected, labels):
    outcomes = [labels[i] for i in selected if labels[i] is not None]
    return [len(selected), len(outcomes), outcomes.count(1), outcomes.count(TIE)]


def compare(writer, unit, period, sample, fit, audit=None):
    """Use the same selected volume for every ranking within a label source."""
    models = fit["models"]
    ranks = {}
    for source in ("Pyth", "proxy"):
        labels = [p.result if source == "Pyth" else p.proxy for p in sample]
        matched = [i for i, y in enumerate(labels) if y is not None]
        y = [labels[i] for i in matched]
        n = len(matched)
        if not n:
            raise ValueError("No scoreable decisions")
        common = [len(sample), n, y.count(1), y.count(TIE)]
        prior = fit["prevalence"]
        constant = math.log(prior / (1 - prior))
        writer.writerow([unit, period, source, "prevalence", *common, *proper_scores([constant] * n, y)]
                        + [""] * (len(FIELDS) - 11))
        for name in ("direct", *(m for m in models if m != "direct")):
            z = [p.scores[name] for p in sample]
            # Stable sort preserves transaction order within exact risk ties.
            order = sorted(range(len(sample)), key=z.__getitem__)
            eligible_top = order[:len(sample) // 20]
            ordered = [i for i in order if labels[i] is not None]
            if audit is not None and source == "Pyth":
                ranks[name] = {i: k for k, i in enumerate(ordered, 1)}
            top = ordered[:n // 20]
            if name == "direct":
                direct = set(top)
            shared = direct.intersection(top)
            cutoff = models[name]["cutoff"]
            frozen = [i for i, value in enumerate(z) if value <= cutoff]
            fields = [unit, period, source, name, *common, *proper_scores([z[i] for i in matched], y)]
            for denominator in (100, 20, 10):
                chosen = ordered[:n // denominator]
                fields.extend((len(chosen), sum(labels[i] == 1 for i in chosen)))
            fields.extend((sum(labels[i] == TIE for i in top),
                           round(sum(probability(z[i]) for i in top), 6),
                           len(shared), sum(labels[i] == 1 for i in shared)))
            fields.extend(policy_counts(eligible_top, labels))
            fields.extend(policy_counts(frozen, labels))
            writer.writerow(fields)
    if audit is not None:
        for i, p in enumerate(sample):
            if p.result is not None:
                audit.writerow([unit, p.day, p.tx, p.matched_tx, p.result,
                                *(round(v, 10) for v in p.history),
                                *(v for m in models for v in (round(probability(p.scores[m]), 10),
                                                            ranks[m][i]))])


def evaluate(audit_path=None):
    from btc_reversal_data import prices
    from pyth_reversal_data import DAYS, verified_csv

    fit = load_fit()
    data = verified_csv()
    output, detail = io.StringIO(), io.StringIO()
    writer, audit = (csv.writer(f, lineterminator="\n") for f in (output, detail))
    writer.writerow(FIELDS)
    audit.writerow(["unit", "day", "eth_tx", "btc_tx", "outcome",
                    "aligned_eth_asinh_bp", "eth_span", "aligned_btc_asinh_bp", "btc_span",
                    *(m + suffix for m in fit["models"] for suffix in ("_risk", "_rank"))])
    for unit in ("transaction", "block"):
        sample = []
        for day, (event_day, events), (spot_day, tape) in zip(
                DAYS, events_by_day(data), prices(), strict=True):
            if day != event_day or day != spot_day or not "2025-11-24" <= day <= "2026-01-18":
                raise ValueError("Misaligned or overlapping test dates")
            sample.extend(predict(row, fit["models"]) for row in rows(day, events, unit, tape))
        print(f"{unit}: {len(sample):,} eligible", flush=True)
        compare(writer, unit, "all", sample, fit, audit)
        for i in range(0, 56, 7):
            week = list(DAYS)[i:i + 7]
            weekly = [p for p in sample if week[0] <= p.day <= week[-1]]
            compare(writer, unit, week[0], weekly, fit)
        del sample
    if audit_path:
        audit_path.write_text(detail.getvalue())
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--audit", type=Path, help="Export matched Pyth predictions and transaction hashes.")
    args = parser.parse_args()
    output = evaluate(args.audit)
    if args.check:
        if output != RESULTS.read_text():
            raise ValueError("Reversal results changed")
        print(f"Verified {RESULTS.name}")
    else:
        RESULTS.write_text(output)
