//! Invert a per-feed log-movement envelope into a market-specific age limit.
//! All public monetary inputs are positive binary64 values. The expression
//! denotes real arithmetic on those inputs and the parsed binary64 constants.
use crate::{exp_bound::exp_bounds, formula::Formula};

pub const HORIZON: f64 = 300.;
const RESOLUTION: f64 = 0.000_001;
const BP: f64 = 10_000.;
type Prices = [f64; 3];
type Interval = (f64, f64);

/// Log basis points and log basis points per second, in BTC, ETH, SOL order.
/// To vary a single feed, set both parameters to zero for its peers.
#[derive(Debug, Clone, Copy)]
pub struct Model {
    pub budget: f64,
    pub initial: Prices,
    pub speed: Prices,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Failure {
    Price,
    Direction,
    NonPositive,
    /// A divisor changes sign on the segment from the observation to the
    /// witness. The undefined point is inside the segment, not at its end.
    Domain,
}

#[derive(Clone, Copy, Debug)]
pub struct Witness {
    pub age: f64,
    pub prices: Prices,
    pub reason: Failure,
}

#[derive(Clone, Copy, Debug)]
pub struct Limit {
    /// Every age from zero through this value passed, including the endpoint.
    /// None means no certificate, even at zero. HORIZON means right-censored.
    pub through: Option<f64>,
    /// A counterexample at this age. For a domain failure, the segment to
    /// this point contains an undefined expression. Absence is not proof.
    pub witness: Option<Witness>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Problem {
    InvalidModel,
    InvalidQuote,
    UnresolvedQuote,
    NoDirection,
}

#[derive(Clone, Copy)]
struct Region {
    lo: Prices,
    hi: Prices,
}

impl Region {
    fn corners(&self) -> impl Iterator<Item = Prices> + '_ {
        let mut active = 0;
        for i in 0..3 {
            if self.lo[i] != self.hi[i] {
                active |= 1 << i;
            }
        }
        (0..8).filter(move |k| k & !active == 0).map(|k| {
            std::array::from_fn(|i| {
                if k & (1 << i) == 0 {
                    self.lo[i]
                } else {
                    self.hi[i]
                }
            })
        })
    }
}

impl Model {
    fn valid(&self) -> bool {
        (0.0..=BP).contains(&self.budget)
            && self.budget > 0.
            && self.initial.iter().all(|c| (0.0..=BP).contains(c))
            && self.speed.iter().all(|v| (0.0..=1000.).contains(v))
    }

    // The outer box is used for universal proofs, the inner for counterexamples.
    // Both are centred on the same observed vector, never a future tape value.
    fn regions(&self, x: Prices, age: f64) -> (Region, Region) {
        let mut outer = Region { lo: x, hi: x };
        let mut inner = outer;
        for (i, &price) in x.iter().enumerate() {
            let c = self.initial[i];
            let v = self.speed[i];
            if c == 0. && (v == 0. || age == 0.) {
                continue;
            }
            let travel = v * age;
            let d_hi = ((c + travel.next_up()).next_up() / BP).next_up();
            let d_lo = ((c + travel.next_down()).next_down() / BP)
                .next_down()
                .max(0.);
            // Model caps and 300 s limit give at most 31 log units.
            let big = exp_bounds(d_hi).unwrap().1;
            let small = exp_bounds(d_lo).unwrap().0;
            outer.lo[i] = (price / big).next_down().max(0.);
            outer.hi[i] = (price * big).next_up();
            inner.lo[i] = (price / small).next_up().min(price);
            inner.hi[i] = (price * small).next_down().max(price);
        }
        (outer, inner)
    }
}

#[derive(Clone, Copy)]
enum Direction {
    Up(Interval),
    Down(Interval),
}

struct Test<'a> {
    f: &'a Formula,
    model: Model,
    x: Prices,
    // Inner acceptable output interval for proof, outer for disproof.
    accept: Interval,
    possible: Interval,
    direction: Option<Direction>,
    corners_exact: bool,
    guards: u128,
}

#[derive(Debug)]
enum Verdict {
    Passed,
    Failed(Witness),
    Unknown,
}

