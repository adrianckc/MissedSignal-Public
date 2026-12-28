// Copyright (c) 2026 Adrian Choy. Existing license/NOTICE applies.
// Experimental window selection only; does not establish alert delivery.
#![forbid(unsafe_code)]
use std::io::{self, Read, Write};

const MAX_BYTES: u64 = 16 * 1024 * 1024;
const MAX_PAIRS: usize = 250_000;
const MAX_RUNS: usize = 500;

fn parse<T: std::str::FromStr>(it: &mut std::str::SplitWhitespace<'_>) -> Result<T, String> {
    it.next().ok_or_else(|| "Missing field".to_string())?
        .parse::<T>().map_err(|_| "Invalid field".to_string())
}

fn compute(times: &[i64], windows: &[(i64, i64)]) -> Result<Vec<Vec<usize>>, String> {
    if windows.is_empty() || windows.len() > MAX_RUNS ||
        times.len().max(1).checked_mul(windows.len()).map_or(true, |x| x > MAX_PAIRS) {
        return Err("Replay pair budget exceeded".into());
    }
    let mut index: Vec<(i64, usize)> = times.iter().copied().enumerate()
        .map(|(ordinal, time)| (time, ordinal)).collect();
    index.sort_unstable();
    let mut out = Vec::with_capacity(windows.len());
    for &(start, end) in windows {
        if start >= end { return Err("Invalid interval".into()); }
        // Precisely (start, end]; restore original insertion order.
        let lo = index.partition_point(|&(time, _)| time <= start);
        let hi = index.partition_point(|&(time, _)| time <= end);
        let mut hits: Vec<usize> = index[lo..hi].iter().map(|&(_, ordinal)| ordinal).collect();
        hits.sort_unstable();
        out.push(hits);
    }
    Ok(out)
}

fn execute(input: &str) -> Result<String, String> {
    let mut it = input.split_whitespace();
    if it.next() != Some("MSR1") { return Err("Wrong protocol version".into()); }
    let n: usize = parse(&mut it)?;
    let q: usize = parse(&mut it)?;
    if q == 0 || q > MAX_RUNS || n.max(1).checked_mul(q).map_or(true, |x| x > MAX_PAIRS) {
        return Err("Replay pair budget exceeded".into());
    }
    let mut times = Vec::with_capacity(n);
    for _ in 0..n { times.push(parse::<i64>(&mut it)?); }
    let mut windows = Vec::with_capacity(q);
    for _ in 0..q { windows.push((parse::<i64>(&mut it)?, parse::<i64>(&mut it)?)); }
    if it.next().is_some() { return Err("Unexpected trailing data".into()); }
    let hits = compute(&times, &windows)?;
    let mut output = format!("MSR1 {}\n", hits.len());
    use std::fmt::Write as _;
    for row in hits {
        write!(&mut output, "{}", row.len()).map_err(|_| "Formatting error")?;
        for ordinal in row { write!(&mut output, " {}", ordinal).map_err(|_| "Formatting error")?; }
        output.push('\n');
    }
    Ok(output)
}

fn run() -> Result<(), String> {
    let mut raw = Vec::new();
    io::stdin().lock().take(MAX_BYTES + 1).read_to_end(&mut raw).map_err(|_| "Input read failed")?;
    if raw.len() as u64 > MAX_BYTES { return Err("Input too large".into()); }
    let text = std::str::from_utf8(&raw).map_err(|_| "Invalid UTF-8")?;
    let output = execute(text)?;
    io::stdout().lock().write_all(output.as_bytes()).map_err(|_| "Output write failed")?;
    Ok(())
}
fn main() {
    if let Err(error) = run() { eprintln!("{}", error); std::process::exit(2); }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn boundaries_ties_and_order() {
        assert_eq!(compute(&[8, 2, 5, 5, 9, -2], &[(2, 8), (-3, 5)]).unwrap(),
                   vec![vec![0, 2, 3], vec![1, 2, 3, 5]]);
    }
    #[test]
    fn empty_and_disjoint() {
        assert_eq!(compute(&[], &[(0, 1)]).unwrap(), vec![Vec::<usize>::new()]);
        assert_eq!(compute(&[0], &[(0, 1)]).unwrap(), vec![Vec::<usize>::new()]);
    }
    #[test]
    fn invalid_input_fails() {
        for input in ["BAD 1 1 0 0 1","MSR1 1 0","MSR1 250001 1","MSR1 1 501",
                      "MSR1 1 1 0 1 1","MSR1 1 1 0 0","MSR1 0 1 0 1 extra"] {
            assert!(execute(input).is_err(), "accepted {}", input);
        }
        assert_eq!(execute("MSR1 3 2 10 9 10 9 10 8 9").unwrap(),
                   "MSR1 2\n2 0 2\n1 1\n");
    }
    #[test]
    fn exact_pair_limit() {
        assert!(compute(&vec![0; 500], &vec![(-1, 0); 500]).is_ok());
        assert!(compute(&vec![0; 501], &vec![(-1, 0); 500]).is_err());
    }
}
