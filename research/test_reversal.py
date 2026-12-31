"""Offline checks of event order, signed labels, feature history and risk scoring."""
import csv
import io
import math
import unittest
from datetime import date

from oracle_selection import Event
from reversal import TIE, history, load_fit, outcome, probability, rows
from reversal_study import FIELDS, Prediction, compare, predict, proper_scores


class ReversalTest(unittest.TestCase):
    day = "2025-12-01"

    def setUp(self):
        start = (date.fromisoformat(self.day) - date(1970, 1, 1)).days * 86400
        self.btc = [Event("BTC", i, str(i), start + i, 10000) for i in range(1, 10)]
        self.eth = [Event("ETH", 10, "a", start + 6, 10000),
                    Event("ETH", 11, "b", start + 12, 10010)]
        self.before = self.btc + self.eth
        self.after = Event("BTC", 11, "c", start + 12, 10011)

    def test_cross_products(self):
        self.assertEqual(outcome(100, 102, 200, 205), 1)
        self.assertEqual(outcome(100, 102, 200, 204), TIE)
        self.assertEqual(outcome(100, 98, 200, 195), 1)
        self.assertEqual(outcome(100, 98, 200, 203), 0)
        self.assertEqual(outcome(100, 98, 200, 197), 0)
        with self.assertRaises(ValueError):
            outcome(100, 100, 200, 190)

    def test_no_lookahead(self):
        [a] = rows(self.day, self.before)
        [b] = rows(self.day, self.before + [self.after], tape=[(100,)] * 14)
        self.assertEqual(a.features, b.features)
        self.assertEqual(a.x, b.x)
        models = load_fit()["models"]
        self.assertEqual(predict(a, models).scores, predict(b, models).scores)
        self.assertEqual((a.result, b.result, b.proxy), (None, 1, 0))
        self.assertEqual(b.features[5], .5)
        self.assertFalse(list(rows(self.day, self.before + [self.after], "block")))

    def test_warmup_flat_and_missing(self):
        self.assertFalse(list(rows(self.day, self.before[1:])))
        self.assertFalse(list(rows(self.day, self.before[:-1] + [
            Event("ETH", 11, "b", self.after.pub, 10000)])))
        [r] = rows(self.day, self.before + [Event("BTC", 12, "d", self.after.pub + 1, 9000)])
        self.assertIsNone(r.result)
        self.assertEqual(r.matched_tx, "")

    def test_history_clipped_at_prior_mark(self):
        last = Event("BTC", 10, "a", 8, 10005)
        stamps = [1, 4, 8, 11]
        prices = {1: 4500, 4: 10000, 8: 10005, 11: 8000}
        self.assertEqual(history(stamps, prices, 3, last, 11, -1), (-math.asinh(5), .5))
        self.assertEqual(history(stamps, prices, 5, last, 11, 1), (0, 0))
        self.assertEqual(history(stamps, prices, 9, last, 11, 1), (0, 0))

    def test_loss_and_ties(self):
        self.assertEqual(probability(-1000), 0)
        self.assertEqual(probability(1000), 1)
        mean, brier, loss = proper_scores([0, 0, 0], [TIE, 1, 0])
        self.assertEqual((mean, brier), (.5, .25))
        self.assertAlmostEqual(loss, math.log(2))
        self.assertEqual(proper_scores([-1000], [1])[2], 1000)

    def test_selection_ignores_match_status_until_scoring(self):
        fit = {"prevalence": .2, "models": {"direct": {"cutoff": -1}}}
        sample = [Prediction(self.day, str(i), "", None if i < 2 else int(i == 2),
                             0, {"direct": -1}) for i in range(42)]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(FIELDS)
        compare(writer, "transaction", "all", sample, fit)
        r = next(r for r in csv.DictReader(io.StringIO(output.getvalue()))
                 if r["source"] == "Pyth" and r["model"] == "direct")
        self.assertEqual((r["eligible_top5"], r["eligible_top5_scored"]), ("2", "0"))
        self.assertEqual((r["calls_5"], r["wrong_5"], r["frozen_calls"]), ("2", "1", "42"))


if __name__ == "__main__":
    unittest.main()
