//! Exponential enclosures for log-price budgets. Assumes ordinary IEEE 754
//! binary64 basic operations with gradual underflow and no fast-math rewrites.

/// Enclose the real exp(d) for the supplied binary64 input in [0, 32].
/// Any uncertainty from computing d must already be accounted for by the caller.
pub(crate) fn exp_bounds(d: f64) -> Option<(f64, f64)> {
    if !(0.0..=32.0).contains(&d) {
        return None;
    }
    if d == 0.0 {
        return Some((1.0, 1.0));
    }

    // At most eight exact halvings. Only normal numbers above 1/8 are halved.
    let mut x = d;
    let mut halves = 0;
    while x > 0.125 {
        x *= 0.5;
        halves += 1;
    }

    // Write exp(x) as 1 + x/1 (1 + x/2 (... (1 + x/12 R)...)).
    // R = 1 + x/13 + x²/(13·14) + ... lies in [1, 2] since each
    // successive term is at most 1/104 of its predecessor.
    let (mut lo, mut hi) = (1.0, 2.0);
    for k in (1..=12).rev() {
        // Step out by one representable value after each rounded operation.
        // The exact parenthesis is at least one, even if x/k underflows.
        let left = ((x * lo).next_down() / k as f64).next_down();
        let right = ((x * hi).next_up() / k as f64).next_up();
        lo = (1.0 + left).next_down().max(1.0);
        hi = (1.0 + right).next_up();
    }

    for _ in 0..halves {
        lo = (lo * lo).next_down();
        hi = (hi * hi).next_up();
    }
    Some((lo, hi))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn domain_and_underflow() {
        for d in [
            -f64::INFINITY,
            -f64::from_bits(1),
            32.0_f64.next_up(),
            f64::INFINITY,
            f64::NAN,
        ] {
            assert_eq!(exp_bounds(d), None);
        }
        assert_eq!(exp_bounds(-0.0), Some((1.0, 1.0)));
        for d in [f64::from_bits(1), f64::MIN_POSITIVE] {
            assert_eq!(exp_bounds(d), Some((1.0, 1.0_f64.next_up())));
        }
    }

    #[test]
    fn upper_bound_preserves_nesting_at_halving_transitions() {
        // Within each segment the upper recurrence is monotone by construction.
        for i in 0..8 {
            let edge = f64::from(1 << i) / 8.;
            assert!(exp_bounds(edge).unwrap().1 <= exp_bounds(edge.next_up()).unwrap().1);
        }
    }

    #[test]
    fn encloses_reference_intervals() {
        // Adjacent floats bracketing Decimal.from_float(d).exp() at 110 digits.
        for (d, floor) in [
            (0.001, 1.0010005001667082_f64),
            (0.005, 1.005012520859401),
            (0.125, 1.133148453066826),
            (0.125_f64.next_up(), 1.1331484530668263),
            (1.0, std::f64::consts::E),
            (8.0, 2980.957987041728),
            (32.0, 78962960182680.69),
        ] {
            let (lo, hi) = exp_bounds(d).unwrap();
            assert!(lo <= floor && hi >= floor.next_up(), "d = {d}");
            assert!((hi - lo) / lo < 5e-13, "d = {d}");
        }
        let (lo, hi) = exp_bounds(0.005).unwrap();
        assert!(hi.to_bits() - lo.to_bits() <= 3);
    }
}
