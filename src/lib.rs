//! Offline, deterministic market-formula replay. All indices are UTC seconds.
pub mod delay;
mod exp_bound;
pub mod formula;
#[cfg(target_arch = "wasm32")]
mod wasm;

use formula::Formula;
pub const DAY: usize = 86_400;
pub type Tick = [u32; 3];

#[derive(Clone, Copy, Debug)]
pub enum Fault {
    Late(usize),
    Freeze { start: usize, duration: usize },
    Shock(f64),
}

impl Fault {
    pub fn window(self, n: usize) -> std::ops::Range<usize> {
        match self {
            Self::Late(age) => age.min(n)..n,
            Self::Shock(_) => 1.min(n)..n,
            Self::Freeze { start, duration } => start.min(n)..start.saturating_add(duration).min(n),
        }
    }

    fn inputs(self, tape: &[Tick], t: usize) -> [f64; 3] {
        match self {
            Self::Late(age) => prices(tape[t - age]),
            Self::Freeze { start, .. } => prices(tape[start - 1]),
            Self::Shock(pct) => prices(tape[t]).map(|x| x * (1. + pct / 100.)),
        }
    }
}

pub fn prices(tick: Tick) -> [f64; 3] {
    tick.map(|v| v as f64 / 100.)
}

/// Generate matched prices and one counterfactual per feed. Every late or
/// shocked sample is an independent trial, never fed into the next baseline.
pub fn scan(f: &Formula, tape: &[Tick], fault: Fault, output: &mut [[f64; 4]]) {
    assert_eq!(tape.len(), output.len());
    assert!(!matches!(
        fault,
        Fault::Freeze { start: 0, .. } | Fault::Late(0)
    ));
    let deps = f.dependencies();
    let window = fault.window(tape.len());
    for (t, row) in output.iter_mut().enumerate() {
        let p = prices(tape[t]);
        *row = [f.eval(p); 4];
        if window.contains(&t) {
            let values = fault.inputs(tape, t);
            for i in 0..3 {
                if deps[i] {
                    let mut perturbed = p;
                    perturbed[i] = values[i];
                    row[i + 1] = f.eval(perturbed);
                }
            }
        }
    }
}

/// Bounds refer to one suspect leg, centred on the simulated observation.
/// The assumed radius is supplied by the user, not inferred from the tape.
pub fn inspect(
    f: &Formula,
    tape: &[Tick],
    fault: Fault,
    t: usize,
    leg: usize,
    radius: f64,
) -> [f64; 8] {
    let mut obs = prices(tape[t]);
    obs[leg] = fault.inputs(tape, t)[leg];
    let value = f.eval(obs);
    let mut lo = obs;
    let mut hi = obs;
    let delta = (obs[leg] * radius).next_up();
    lo[leg] = (obs[leg] - delta).next_down();
    hi[leg] = (obs[leg] + delta).next_up();
    let (lower, upper) = f.range(lo, hi).unwrap_or((f64::NAN, f64::NAN));
    let grad = f.gradient(obs);
    let [a, b, c] = std::array::from_fn(|i| grad[i] * obs[i] / value);
    [obs[leg], lo[leg], hi[leg], lower, upper, a, b, c]
}

#[cfg(test)]
mod tests {
    use super::*;
    const TAPE: [Tick; 4] = [
        [10285815, 345011, 18000],
        [10617499, 347419, 18200],
        [10417771, 345955, 18300],
        [10515300, 347072, 18400],
    ];
    #[test]
    fn opposite_moves_and_missed_assumption() {
        let f = formula::parse("ETH / BTC").unwrap();
        let mut out = [[0.; 4]; 4];
        let fault = Fault::Late(1);
        scan(&f, &TAPE, fault, &mut out);
        let r = |x| (x / out[0][0] - 1.) * 100.;
        assert!((r(out[1][0]) + 2.44779).abs() < 0.00001);
        assert!((r(out[1][1]) - 0.69795).abs() < 0.00001);
        assert_eq!(out[1][3], out[1][0]);
        let [_, _, high, lo, hi, a, b, c] = inspect(&f, &TAPE, fault, 1, 0, 0.01);
        assert!(high < prices(TAPE[1])[0] && lo < out[0][0] && hi > out[0][0]);
        assert!((a + 1.).abs() < 1e-10 && (b - 1.).abs() < 1e-10 && c == 0.);
        let bounds = inspect(&f, &TAPE, fault, 1, 0, 0.04);
        assert!(bounds[3] <= out[1][0] && bounds[4] >= out[1][0]);
    }
    #[test]
    fn freeze_has_a_fixed_reference_and_an_end() {
        let f = formula::parse("BTC").unwrap();
        let mut out = [[0.; 4]; 4];
        scan(
            &f,
            &TAPE,
            Fault::Freeze {
                start: 1,
                duration: 2,
            },
            &mut out,
        );
        assert_eq!(
            out.map(|r| r[1]),
            [102858.15, 102858.15, 102858.15, 105153.]
        );
        scan(&f, &TAPE, Fault::Late(2), &mut out);
        assert_eq!(out[3][1], 106174.99);
        scan(&f, &TAPE, Fault::Shock(-50.), &mut out);
        assert_eq!(out[3][1], 105153. / 2.);
    }
    #[test]
    fn uncertain_pole_is_visible() {
        let f = formula::parse("ETH / (BTC - 102860)").unwrap();
        let audit = inspect(&f, &TAPE, Fault::Late(1), 1, 0, 0.001);
        assert!(audit[3].is_nan() && audit[4].is_nan());
    }
}
