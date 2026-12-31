//! A single instance owns the input and output buffers. The client obtains
//! fresh views after each call that can grow WebAssembly linear memory.
use super::*;
use std::cell::RefCell;

struct Lab {
    tape: Vec<Tick>,
    out: Vec<[f64; 4]>,
    text: [u8; 256],
    formula: Option<Formula>,
    fault: Fault,
    detail: [f64; 8],
}

thread_local! {
    static LAB: RefCell<Lab> = RefCell::new(Lab{
        tape:vec![[0;3];DAY], out:vec![[0.;4];DAY],text:[0;256],
        formula:None, fault:Fault::Late(1),detail:[0.;8],
    });
}

#[no_mangle]
pub extern "C" fn tape_ptr() -> *mut Tick {
    LAB.with_borrow_mut(|s| s.tape.as_mut_ptr())
}
#[no_mangle]
pub extern "C" fn text_ptr() -> *mut u8 {
    LAB.with_borrow_mut(|s| s.text.as_mut_ptr())
}
#[no_mangle]
pub extern "C" fn output_ptr() -> *const [f64; 4] {
    LAB.with_borrow(|s| s.out.as_ptr())
}

impl Lab {
    fn simulate(
        &mut self,
        len: usize,
        mode: u32,
        amount: f64,
        start: usize,
    ) -> Result<i32, String> {
        let text = self
            .text
            .get(..len)
            .and_then(|s| std::str::from_utf8(s).ok())
            .ok_or("Use at most 256 bytes")?;
        let f = formula::parse(text)?;
        let deps = f.dependencies();
        let mask = deps[0] as i32 + 2 * deps[1] as i32 + 4 * deps[2] as i32;
        if mask == 0 {
            return Err("Include BTC, ETH or SOL in the formula".into());
        }
        let seconds = (1.0..DAY as f64).contains(&amount) && amount.fract() == 0.;
        let fault = match mode {
            0 if seconds => Fault::Late(amount as usize),
            1 if seconds && start > 0 && start < DAY => Fault::Freeze {
                start,
                duration: amount as usize,
            },
            2 if (-100.0..=1000.0).contains(&amount) => Fault::Shock(amount),
            _ => return Err("Invalid fault settings".into()),
        };
        scan(&f, &self.tape, fault, &mut self.out);
        self.fault = fault;
        self.formula = Some(f);
        Ok(mask)
    }
}

#[no_mangle]
pub extern "C" fn simulate(len: usize, mode: u32, amount: f64, start: usize) -> i32 {
    LAB.with_borrow_mut(|s| match s.simulate(len, mode, amount, start) {
        Ok(mask) => mask,
        Err(message) => {
            s.formula = None;
            let n = message.len().min(s.text.len());
            s.text[..n].copy_from_slice(&message.as_bytes()[..n]);
            -(n as i32)
        }
    })
}

#[no_mangle]
pub extern "C" fn detail(t: usize, leg: usize, radius: f64) -> *const f64 {
    LAB.with_borrow_mut(|s| {
        let Some(f) = s.formula.as_ref() else {
            return std::ptr::null();
        };
        if !s.fault.window(DAY).contains(&t) || leg >= 3 || !(0.0..=1.0).contains(&radius) {
            return std::ptr::null();
        }
        s.detail = inspect(f, &s.tape, s.fault, t, leg, radius);
        s.detail.as_ptr()
    })
}

/// Re-assess the same time under an alternative expression, without changing the scan.
#[no_mangle]
pub extern "C" fn compare(len: usize, t: usize, leg: usize, radius: f64) -> *const f64 {
    LAB.with_borrow_mut(|s| {
        let Some(f) = s
            .text
            .get(..len)
            .and_then(|x| std::str::from_utf8(x).ok())
            .and_then(|x| formula::parse(x).ok())
        else {
            return std::ptr::null();
        };
        if !s.fault.window(DAY).contains(&t) || leg >= 3 || !(0.0..=1.0).contains(&radius) {
            return std::ptr::null();
        }
        let prior = match s.fault {
            Fault::Freeze { start, .. } => start - 1,
            _ => t - 1,
        };
        let mut current = prices(s.tape[t]);
        let actual = f.eval(current);
        current[leg] = s.fault.inputs(&s.tape, t)[leg];
        let bounds = inspect(&f, &s.tape, s.fault, t, leg, radius);
        s.detail = [
            f.eval(prices(s.tape[prior])),
            actual,
            f.eval(current),
            bounds[3],
            bounds[4],
            0.,
            0.,
            0.,
        ];
        s.detail.as_ptr()
    })
}

