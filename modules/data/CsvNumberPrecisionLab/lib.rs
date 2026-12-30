pub mod common;
use serde_json::{json, Value};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub fn analyze(s: &str, _: &str) -> Result<Value> {
    if s.len() > 1024 * 1024 {
        return Err("Input limit".into());
    }
    let mut rows = Vec::new();
    let (mut exact, mut invalid) = (0, 0);
    for (i, l) in s.lines().enumerate() {
        if i >= 10000 {
            return Err("Line limit".into());
        }
        let l = l.trim();
        if l.is_empty() {
            continue;
        }
        let p = l
            .strip_prefix('+')
            .or_else(|| l.strip_prefix('-'))
            .unwrap_or(l);
        let (a, b) = p.split_once('.').unwrap_or((p, ""));
        if a.is_empty()
            || !a.bytes().all(|x| x.is_ascii_digit())
            || !b.bytes().all(|x| x.is_ascii_digit())
            || (p.contains('.') && b.is_empty())
            || a.len() + b.len() > 38
        {
            invalid += 1;
            rows.push(json!({"line":i+1,"status":"invalid_format_or_limit"}));
            continue;
        }
        let mut n = format!("{a}{b}").parse::<u128>()?;
        let mut fives = b.len();
        while fives > 0 && n % 5 == 0 {
            n /= 5;
            fives -= 1
        }
        let significant_bits = if n == 0 {
            0
        } else {
            128 - (n >> n.trailing_zeros()).leading_zeros()
        };
        let representable = fives == 0 && significant_bits <= 53;
        exact += usize::from(representable);
        rows.push(json!({"line":i+1,"status":if representable{"exact_binary64"}else{"not_exact_binary64"},"digit_count":a.len()+b.len(),"fractional_scale":b.len(),"integer_digits_written":a.len(),"remaining_factors_of_5_in_denominator":fives}));
    }
    Ok(
        json!({"entries":rows.len(),"exact_binary64":exact,"not_exact_binary64":rows.len()-exact-invalid,"invalid":invalid,"lines":rows,"note":"Manual one decimal cell per line, optional sign, 1..38 digits, explicit dot only; no exponent/grouping/CSV dialect. Mathematical finite binary64 exact representability, not an evaluation of application arithmetic. Values omitted."}),
    )
}
