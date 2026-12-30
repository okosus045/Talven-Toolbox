pub mod common;
use serde::Serialize;
use std::collections::BTreeMap;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Issue {
    pub line: usize,
    pub code: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub list_items: usize,
    pub unordered: usize,
    pub ordered: usize,
    pub max_indent: usize,
    pub marker_counts: BTreeMap<String, usize>,
    pub issues: Vec<Issue>,
    pub note: &'static str,
}
fn fence(s: &str) -> Option<(u8, usize)> {
    let spaces = s.bytes().take_while(|b| *b == b' ').count();
    if spaces > 3 {
        return None;
    }
    let s = &s.as_bytes()[spaces..];
    let m = *s.first()?;
    if !matches!(m, b'`' | b'~') {
        return None;
    }
    let n = s.iter().take_while(|&&b| b == m).count();
    if n >= 3 {
        Some((m, n))
    } else {
        None
    }
}
fn list(s: &str) -> Option<(String, Option<u64>)> {
    let b = s.as_bytes();
    if matches!(b.first(), Some(b'-' | b'+' | b'*'))
        && b.get(1).is_some_and(|b| b.is_ascii_whitespace())
    {
        return Some(((b[0] as char).to_string(), None));
    }
    let n = b.iter().take_while(|b| b.is_ascii_digit()).count();
    if n == 0
        || n > 9
        || !matches!(b.get(n), Some(b'.' | b')'))
        || !b.get(n + 1).is_some_and(|b| b.is_ascii_whitespace())
    {
        return None;
    }
    Some(((b[n] as char).to_string(), Some(s[..n].parse().ok()?)))
}
pub fn audit(s: &str, step: usize, preferred: &str, sequence: bool) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024
        || !(1..=8).contains(&step)
        || !matches!(preferred, "any" | "-" | "+" | "*")
    {
        return Err("Input, indent step or marker option invalid".into());
    }
    let (mut total, mut unordered, mut ordered, mut max_indent) = (0, 0, 0, 0);
    let (mut counts, mut issues) = (BTreeMap::new(), vec![]);
    let mut state = BTreeMap::<usize, (String, Option<u64>)>::new();
    let mut active_fence = None;
    let mut previous_indent = None;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        let n = i + 1;
        if let Some((m, len)) = active_fence {
            if fence(line).is_some_and(|(x, n)| x == m && n >= len)
                && line
                    .trim_start()
                    .bytes()
                    .skip_while(|b| *b == m)
                    .all(|b| b.is_ascii_whitespace())
            {
                active_fence = None;
            }
            continue;
        }
        if let Some(f) = fence(line) {
            active_fence = Some(f);
            continue;
        }
        let leading = line.len() - line.trim_start_matches([' ', '\t']).len();
        let prefix = &line[..leading];
        let body = &line[leading..];
        let Some((m, num)) = list(body) else {
            if !line.trim().is_empty() {
                state.clear();
                previous_indent = None
            }
            continue;
        };
        let indent = prefix
            .bytes()
            .map(|b| if b == b'\t' { step } else { 1 })
            .sum::<usize>();
        max_indent = max_indent.max(indent);
        total += 1;
        if total > 50000 {
            return Err("List item limit".into());
        }
        if num.is_some() {
            ordered += 1
        } else {
            unordered += 1
        }
        let label = if num.is_some() {
            format!("ordered-{m}")
        } else {
            m.clone()
        };
        *counts.entry(label.clone()).or_insert(0) += 1;
        if prefix.contains('\t') {
            issues.push(Issue {
                line: n,
                code: "tab-indentation",
            })
        }
        if indent % step != 0 {
            issues.push(Issue {
                line: n,
                code: "indent-not-step-multiple",
            })
        }
        if previous_indent.is_some_and(|p| indent > p + step) {
            issues.push(Issue {
                line: n,
                code: "indent-jump",
            })
        }
        if num.is_none() && preferred != "any" && m != preferred {
            issues.push(Issue {
                line: n,
                code: "nonpreferred-bullet-marker",
            })
        }
        state.retain(|d, _| *d <= indent);
        if let Some((old, oldnum)) = state.get(&indent) {
            if *old != label {
                issues.push(Issue {
                    line: n,
                    code: "mixed-marker-at-level",
                })
            }
            if sequence && *old == label {
                if let (Some(a), Some(b)) = (*oldnum, num) {
                    if a.checked_add(1) != Some(b) {
                        issues.push(Issue {
                            line: n,
                            code: "ordered-sequence-gap",
                        })
                    }
                }
            }
        }
        state.insert(indent, (label, num));
        previous_indent = Some(indent)
    }
    Ok(Report{list_items:total,unordered,ordered,max_indent,marker_counts:counts,issues,note:"Style heuristic for simple line-start lists; not full Markdown parser. Blank lines preserve list context, other text resets it; common fences skipped. Sequence check optional; repeated 1 is valid Markdown."})
}
