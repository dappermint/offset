//! Reverse dependency lookup for an isolated missed close. See examples/README.md.
use offset::{
    formula::{parse, Formula},
    prices, DAY,
};
use std::{env, fs};

const FEEDS: [&str; 3] = ["BTC", "ETH", "SOL"];
const USAGE: &str = "usage: exposure [BTC|ETH|SOL] [positive threshold in bp] [watchlist.txt]";

#[derive(Default)]
struct Markets {
    rows: Vec<(String, Formula)>,
    by_feed: [Vec<usize>; 3],
}

impl Markets {
    fn add(&mut self, text: String) -> Result<(), String> {
        let formula = parse(&text)?;
        for (ids, used) in self.by_feed.iter_mut().zip(formula.dependencies()) {
            if used {
                ids.push(self.rows.len());
            }
        }
        self.rows.push((text, formula));
        Ok(())
    }

    // A zero reference price has no relative error. Keep it visible for review.
    fn flagged(
        &self,
        feed: usize,
        old: f64,
        fresh: [f64; 3],
        bp: f64,
    ) -> Vec<(usize, Option<f64>)> {
        let mut stale = fresh;
        stale[feed] = old;
        let mut hits = Vec::new();
        for &id in &self.by_feed[feed] {
            let f = &self.rows[id].1;
            let reference = f.eval(fresh);
            let error = ((f.eval(stale) - reference) / reference).abs() * 10_000.;
            if !error.is_finite() {
                hits.push((id, None));
            } else if error >= bp {
                hits.push((id, Some(error)));
            }
        }
        hits
    }
}

fn synthetic(markets: &mut Markets) -> Result<(), String> {
    // Rotate three pairs and sweep distinct positive weights on comparable scales.
    let legs = ["BTC/100000", "ETH/3500", "SOL/180"];
    for i in 0..100_000 {
        let a = legs[i % 3];
        let b = legs[(i + 1) % 3];
        let w = i / 3 + 1;
        markets.add(format!("({w}*{a} + {}*{b})/33335", 33335 - w))?;
    }
    Ok(())
}

fn main() -> Result<(), String> {
    let args: Vec<_> = env::args().skip(1).collect();
    if args.first().is_some_and(|s| s == "--help") {
        println!("{USAGE}");
        return Ok(());
    }
    let name = args.first().map_or("BTC", String::as_str);
    let feed = FEEDS
        .iter()
        .position(|f| f.eq_ignore_ascii_case(name))
        .ok_or(USAGE)?;
    let bp: f64 = args
        .get(1)
        .map_or("50", String::as_str)
        .parse()
        .map_err(|_| USAGE)?;
    if args.len() > 3 || !bp.is_finite() || bp <= 0. {
        return Err(USAGE.into());
    }

    let mut markets = Markets::default();
    if let Some(path) = args.get(2) {
        let data = fs::read_to_string(path).map_err(|e| format!("{path}: {e}"))?;
        for (i, line) in data.lines().enumerate() {
            let line = line.trim();
            if !line.is_empty() && !line.starts_with('#') {
                markets
                    .add(line.to_owned())
                    .map_err(|e| format!("{path}:{}: {e}", i + 1))?;
            }
        }
    } else {
        synthetic(&mut markets)?;
    }

    let file = concat!(env!("CARGO_MANIFEST_DIR"), "/data/2025-10-10.bin");
    let tape =
        fs::read(file).map_err(|e| format!("{file}: {e}. Run python3 tools/data.py first"))?;
    if tape.len() != DAY * 12 {
        return Err("Expected 86,400 rows in the 10 October tape".into());
    }
    let at = |second: usize| {
        prices(std::array::from_fn(|i| {
            let start = 12 * second + 4 * i;
            u32::from_le_bytes(tape[start..start + 4].try_into().unwrap())
        }))
    };
    let t = 21 * 3600 + 20 * 60 + 16;
    let fresh = at(t);
    let old = at(t - 1)[feed];
    let hits = markets.flagged(feed, old, fresh, bp);
    let invalid = hits.iter().filter(|(_, error)| error.is_none()).count();
    let custom = args.len() == 3;
    let kind = if custom { "watchlist" } else { "synthetic" };
    let symbol = FEEDS[feed];
    println!(
        "2025-10-10 21:20:16 UTC | {symbol} held at {old:.2} instead of {:.2} USDT",
        fresh[feed]
    );
    println!("{} {kind} formulas | {} reference {symbol} | {} at least {bp} bp off | {invalid} unscorable",
        markets.rows.len(), markets.by_feed[feed].len(), hits.len() - invalid);
    if custom {
        for (id, error) in hits {
            let label = error.map_or("unscorable".into(), |e| format!("{e:.4} bp"));
            println!("#{}\t{label}\t{}", id + 1, markets.rows[id].0);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn references_are_not_effects() {
        let mut markets = Markets::default();
        for text in [
            "ETH",
            "BTC/BTC",
            "ETH/BTC",
            "BTC+10000",
            "1/(BTC-99)",
            "BTC-BTC",
        ] {
            markets.add(text.into()).unwrap();
        }
        assert_eq!(markets.by_feed[0], [1, 2, 3, 4, 5]);
        let hits = markets.flagged(0, 99., [100., 2., 1.], 50.);
        assert_eq!(hits.len(), 3);
        assert_eq!(hits[0].0, 2);
        assert!((hits[0].1.unwrap() - 10_000. / 99.).abs() < 1e-9);
        assert_eq!(hits[1..], [(4, None), (5, None)]);
    }
}