#[no_mangle]
pub extern "C" fn coverage(leg: usize, radius: f64) -> *const f64 {
    LAB.with_borrow_mut(|s| {
        let Some(f) = s.formula.as_ref() else {
            return std::ptr::null();
        };
        if leg >= 3 || !(0.0..=1.0).contains(&radius) {
            return std::ptr::null();
        }
        let mut counts = [0.; 8];
        for t in s.fault.window(DAY) {
            let prev = match s.fault {
                Fault::Freeze { start, .. } => start - 1,
                _ => t - 1,
            };
            let reference = s.out[prev][0];
            let actual = s.out[t][0];
            let [_, low, high, l, h, ..] = inspect(f, &s.tape, s.fault, t, leg, radius);
            let real = prices(s.tape[t])[leg];
            let breach = real < low || real > high;
            counts[0] += 1.;
            if breach {
                counts[1] += 1.;
            }
            if !(reference > 0. && l > 0. && h.is_finite()) {
                continue;
            }
            let call = if l > reference {
                1
            } else if h < reference {
                -1
            } else {
                continue;
            };
            counts[2] += 1.;
            if breach {
                counts[3] += 1.;
            }
            if !(actual > 0. && actual.is_finite()) {
                counts[6] += 1.;
            } else if actual == reference {
                counts[5] += 1.;
            } else if (actual > reference) != (call == 1) {
                counts[4] += 1.;
            }
        }
        s.detail = counts;
        s.detail.as_ptr()
    })
}

/// Limit on the total age at this fixed observation. Mode bits 0 and 1
/// vary all inputs and require a strict sign respectively. This function
/// never supplies the hidden matched tick to the age solver.
#[no_mangle]
pub extern "C" fn age_limit(
    len: usize,
    t: usize,
    leg: usize,
    budget: f64,
    initial: f64,
    speed: f64,
    flags: u32,
) -> *const f64 {
    use delay::{Failure, Model, Problem};
    LAB.with_borrow_mut(|s| {
        let Some(f) = s
            .text
            .get(..len)
            .and_then(|x| std::str::from_utf8(x).ok())
            .and_then(|x| formula::parse(x).ok())
        else {
            return std::ptr::null();
        };
        if leg >= 3 || !s.fault.window(DAY).contains(&t) || matches!(s.fault, Fault::Shock(_)) {
            return std::ptr::null();
        }
        let mut x = prices(s.tape[t]);
        x[leg] = s.fault.inputs(&s.tape, t)[leg];
        let affected = |n| std::array::from_fn(|i| if i == leg || flags & 1 != 0 { n } else { 0. });
        let model = Model {
            budget,
            initial: affected(initial),
            speed: affected(speed),
        };
        let anchor = (flags & 2 != 0).then(|| {
            prices(
                s.tape[match s.fault {
                    Fault::Freeze { start, .. } => start - 1,
                    _ => t - 1,
                }],
            )
        });
        let mut out = [f64::NAN; 8];
        out[6] = f.eval(x);
        match delay::limit(&f, x, model, anchor) {
            Ok(result) => {
                out[0] = result.through.unwrap_or(f64::NAN);
                out[2] = 0.;
                if let Some(w) = result.witness {
                    out[1] = w.age;
                    out[2] = match w.reason {
                        Failure::Price => 1.,
                        Failure::Direction => 2.,
                        Failure::NonPositive => 3.,
                        Failure::Domain => 4.,
                    };
                    out[3..6].copy_from_slice(&w.prices);
                    out[7] = f.eval(w.prices);
                }
            }
            Err(e) => {
                out[2] = match e {
                    Problem::InvalidModel => -1.,
                    Problem::InvalidQuote => -2.,
                    Problem::NoDirection => -3.,
                    Problem::UnresolvedQuote => -4.,
                }
            }
        }
        s.detail = out;
        s.detail.as_ptr()
    })
}
