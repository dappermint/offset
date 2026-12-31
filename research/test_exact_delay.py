# /// script
# requires-python = ">=3.10"
# dependencies = ["sympy==1.14.0"]
# ///
"""Run with uv run research/test_exact_delay.py."""
import unittest
from decimal import Decimal, localcontext

from exact_delay import Edge, Rational, component, delay, parse


def unit(expression):
    return parse(expression, prices={"BTC": "1"})


class ExactDelayTest(unittest.TestCase):
    def test_ratio_and_initial_error(self):
        market = parse("ETH / BTC")
        interval = component(market, Rational(101, 100))
        edge = Edge(Rational(101, 100), Rational(101, 100), True)
        self.assertEqual((interval.down, interval.up, interval.first), (edge,) * 3)
        for cost in [0, 2, 51]:
            lo, hi = delay(market, initial=cost)
            self.assertLess(lo, Rational(50 - cost, 10))
            self.assertGreater(hi, Rational(50 - cost, 10))
            self.assertLess(hi - lo, Rational(1, 10**29))

    def test_basket_against_closed_form(self):
        for weight in ["0.03", "0.003"]:
            market = parse(f"ETH + {weight} * BTC")
            lo, hi = delay(market)
            with localcontext() as ctx:
                ctx.prec = 80
                part = Decimal(weight) * Decimal("102858.15")
                w = part / (part + Decimal("3474.19"))
                expected = ((Decimal(".005").exp() - 1) / w + 1).ln() * 1000
            exact = Rational(*expected.as_integer_ratio())
            self.assertLess(lo, exact)
            self.assertLess(exact, hi)
            self.assertLess(hi - lo, Rational(1, 10**29))

    def test_stationary_quote_has_finite_radius(self):
        # F'(1)=0. F drops below 1/2 just beyond z = 1 + sqrt(1/2).
        edge = component(unit("BTC * (2 - BTC)"), 2).first
        self.assertTrue(edge.closed)
        self.assertLessEqual((edge.lo - 1)**2, Rational(1, 2))
        self.assertGreaterEqual((edge.hi - 1)**2, Rational(1, 2))

    def test_even_contact_and_nonmonotone_excursion(self):
        # The maximum at 2 only touches the upper bound for M=2.
        market = unit("2 - (BTC - 2) * (BTC - 2)")
        self.assertGreater(component(market, 2).up.lo, 3)
        # For M=1.5 the same graph leaves and then re-enters the price band.
        self.assertLess(component(market, Rational(3, 2)).up.hi, 2)

    def test_holes_and_ties(self):
        for expr in ["(BTC-2)/(BTC-2)", "1/(1/(BTC-2))+3", "0/((BTC-2)*(BTC-2)) + 1"]:
            self.assertEqual(component(unit(expr), 2).first, Edge(2, 2, False))
        # Value BTC, but only the up side has a hole at the threshold.
        result = component(unit("BTC*(BTC-2)/(BTC-2)"), 2)
        self.assertTrue(result.down.closed)
        self.assertFalse(result.up.closed)
        self.assertEqual(result.first, Edge(2, 2, False))
        self.assertEqual(delay(unit("BTC/BTC")), (None, None))

    def test_parser_and_domain(self):
        self.assertEqual(unit("(-btc + 5e1) / 2").quote, Rational(49, 2))
        for expr in ["BTC/(BTC-1)", "BTC/0", "-BTC", "BTC**2", "BTC[1]", "btc()", "0x11",
                     "BTC OR ETH", "BTC - BTC", "1e99999999", "+".join(["BTC"] * 13)]:
            with self.assertRaises(ValueError, msg=expr):
                unit(expr)
        with self.assertRaises(ValueError):
            delay(unit("BTC"), speed=0)


if __name__ == "__main__":
    unittest.main()
