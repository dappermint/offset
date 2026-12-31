//! An expression is parsed once into postfix instructions. The same program runs
//! on numbers, dual numbers (sensitivities), and intervals (bounds).

const FEEDS: [&str; 3] = ["BTC", "ETH", "SOL"];
const MAX_DEPTH: usize = 32;

#[derive(Debug, Clone, Copy)]
enum Op {
    Add,
    Sub,
    Mul,
    Div,
}

impl Op {
    fn apply(self, a: f64, b: f64) -> Option<f64> {
        let v = match self {
            Self::Add => a + b,
            Self::Sub => a - b,
            Self::Mul => a * b,
            Self::Div => a / b,
        };
        v.is_finite().then_some(v)
    }
}

#[derive(Debug, Clone, Copy)]
enum Step {
    Literal(f64),
    Feed(usize),
    Binary(Op),
}

#[derive(Debug, Clone)]
pub struct Formula {
    code: Vec<Step>,
    used: [bool; 3],
}

impl Formula {
    pub fn dependencies(&self) -> [bool; 3] {
        self.used
    }

    fn run<T: Copy + Default>(
        &self,
        literal: impl Fn(f64) -> T,
        feed: impl Fn(usize) -> Option<T>,
        mut combine: impl FnMut(Op, T, T) -> Option<T>,
    ) -> Option<T> {
        // A pending left operand requires one nested call in Parser::expr.
        let mut stack = [T::default(); MAX_DEPTH + 1];
        let mut n = 0;
        for &step in &self.code {
            let v = match step {
                Step::Literal(x) => literal(x),
                Step::Feed(i) => feed(i)?,
                Step::Binary(op) => {
                    n -= 2;
                    combine(op, stack[n], stack[n + 1])?
                }
            };
            stack[n] = v;
            n += 1;
        }
        debug_assert_eq!(n, 1);
        Some(stack[0])
    }

    /// Prices and derivatives are always ordered BTC, ETH, SOL.
    pub fn eval(&self, p: [f64; 3]) -> f64 {
        self.run(|x| x, |i| p[i].is_finite().then_some(p[i]), Op::apply)
            .unwrap_or(f64::NAN)
    }

    /// Forward-mode differentiation. Any invalid intermediate fails the gradient.
    pub fn gradient(&self, p: [f64; 3]) -> [f64; 3] {
        self.run(
            |x| (x, [0.; 3]),
            |i| {
                let mut d = [0.; 3];
                d[i] = 1.;
                p[i].is_finite().then_some((p[i], d))
            },
            |op, (a, da), (b, db)| {
                let y = op.apply(a, b)?;
                let d = std::array::from_fn(|i| match op {
                    Op::Add => da[i] + db[i],
                    Op::Sub => da[i] - db[i],
                    Op::Mul => da[i] * b + a * db[i],
                    Op::Div => (da[i] - y * db[i]) / b,
                });
                d.iter().all(|x| x.is_finite()).then_some((y, d))
            },
        )
        .map_or([f64::NAN; 3], |(_, d)| d)
    }

    /// Conservative syntactic test on the *unreduced* rational expression.
    /// A bit in a mask means that input may occur in that polynomial. Products
    /// are multi-affine if the two operands use disjoint varying variables.
    /// This does not attempt to cancel any original division guards.
    pub(crate) fn multi_affine(&self, varying: u8) -> bool {
        fn product(a: u8, b: u8) -> Option<u8> {
            (a & b == 0).then_some(a | b)
        }
        self.run(
            |_| (0u8, 0u8),
            |i| Some((varying & (1 << i), 0)),
            |op, (a, b), (c, d)| {
                Some(match op {
                    Op::Add | Op::Sub => (product(a, d)? | product(c, b)?, product(b, d)?),
                    Op::Mul => (product(a, c)?, product(b, d)?),
                    Op::Div => (product(a, d)?, product(b, c)?),
                })
            },
        )
        .is_some()
    }

    /// Enclose all values over the input box, taking parsed f64 literals as exact.
    /// Repeated feed occurrences are treated independently, so a failed bound
    /// (None) need not mean the formula actually has a pole.
    pub fn range(&self, lo: [f64; 3], hi: [f64; 3]) -> Option<(f64, f64)> {
        self.range_guards(lo, hi).map(|(bounds, _)| bounds)
    }

