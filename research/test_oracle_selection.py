"""Boundary and timing checks for the Pyth replay. Run as a script."""
import unittest

from oracle_selection import Event, decisions, outside, prior_close, score


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.old = [Event("BTC", 1, "a", 10, 10000), Event("ETH", 1, "a", 10, 10000)]
        self.eth = Event("ETH", 2, "b", 12, 10011)
        self.btc = Event("BTC", 2, "c", 12, 10012)

    def test_no_future_data(self):
        prefix = self.old + [self.eth]
        [trial] = decisions(prefix, "transaction")
        self.assertEqual(trial.call, 1)
        self.assertEqual(list(decisions(prefix + [self.btc], "transaction")), [trial])
        self.assertEqual(score(trial, self.btc), (1, 1, 0))
        self.assertEqual(list(decisions(prefix + [self.btc], "block")), [])

    def test_co_updates_and_older_eth_are_ineligible(self):
        for btc in (Event("BTC", 2, "b", 11, 10000), Event("BTC", 2, "before", 12, 10000)):
            self.assertFalse(list(decisions(self.old + [btc, self.eth], "transaction")))

    def test_exact_threshold_and_ties(self):
        for p in (9990, 10010):
            [trial] = decisions(self.old + [Event("ETH", 2, "b", 12, p)], "block")
            self.assertEqual((trial.call, outside(10000, p)), (0, 0))
        [trial] = decisions(self.old + [self.eth], "block")
        self.assertEqual(score(trial, Event("BTC", 3, "c", 12, 10011)), (1, 0, 1))
        with self.assertRaises(ValueError):
            score(trial, Event("BTC", 3, "c", 13, 10011))

    def test_only_final_update_per_block(self):
        last = Event("ETH", 2, "c", 13, 9989)
        [trial] = decisions(self.old + [self.eth, last], "block")
        self.assertEqual((trial.eth0, trial.eth, trial.call), (self.old[1], last, -1))

    def test_closed_candles(self):
        rows = [(123,), (456,)]
        self.assertIsNone(prior_close(rows, 100, 100))
        self.assertEqual(prior_close(rows, 100, 101), 123)
        self.assertEqual(prior_close(rows, 100, 102), 456)
        self.assertIsNone(prior_close(rows, 100, 103))


if __name__ == "__main__":
    unittest.main()
