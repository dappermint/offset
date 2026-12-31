"""Offline boundary, decision-time and score checks for conditional.py."""
import math
import unittest
from datetime import date

from conditional import (Case, Event, cases, loss, models, predictors, radius, select,
                         training, volatility)
from oracle_selection import Trial


class ConditionalTest(unittest.TestCase):
    day = "2025-10-20"

    def setUp(self):
        start = (date.fromisoformat(self.day) - date(1970, 1, 1)).days * 86400
        self.btc = [Event("BTC", i, str(i), start + i, 10000) for i in range(1, 10)]
        self.eth0 = Event("ETH", 10, "e0", start + 6, 10000)
        self.eth = Event("ETH", 11, "e1", start + 12, 10010)
        self.target = Event("BTC", 11, "b1", start + 12, 10020)
        self.prefix = self.btc + [self.eth0, self.eth]

    def test_past_only(self):
        [before] = cases(self.day, self.prefix, "transaction")
        [after] = cases(self.day, self.prefix + [self.target], "transaction")
        self.assertEqual(before.x, after.x)
        self.assertEqual(before.x, (1.0, math.sqrt(3), math.sqrt(6), 0, 10, 5))
        self.assertIsNone(before.sign)
        self.assertEqual((after.btc, after.sign), (20, -1))
        self.assertFalse(list(cases(self.day, self.prefix + [self.target], "block")))
        self.assertEqual(after.x[4], radius(after.x, models()["fixed"]))

    def test_exact_second_or_no_label(self):
        later = Event("BTC", 12, "b", self.eth.pub + 1, 11050)
        [row] = cases(self.day, self.prefix + [later], "transaction")
        self.assertIsNone(row.btc)
        self.assertIsNone(row.sign)
        tie = Event("BTC", 12, "b", self.eth.pub, self.eth.price)
        [row] = cases(self.day, self.prefix + [tie], "block")
        self.assertEqual(row.sign, 0)

    def test_warmup_and_rolling_volatility(self):
        self.assertFalse(list(cases(self.day, self.prefix[1:], "transaction")))
        history = volatility(self.prefix + [self.target])
        self.assertEqual(history[self.btc[-1].pub], 0)
        self.assertAlmostEqual(history[self.target.pub], 20 / math.sqrt(10))
        trial = Trial(self.eth0, self.btc[0], self.eth, 0)
        self.assertEqual(predictors(trial, 1)[-1], 10)

    def test_loss_and_tied_scores(self):
        self.assertAlmostEqual(loss(10, 8), 1.9)
        self.assertAlmostEqual(loss(8, 10), .1)
        rows = [Case(self.day, str(i), (1, 1, 1, 1, 2, 2), None, None, None) for i in range(41)]
        self.assertEqual(select(rows, [1] * 41, 5), [0, 1])

    def test_prior_sample_only(self):
        rows = training()
        self.assertEqual(len(rows), 2984)
        self.assertEqual(max(row.day for row in rows), "2025-10-26")
        self.assertTrue(all(c.spot is None for c in rows))


if __name__ == "__main__":
    unittest.main()