impl Test<'_> {
    fn accepts(&self, (lo, hi): Interval) -> bool {
        lo > 0.
            && lo >= self.accept.0
            && hi <= self.accept.1
            && match self.direction {
                None => true,
                Some(Direction::Up((_, m))) => lo > m,
                Some(Direction::Down((m, _))) => hi < m,
            }
    }

    fn violation(&self, p: Prices) -> Option<Failure> {
        let ((low, high), guards) = self.f.range_guards(p, p)?;
        // If the original program were defined on this entire segment,
        // every divisor would be continuous, nonzero and of constant sign.
        if guards != self.guards {
            return Some(Failure::Domain);
        }
        if high <= 0. {
            return Some(Failure::NonPositive);
        }
        if high < self.possible.0 || low > self.possible.1 {
            return Some(Failure::Price);
        }
        match self.direction {
            Some(Direction::Up((m, _))) if high <= m => Some(Failure::Direction),
            Some(Direction::Down((_, m))) if low >= m => Some(Failure::Direction),
            _ => None,
        }
    }

    /// The whole expression must be defined before the corner theorem applies.
    /// Intervals on a finite partition can also resolve nonmonotone formulas.
    fn covers(&self, r: Region, remaining: &mut usize, depth: u8) -> bool {
        if *remaining == 0 {
            return false;
        }
        *remaining -= 1;
        if let Some(range) = self.f.range(r.lo, r.hi) {
            if self.accepts(range) {
                return true;
            }
            if self.corners_exact {
                return r
                    .corners()
                    .all(|p| self.f.range(p, p).is_some_and(|y| self.accepts(y)));
            }
        }
        if depth == 0 {
            return false;
        }
        let i = (0..3)
            .max_by(|&i, &j| {
                let width = |k: usize| (r.hi[k] - r.lo[k]) / self.x[k];
                width(i).total_cmp(&width(j))
            })
            .unwrap();
        let mid = r.lo[i] + 0.5 * (r.hi[i] - r.lo[i]);
        if mid <= r.lo[i] || mid >= r.hi[i] {
            return false;
        }
        let mut left = r;
        let mut right = r;
        left.hi[i] = mid;
        right.lo[i] = mid;
        self.covers(left, remaining, depth - 1) && self.covers(right, remaining, depth - 1)
    }

    fn check(&self, age: f64) -> Verdict {
        let (outer, inner) = self.model.regions(self.x, age);
        if self.covers(outer, &mut 127, 18) {
            return Verdict::Passed;
        }
        for p in inner.corners() {
            if let Some(reason) = self.violation(p) {
                return Verdict::Failed(Witness {
                    prices: p,
                    age,
                    reason,
                });
            }
        }
        // A nonmonotone expression may fail inside and recover by both edges.
        // A missed witness can only give "unknown".
        if !self.corners_exact {
            for k in 1..16 {
                let p = std::array::from_fn(|i| {
                    let mid = inner.lo[i] + (inner.hi[i] - inner.lo[i]) * f64::from(k) / 16.;
                    mid.clamp(inner.lo[i], inner.hi[i])
                });
                if let Some(reason) = self.violation(p) {
                    return Verdict::Failed(Witness {
                        prices: p,
                        age,
                        reason,
                    });
                }
            }
        }
        Verdict::Unknown
    }

    fn search(&self) -> Limit {
        let mut result = Limit {
            through: None,
            witness: None,
        };
        // A logical failure at t remains a failure for every greater age,
        // since the admissible input sets are nested. A numerical Unknown has
        // no such meaning, so keep proof and disproof frontiers separate.
        match self.check(0.) {
            Verdict::Passed => result.through = Some(0.),
            Verdict::Failed(w) => {
                return Limit {
                    through: None,
                    witness: Some(w),
                }
            }
            Verdict::Unknown => {}
        }
        match self.check(HORIZON) {
            Verdict::Passed => {
                return Limit {
                    through: Some(HORIZON),
                    witness: None,
                }
            }
            Verdict::Failed(w) => result.witness = Some(w),
            Verdict::Unknown => {}
        }
        let mut a = 0.;
        let mut b = HORIZON;
        while b - a > RESOLUTION {
            let mid = (a + b) * 0.5;
            match self.check(mid) {
                Verdict::Passed => {
                    a = mid;
                    result.through = Some(a);
                }
                Verdict::Failed(w) => {
                    b = mid;
                    result.witness = Some(w);
                }
                Verdict::Unknown => b = mid,
            }
        }
        let mut b = result.witness.map_or(HORIZON, |w| w.age);
        while b - a > RESOLUTION {
            let mid = (a + b) * 0.5;
            match self.check(mid) {
                Verdict::Failed(w) => {
                    b = mid;
                    result.witness = Some(w);
                }
                Verdict::Passed => {
                    a = mid;
                    result.through = Some(a);
                }
                Verdict::Unknown => a = mid,
            }
        }
        result
    }
}

/// Find a conditional age bracket at a fixed snapshot. A supplied anchor
/// additionally requires the sign vs that reference to remain strictly fixed.
pub fn limit(
    f: &Formula,
    x: Prices,
    model: Model,
    anchor: Option<Prices>,
) -> Result<Limit, Problem> {
    if !model.valid() {
        return Err(Problem::InvalidModel);
    }
    if x.iter().any(|v| !v.is_finite() || *v <= 0.) {
        return Err(Problem::InvalidQuote);
    }
    let (quote, guards) = f
        .range_guards(x, x)
        .filter(|(r, _)| r.0 > 0.)
        .ok_or_else(|| {
            let q = f.eval(x);
            if q.is_finite() && q > 0. {
                Problem::UnresolvedQuote
            } else {
                Problem::InvalidQuote
            }
        })?;
    let (l, h) = quote;
    let direction = if let Some(old) = anchor {
        if old.iter().any(|v| !v.is_finite() || *v <= 0.) {
            return Err(Problem::NoDirection);
        }
        let m = f
            .range(old, old)
            .filter(|r| r.0 > 0.)
            .ok_or(Problem::NoDirection)?;
        if l > m.1 {
            Some(Direction::Up(m))
        } else if h < m.0 {
            Some(Direction::Down(m))
        } else {
            return Err(Problem::NoDirection);
        }
    } else {
        None
    };
    let tau = model.budget / BP;
    let small = exp_bounds(tau.next_down().max(0.)).unwrap().0;
    let big = exp_bounds(tau.next_up()).unwrap().1;
    let varying = (0..3).fold(0, |mask, i| {
        if model.speed[i] > 0. || model.initial[i] > 0. {
            mask | (1 << i)
        } else {
            mask
        }
    });
    let test = Test {
        f,
        model,
        x,
        direction,
        accept: ((h / small).next_up(), (l * small).next_down()),
        possible: ((l / big).next_down(), (h * big).next_up()),
        corners_exact: f.multi_affine(varying),
        guards,
    };
    Ok(test.search())
}
