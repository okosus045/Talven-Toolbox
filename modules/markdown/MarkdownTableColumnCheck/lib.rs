pub mod common;
use serde::Serialize;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Issue {
    pub line: usize,
    pub expected: usize,
    pub actual: usize,
    pub code: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Table {
    pub header_line: usize,
    pub separator_line: usize,
    pub columns: usize,
    pub data_rows: usize,
    pub mismatch_rows: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub tables: Vec<Table>,
    pub issues: Vec<Issue>,
    pub note: &'static str,
}
fn split(s: &str) -> Option<Vec<&str>> {
    let s = s.trim();
    let mut separators = vec![];
    let b = s.as_bytes();
    let (mut i, mut ticks, mut escape) = (0, 0usize, false);
    while i < b.len() {
        if b[i] == b'\\' {
            escape = !escape;
            i += 1;
            continue;
        }
        if b[i] == b'`' && !escape {
            let j = i;
            while i < b.len() && b[i] == b'`' {
                i += 1
            }
            let n = i - j;
            if ticks == 0 {
                ticks = n
            } else if n == ticks {
                ticks = 0
            }
            escape = false;
            continue;
        }
        if b[i] == b'|' && !escape && ticks == 0 {
            separators.push(i)
        }
        escape = false;
        i += 1
    }
    if separators.is_empty() {
        return None;
    }
    let mut out = vec![];
    let mut start = 0;
    for i in separators {
        out.push(&s[start..i]);
        start = i + 1
    }
    out.push(&s[start..]);
    if s.starts_with('|') {
        out.remove(0);
    }
    if out.last().is_some_and(|c| c.is_empty()) && s.ends_with('|') {
        out.pop();
    }
    Some(out)
}
fn sep(v: &[&str]) -> bool {
    !v.is_empty()
        && v.iter().all(|c| {
            let s = c.trim().trim_start_matches(':').trim_end_matches(':');
            s.len() >= 3 && s.bytes().all(|b| b == b'-')
        })
}
fn marker(line: &str) -> Option<(u8, usize)> {
    let spaces = line.bytes().take_while(|b| *b == b' ').count();
    if spaces > 3 {
        return None;
    }
    let b = &line.as_bytes()[spaces..];
    let m = *b.first()?;
    if !matches!(m, b'`' | b'~') {
        return None;
    }
    let n = b.iter().take_while(|&&b| b == m).count();
    if n >= 3 {
        Some((m, n))
    } else {
        None
    }
}
pub fn check(s: &str) -> Result<Report> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Markdown limit".into());
    }
    let mut tables: Vec<Table> = vec![];
    let mut issues = vec![];
    let mut prev: Option<(usize, usize)> = None;
    let mut active: Option<usize> = None;
    let mut fence = None;
    for (i, line) in s.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        let n = i + 1;
        if let Some((m, l)) = fence {
            if marker(line).is_some_and(|(x, n)| x == m && n >= l)
                && line
                    .trim_start()
                    .bytes()
                    .skip_while(|b| *b == m)
                    .all(|b| b.is_ascii_whitespace())
            {
                fence = None
            }
            prev = None;
            active = None;
            continue;
        }
        if let Some(f) = marker(line) {
            fence = Some(f);
            prev = None;
            active = None;
            continue;
        }
        let Some(cells) = split(line) else {
            prev = None;
            active = None;
            continue;
        };
        if cells.len() > 1024 {
            return Err("Table column limit".into());
        }
        if let Some((line, width)) = prev.take() {
            if sep(&cells) {
                if tables.len() >= 10000 {
                    return Err("Table count limit".into());
                }
                let idx = tables.len();
                tables.push(Table {
                    header_line: line,
                    separator_line: n,
                    columns: width,
                    data_rows: 0,
                    mismatch_rows: usize::from(cells.len() != width),
                });
                if cells.len() != width {
                    issues.push(Issue {
                        line: n,
                        expected: width,
                        actual: cells.len(),
                        code: "separator-width",
                    })
                }
                active = Some(idx);
                continue;
            }
        }
        if let Some(idx) = active {
            let t = &mut tables[idx];
            t.data_rows += 1;
            if cells.len() != t.columns {
                t.mismatch_rows += 1;
                issues.push(Issue {
                    line: n,
                    expected: t.columns,
                    actual: cells.len(),
                    code: "row-width",
                });
            }
            if issues.len() > 50000 {
                return Err("Issue count limit".into());
            }
        } else {
            prev = Some((n, cells.len()));
        }
    }
    Ok(Report{tables,issues,note:"Simple pipe table subset: header + dash separator, optional edge pipes; escaped and inline-code pipes ignored. Contiguous pipe rows checked, common fences skipped. Not general GFM parser; no cell text exported."})
}