    /// Bit k records the sign of an original divisor in evaluation order.
    /// At most 127 divisions fit in a 256-byte expression.
    pub(crate) fn range_guards(&self, lo: [f64; 3], hi: [f64; 3]) -> Option<((f64, f64), u128)> {
        let mut guards = 0u128;
        let bounds = self.run(
            |x| (x, x),
            |i| {
                let (l, h) = (lo[i], hi[i]);
                (l.is_finite() && h.is_finite() && l <= h).then_some((l, h))
            },
            |op, (a, b), (c, d)| {
                if matches!(op, Op::Div) {
                    if c <= 0. && d >= 0. {
                        return None;
                    }
                    guards = (guards << 1) | u128::from(d < 0.);
                }
                // All four operations attain their extrema at corners when
                // division through zero has been ruled out. Round out by 1 ULP.
                let mut low = f64::INFINITY;
                let mut high = f64::NEG_INFINITY;
                for (x, y) in [(a, c), (a, d), (b, c), (b, d)] {
                    let z = op.apply(x, y)?;
                    low = low.min(z);
                    high = high.max(z);
                }
                let bounds = (low.next_down(), high.next_up());
                (bounds.0.is_finite() && bounds.1.is_finite()).then_some(bounds)
            },
        )?;
        Some((bounds, guards))
    }
}

pub fn parse(text: &str) -> Result<Formula, String> {
    if text.len() > 256 {
        return Err("Formula exceeds 256 bytes".into());
    }
    let mut p = Parser {
        text,
        pos: 0,
        out: Formula {
            code: Vec::new(),
            used: [false; 3],
        },
    };
    p.expr(1, 0)?;
    if p.peek().is_some() {
        return Err(p.error("Expected an operator"));
    }
    Ok(p.out)
}

struct Parser<'a> {
    text: &'a str,
    pos: usize,
    out: Formula,
}

