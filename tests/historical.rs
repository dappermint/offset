//! Run `python3 tools/data.py` first. The reference uses integer cross-products.
use offset::{formula, scan, Fault, Tick, DAY};
use std::fs;

fn tape(day: &str) -> Vec<Tick> {
    let data = fs::read(format!("data/{day}.bin")).expect("run python3 tools/data.py first");
    assert_eq!(data.len(), DAY * 12);
    data.chunks_exact(12)
        .map(|row| {
            std::array::from_fn(|i| u32::from_le_bytes(row[4 * i..4 * i + 4].try_into().unwrap()))
        })
        .collect()
}

#[test]
fn one_second_delays_match_independent_replay() {
    let csv = include_str!("../research/results.csv");
    let mut output = vec![[0.0; 4]; DAY];
    let mut checked = 0;
    for day in ["2025-10-03", "2025-10-10", "2025-10-11", "2025-10-17"] {
        let ticks = tape(day);
        for expression in ["ETH/BTC", "SOL/BTC", "ETH + 0.03 * BTC"] {
            let market = formula::parse(expression).unwrap();
            scan(&market, &ticks, Fault::Late(1), &mut output);
            for row in csv.lines().skip(1) {
                let fields: Vec<_> = row.split(',').collect();
                if fields[0] != day || fields[1] != expression {
                    continue;
                }
                let column = match fields[2] {
                    "BTC" => 1,
                    "ETH" => 2,
                    "SOL" => 3,
                    _ => panic!("unexpected feed in {row}"),
                };
                let floor = fields[3].parse::<f64>().unwrap();
                let mut counts = [0usize; 4];
                for pair in output.windows(2) {
                    let baseline = pair[0][0];
                    let matched = (pair[1][0] / baseline - 1.0) * 10_000.;
                    if matched.abs() < floor {
                        continue;
                    }
                    let late = (pair[1][column] / baseline - 1.0) * 10_000.;
                    let reversal = matched * late < 0.;
                    counts[0] += 1;
                    counts[1] += reversal as usize;
                    counts[2] += (reversal && late.abs() >= 10.) as usize;
                    counts[3] += (late == 0.) as usize;
                }
                let expected = std::array::from_fn(|i| fields[i + 4].parse::<usize>().unwrap());
                assert_eq!(counts, expected, "{row}");
                checked += 1;
            }
        }
    }
    assert_eq!(checked, 4 * 3 * 2 * 4);
}
