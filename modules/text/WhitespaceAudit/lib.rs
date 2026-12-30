mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Clone, Copy, Debug)]
pub enum Endings {
    Keep,
    Lf,
    Crlf,
}
impl Endings {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s {
            "keep" => Ok(Self::Keep),
            "lf" => Ok(Self::Lf),
            "crlf" => Ok(Self::Crlf),
            _ => Err("Choose keep, lf or crlf".into()),
        }
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Summary {
    pub bytes: usize,
    pub lines: usize,
    pub lf: usize,
    pub crlf: usize,
    pub cr: usize,
    pub tab_count: usize,
    pub trailing_lines: usize,
    pub trailing_ascii_count: usize,
    pub final_newline: bool,
    pub changed: bool,
}
pub struct Review {
    pub summary: Summary,
    normalized: String,
}
pub fn review(
    p: &Path,
    endings: Endings,
    strip: bool,
    tab_spaces: Option<usize>,
) -> Result<Review, String> {
    if tab_spaces.is_some_and(|x| x == 0 || x > 16) {
        return Err("Tab replacement width must be 1–16".into());
    }
    let text = local::read(p, 4 * 1024 * 1024)?;
    let mut r = Summary {
        bytes: text.len(),
        lines: 0,
        lf: 0,
        crlf: 0,
        cr: 0,
        tab_count: text.bytes().filter(|x| *x == b'\t').count(),
        trailing_lines: 0,
        trailing_ascii_count: 0,
        final_newline: text.ends_with(['\r', '\n']),
        changed: false,
    };
    let mut out = String::new();
    let b = text.as_bytes();
    let mut pos = 0;
    while pos < b.len() {
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\r' | b'\n') {
            pos += 1
        }
        let line = &text[start..pos];
        r.lines += 1;
        let trimmed = line.trim_end_matches([' ', '\t']);
        if trimmed.len() != line.len() {
            r.trailing_lines += 1;
            r.trailing_ascii_count += line.len() - trimmed.len();
        }
        let selected = if strip { trimmed } else { line };
        if let Some(n) = tab_spaces {
            out.push_str(&selected.replace('\t', &" ".repeat(n)));
        } else {
            out.push_str(selected)
        }
        if pos < b.len() {
            let e = if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
                pos += 2;
                r.crlf += 1;
                "\r\n"
            } else if b[pos] == b'\r' {
                pos += 1;
                r.cr += 1;
                "\r"
            } else {
                pos += 1;
                r.lf += 1;
                "\n"
            };
            out.push_str(match endings {
                Endings::Keep => e,
                Endings::Lf => "\n",
                Endings::Crlf => "\r\n",
            });
        }
        if out.len() > 32 * 1024 * 1024 {
            return Err("Normalized output exceeds limit".into());
        }
    }
    r.changed = text != out;
    Ok(Review {
        summary: r,
        normalized: out,
    })
}
pub fn export(p: &Path, r: &Review, confirm: bool) -> Result<(), String> {
    if !confirm {
        return Err("Explicit normalization confirmation required".into());
    }
    fileguard::save_new(p, r.normalized.as_bytes())
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}