impl Parser<'_> {
    fn error(&self, message: &str) -> String {
        format!("{message} at column {}", self.pos + 1)
    }

    fn current(&self) -> Option<u8> {
        self.text.as_bytes().get(self.pos).copied()
    }

    fn peek(&mut self) -> Option<u8> {
        while self.current().is_some_and(|c| c.is_ascii_whitespace()) {
            self.pos += 1;
        }
        self.current()
    }

    fn digits(&mut self) {
        while matches!(self.current(), Some(b'0'..=b'9')) {
            self.pos += 1;
        }
    }

    fn literal(&mut self) -> Result<(), String> {
        let start = self.pos;
        self.digits();
        if self.current() == Some(b'.') {
            self.pos += 1;
            self.digits();
        }
        let mantissa = &self.text[start..self.pos];
        if matches!(self.current(), Some(b'e' | b'E')) {
            self.pos += 1;
            if matches!(self.current(), Some(b'+' | b'-')) {
                self.pos += 1;
            }
            self.digits();
        }
        let x = self.text[start..self.pos]
            .parse::<f64>()
            .map_err(|_| format!("Invalid number at column {}", start + 1))?;
        if !x.is_finite() || (x == 0. && mantissa.bytes().any(|c| matches!(c, b'1'..=b'9'))) {
            return Err(format!("Number out of range at column {}", start + 1));
        }
        self.out.code.push(Step::Literal(x));
        Ok(())
    }

    fn feed(&mut self) -> Result<(), String> {
        let start = self.pos;
        while self
            .current()
            .is_some_and(|c| c.is_ascii_alphanumeric() || c == b'_')
        {
            self.pos += 1;
        }
        let name = &self.text[start..self.pos];
        let i = FEEDS
            .iter()
            .position(|f| f.eq_ignore_ascii_case(name))
            .ok_or_else(|| format!("Unknown feed {name}. Use BTC, ETH or SOL"))?;
        self.out.used[i] = true;
        self.out.code.push(Step::Feed(i));
        Ok(())
    }

    fn expr(&mut self, min_precedence: u8, depth: usize) -> Result<(), String> {
        if depth > MAX_DEPTH {
            return Err(self.error("Formula nested too deeply"));
        }
        match self.peek() {
            Some(b'(') => {
                self.pos += 1;
                self.expr(1, depth + 1)?;
                if self.peek() != Some(b')') {
                    return Err(self.error("Expected ')'"));
                }
                self.pos += 1;
            }
            Some(sign @ (b'+' | b'-')) => {
                self.pos += 1;
                if sign == b'-' {
                    self.out.code.push(Step::Literal(0.));
                }
                self.expr(3, depth + 1)?;
                if sign == b'-' {
                    self.out.code.push(Step::Binary(Op::Sub));
                }
            }
            Some(b'0'..=b'9' | b'.') => self.literal()?,
            Some(c) if c.is_ascii_alphabetic() => self.feed()?,
            _ => return Err(self.error("Expected a number, feed or '('")),
        }
        loop {
            let (precedence, op) = match self.peek() {
                Some(b'+') => (1, Op::Add),
                Some(b'-') => (1, Op::Sub),
                Some(b'*') => (2, Op::Mul),
                Some(b'/') => (2, Op::Div),
                _ => break,
            };
            if precedence < min_precedence {
                break;
            }
            self.pos += 1;
            self.expr(precedence + 1, depth + 1)?;
            self.out.code.push(Step::Binary(op));
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grammar_and_dependencies() {
        let f = parse(" -(btc + +Eth) / 2 * -.5 + 1e-2 ").unwrap();
        assert_eq!(f.dependencies(), [true, true, false]);
        assert_eq!(f.eval([10., 2., f64::NAN]), 3.01);
        assert_eq!(parse("5 - 8/4/2 - 1").unwrap().eval([0.; 3]), 3.);
        assert_eq!(parse("SOL--1").unwrap().eval([1., 2., 3.]), 4.);
    }

    #[test]
    fn rejects_bad_input_and_bounds_work() {
        for s in [
            "",
            "1(2)",
            "(ETH",
            "ETH)",
            "btc.sol",
            "2BTC",
            "ETH *",
            "Solana",
            "BTC + 🦀",
            "1..2",
            ".",
            "1e",
            "NaN",
            "Inf",
            "1e500",
            "1e-500",
        ] {
            assert!(parse(s).is_err(), "{s}");
        }
        assert!(parse(&"0".repeat(257)).is_err());
        assert!(parse(&format!("{}1", "-".repeat(MAX_DEPTH + 1))).is_err());
        assert_eq!(
            parse(&format!("{}1", "-".repeat(MAX_DEPTH)))
                .unwrap()
                .eval([0.; 3]),
            1.
        );
        assert_eq!(
            parse(&format!("{}1", "1+".repeat(127)))
                .unwrap()
                .eval([0.; 3]),
            128.
        );
    }

    #[test]
    fn invalid_intermediate_cannot_disappear() {
        for s in ["1/(BTC/0)", "1/(1e300*1e300)", "0/(ETH-1)", "1/SOL"] {
            let f = parse(s).unwrap();
            let p = [1., 1., f64::INFINITY];
            assert!(f.eval(p).is_nan());
            assert!(f.gradient(p).iter().all(|x| x.is_nan()));
            assert!(f.range(p, p).is_none());
        }
    }

    #[test]
    fn derivative_matches_product_and_quotient_rule() {
        let f = parse("ETH * SOL / BTC - SOL + ETH * ETH").unwrap();
        assert_eq!(f.gradient([4., 2., 8.]), [-1., 6., -0.5]);
        assert_eq!(parse("ETH/ETH").unwrap().gradient([1.; 3]), [0.; 3]);
    }

    #[test]
    fn bounds_include_endpoints_and_round_outwards() {
        let f = parse("(-BTC * ETH + 1) / SOL").unwrap();
        let lo = [-3., 4., -4.];
        let hi = [2., 5., -2.];
        let (a, b) = f.range(lo, hi).unwrap();
        assert!(a < -8. && b > 4.5);
        for x in [-3., 0., 2.] {
            for y in [4., 5.] {
                for z in [-4., -3., -2.] {
                    let v = f.eval([x, y, z]);
                    assert!(a <= v && v <= b);
                }
            }
        }
        assert!(f.range(hi, lo).is_none());
        assert!(f.range(lo, [2., 5., 0.]).is_none());
        assert!(parse("1/(BTC-2)")
            .unwrap()
            .range([1.; 3], [3.; 3])
            .is_none());
    }
}
