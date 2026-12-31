//! Closed-form and adversarial checks on the public delay contract.
use offset::{
    delay::{limit, Failure, Model, Problem, HORIZON},
    formula::parse,
};

const OBS: [f64; 3] = [102_858.15, 3_474.19, 180.76];
const BASE: Model = Model {
    budget: 50.,
    initial: [0.; 3],
    speed: [10., 0., 0.],
};

// A certified lower end must never round up past the analytical limit. A
// failure must supply a point actually reachable at its claimed age.
fn bracket(text: &str, model: Model, anchor: Option<[f64; 3]>, expected: f64, reason: Failure) {
    let f = parse(text).unwrap();
    let result = limit(&f, OBS, model, anchor).unwrap();
    let lower = result.through.unwrap();
    let w = result.witness.unwrap();
    assert!(lower <= expected && expected <= w.age, "{text}: {result:?}");
    assert!(w.age - lower < 2e-6, "{text}: {result:?}");
    assert_eq!(w.reason, reason);
    for (i, x) in OBS.iter().enumerate() {
        let error = (w.prices[i] / x).ln().abs() * 10_000.;
        assert!(error <= model.initial[i] + model.speed[i] * w.age + 1e-10);
    }
    let actual = f.eval(w.prices);
    let quote = f.eval(OBS);
    if let Some(old) = anchor {
        let reference = f.eval(old);
        assert!((actual - reference) * (quote - reference) <= 0.);
    } else {
        assert!((actual / quote).ln().abs() * 10_000. > model.budget);
    }
}

#[test]
fn ratio_and_basket_follow_their_exact_log_bounds() {
    bracket("ETH / BTC", BASE, None, 5., Failure::Price);
    for k in [0.03, 0.003] {
        let weight = k * OBS[0] / (OBS[1] + k * OBS[0]);
        let seconds = (0.005_f64.exp_m1() / weight).ln_1p() * 1_000.;
        bracket(
            &format!("ETH + {k} * BTC"),
            BASE,
            None,
            seconds,
            Failure::Price,
        );
    }
    // Opposite movements add their log errors. SOL does not enter the ratio.
    let both = Model {
        initial: [4., 6., 100.],
        speed: [7., 3., 100.],
        ..BASE
    };
    bracket("ETH / BTC", both, None, 4., Failure::Price);
}

#[test]
fn strict_direction_can_bind_before_price_in_either_direction() {
    for change in [-0.002_f64, 0.002] {
        let mut old = OBS;
        old[0] *= change.exp();
        bracket("BTC", BASE, Some(old), 2., Failure::Direction);
    }
    let f = parse("BTC * BTC").unwrap();
    for old in [OBS, [-1., 1., 1.], [1., f64::NAN, 1.]] {
        assert_eq!(
            limit(&f, OBS, BASE, Some(old)).unwrap_err(),
            Problem::NoDirection
        );
    }
}

#[test]
fn an_initial_breach_is_different_from_right_censoring() {
    let model = Model {
        initial: [51., 0., 0.],
        ..BASE
    };
    let rejected = limit(&parse("ETH/BTC").unwrap(), OBS, model, None).unwrap();
    assert!(rejected.through.is_none());
    assert_eq!(rejected.witness.unwrap().age, 0.);
    for text in ["ETH / SOL", "BTC / BTC", "BTC - BTC + 1"] {
        let pass = limit(&parse(text).unwrap(), OBS, model, None).unwrap();
        assert_eq!(pass.through, Some(HORIZON));
        assert!(pass.witness.is_none());
    }
}

#[test]
fn cancellation_must_not_remove_a_hole_in_the_original_domain() {
    let f = parse("(BTC - 103000) / (BTC - 103000)").unwrap();
    let hole = (103_000. / OBS[0]).ln() * 1_000.;
    let result = limit(&f, OBS, BASE, None).unwrap();
    let upper = result.witness.unwrap();
    let lower = result.through.unwrap();
    assert!(lower < hole && hole <= upper.age && upper.age - lower < 2e-6);
    assert_eq!(upper.reason, Failure::Domain);
    assert!(upper.prices[0] >= 103_000.);

    // A squared divisor keeps its sign, but the root must still stop certification.
    let square = "(BTC-103000)*(BTC-103000)";
    let repeated = parse(&format!("({square})/({square})")).unwrap();
    let unresolved = limit(&repeated, OBS, BASE, None).unwrap();
    assert!(unresolved.through.unwrap() < hole);
}

#[test]
fn valid_corners_do_not_certify_a_nonmonotone_market() {
    // At the horizon both ends return to the original quote of 1. The
    // interior price 1.5 already gives 1.125, well outside 50 log bp.
    let f = parse("1 + (BTC-1)*(BTC-1)*(2-BTC)*(BTC-0.5)").unwrap();
    let speed = 10_000. * 2_f64.ln() / HORIZON;
    let model = Model {
        speed: [speed, 0., 0.],
        ..BASE
    };
    let result = limit(&f, [1.; 3], model, None).unwrap();
    let lower = result.through.unwrap();
    let w = result.witness.unwrap();
    assert!(0. < lower && lower < w.age && w.age < HORIZON * 1.5_f64.log2());
    assert!(w.prices[0].ln().abs() <= speed * w.age / 10_000. + 1e-14);
    assert!(f.eval(w.prices).ln().abs() > 0.005);
}
