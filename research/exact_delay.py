# /// script
# requires-python = ">=3.10"
# dependencies = ["sympy==1.14.0"]
# ///
"""Independent single-feed reference. See exact_delay.md for the argument."""
import argparse
import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from fractions import Fraction

from sympy import Poly, QQ, Rational, Symbol, intervals

Z = Symbol("z")
ONE = Poly(1, Z, domain=QQ)
X = Poly(Z, Z, domain=QQ)
NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
TOKEN = re.compile(rf"{NUMBER.pattern}|[A-Za-z]+|[()+*/-]")
BP = 10_000
# The 21:20:16 UTC quote on 10 Oct 2025 with the preceding BTC close carried.
DEFAULTS = {"BTC": "102858.15", "ETH": "3474.19", "SOL": "180.76"}


def number(text):
    """Restricted decimals only, including scientific notation."""
    if len(text) > 40 or NUMBER.fullmatch(text) is None:
        raise ValueError("Expected an unsigned decimal of at most 40 characters")
    if abs(int(text.lower().partition("e")[2] or "0")) > 100:
        raise ValueError("Decimal exponent out of range")
    return Rational(Fraction(text))


@dataclass
class Market:
    num: Poly
    den: Poly
    holes: list[Poly]
    quote: Rational


def parse(formula, leg="BTC", prices=None):
    """Build unsimplified polynomial pairs. Never send user text to SymPy."""
    if len(formula) > 256 or leg not in DEFAULTS:
        raise ValueError("Expected BTC, ETH or SOL and at most 256 characters")
    obs = {name: number(s) for name, s in (prices or DEFAULTS).items()}
    if any(x <= 0 for x in obs.values()):
        raise ValueError("Expected strictly positive prices")
    tokens = []
    pos = 0
    while pos < len(formula):
        if formula[pos].isspace():
            pos += 1
            continue
        match = TOKEN.match(formula, pos)
        if not match:
            raise ValueError(f"Invalid token at column {pos + 1}")
        tokens.append(match.group().upper())
        pos = match.end()
    if tokens.count(leg) > 12 or len(tokens) > 96:
        raise ValueError("Reference solver allows 12 occurrences of the varying feed and 96 tokens")
    tokens.append("")
    i = 0
    holes = []
    precedence = {"+": 1, "-": 1, "*": 2, "/": 2}

    def expression(minimum=1, depth=0):
        nonlocal i
        if depth > 32:
            raise ValueError("Formula nested too deeply")
        tok = tokens[i]
        i += 1
        if tok == "(":
            a, b = expression(1, depth + 1)
            if tokens[i] != ")":
                raise ValueError("Missing closing parenthesis")
            i += 1
        elif tok in ("+", "-"):
            a, b = expression(3, depth + 1)
            if tok == "-":
                a = -a
        elif tok in obs:
            a, b = (X if tok == leg else ONE) * obs[tok], ONE
        else:
            a, b = ONE * number(tok), ONE
        while precedence.get(tokens[i], 0) >= minimum:
            op = tokens[i]
            i += 1
            c, d = expression(precedence[op] + 1, depth + 1)
            if op in ("+", "-"):
                a, b = a * d + (b * c if op == "+" else -b * c), b * d
            elif op == "*":
                a, b = a * c, b * d
            else:
                if c.eval(1) == 0:
                    raise ValueError("An original denominator vanishes at the observation")
                if c.degree() > 0:
                    holes.append(c)
                a, b = a * d, b * c
        return a, b

    num, den = expression()
    if tokens[i]:
        raise ValueError("Expected an operator")
    quote = num.eval(1) / den.eval(1)
    if quote <= 0:
        raise ValueError("Expected a positive observed market price")
    return Market(num, den, holes, quote)


@dataclass(frozen=True)
class Edge:
    """Isolator of the distance factor r >= 1. Lower price side uses z=1/r."""
    lo: Rational
    hi: Rational
    closed: bool


@dataclass(frozen=True)
class Component:
    down: Edge | None
    up: Edge | None
    first: Edge | None


def component(market, multiplier):
    """Exact boundaries for rational M > 1. A missing edge means no finite limit."""
    if not isinstance(multiplier, (Rational, int, Fraction)) or multiplier <= 1:
        raise ValueError("Expected an exact rational multiplier greater than one")
    m = Rational(multiplier)
    a, b = market.num, market.den * market.quote
    polys = [a * m - b, a - b * m, *market.holes]
    inverses = [Poly.from_list(p.all_coeffs()[::-1], Z, domain=QQ) for p in polys]
    # Include r=1 even if every constraint is constant. Joint isolation resolves ties.
    roots = intervals(polys + inverses + [X - 1], inf=1, eps=Rational(1, 10**35))
    first = None
    sides = [None, None]
    for (lo, hi), mult in roots:
        if hi <= 1:
            continue
        stop = {}
        for index, multiplicity in mult.items():
            side, k = divmod(index, len(polys))
            if k >= 2:  # any original zero divisor, even a removable singularity
                stop[side] = False
            elif multiplicity % 2:  # an even contact never exits the price band
                stop.setdefault(side, True)
        if stop and first is None:
            first = Edge(lo, hi, all(stop.values()))
        for side, closed in stop.items():
            if sides[side] is None:
                sides[side] = Edge(lo, hi, closed)
        if all(sides):
            break
    return Component(down=sides[1], up=sides[0], first=first)


def transcendental(x, function, upper):
    """Outward rational bound on exp or ln of rational x."""
    with localcontext() as ctx:
        ctx.prec = 60
        ctx.rounding = ROUND_CEILING if upper else ROUND_FLOOR
        z = Decimal(int(x.p)) / Decimal(int(x.q))
        result = function(z)  # Decimal.ln and exp round to nearest, irrespective of context
        bound = result.next_plus() if upper else result.next_minus()
        return Rational(*bound.as_integer_ratio())


def delay(market, budget=50, speed=10, initial=0):
    """Return rational age bounds in seconds. None means no finite upper endpoint."""
    if any(not isinstance(x, (int, Rational, Fraction)) for x in (budget, speed, initial)):
        raise ValueError("Provide exact rational inputs in log basis points")
    if not (0 < budget <= BP and speed > 0 and initial >= 0):
        raise ValueError("Use 0 < budget <= 10000, speed > 0 and initial >= 0")
    tau = Rational(budget) / BP
    bounds = []
    for upper in (False, True):
        multiplier = transcendental(tau, Decimal.exp, upper)
        if multiplier <= 1:
            raise ValueError("Budget too small for working precision")
        edge = component(market, multiplier).first
        if edge is None:
            bounds.append(None)
            continue
        width = transcendental(edge.hi if upper else edge.lo, Decimal.ln, upper)
        bounds.append((BP * width - Rational(initial)) / Rational(speed))
    return tuple(bounds)


def seconds(value, upper):
    if value is None:
        return "unbounded"
    with localcontext() as ctx:
        ctx.prec = 12
        ctx.rounding = ROUND_CEILING if upper else ROUND_FLOOR
        return str(Decimal(int(value.p)) / Decimal(int(value.q)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("formula")
    cli.add_argument("--leg", choices=DEFAULTS, default="BTC")
    for name, default in DEFAULTS.items():
        cli.add_argument("--" + name.lower(), default=default)
    cli.add_argument("--budget", default="50", help="log bp")
    cli.add_argument("--speed", default="10", help="log bp per second")
    cli.add_argument("--initial", default="0", help="log bp")
    args = cli.parse_args()
    try:
        market = parse(args.formula, args.leg, {k: getattr(args, k.lower()) for k in DEFAULTS})
        lo, hi = delay(market, number(args.budget), number(args.speed), number(args.initial))
    except ValueError as exc:
        cli.error(str(exc))
    if lo is None:
        print("Every finite age allowed under the model")
    elif hi is not None and hi < 0:
        print("No age allowed, including zero")
    else:
        if lo < 0:
            print("Age zero unresolved at working precision")
        else:
            print("Conservative age (s)", seconds(lo, False))
        print("Upper bound (s)", seconds(hi, True))


if __name__ == "__main__":
    main()
