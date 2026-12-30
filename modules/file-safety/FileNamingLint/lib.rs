mod fileguard;
mod local;
use serde::Serialize;
use std::{collections::BTreeMap, path::Path};
#[derive(Clone, Copy, Debug)]
pub enum Style {
    Snake,
    Kebab,
    Pascal,
}
impl Style {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s {
            "snake" => Ok(Self::Snake),
            "kebab" => Ok(Self::Kebab),
            "pascal" => Ok(Self::Pascal),
            _ => Err("Choose snake, kebab or pascal".into()),
        }
    }
}
#[derive(Serialize, Debug)]
pub struct Issue {
    pub line: usize,
    pub name: Option<String>,
    pub issues: Vec<&'static str>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub entries: usize,
    pub flagged: usize,
    pub rows: Vec<Issue>,
    pub notice: &'static str,
}
fn style_ok(s: &str, style: Style) -> bool {
    if s.is_empty() {
        return false;
    }
    match style {
        Style::Snake | Style::Kebab => {
            let sep = if matches!(style, Style::Snake) {
                '_'
            } else {
                '-'
            };
            s.split(sep).all(|p| {
                !p.is_empty()
                    && p.bytes()
                        .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
            })
        }
        Style::Pascal => {
            s.as_bytes()[0].is_ascii_uppercase() && s.bytes().all(|c| c.is_ascii_alphanumeric())
        }
    }
}
pub fn lint(text: &str, style: Style, max: usize, names: bool) -> Result<Report, String> {
    if text.len() > 2 * 1024 * 1024 || max == 0 || max > 255 {
        return Err("Invalid limits".into());
    }
    let rows: Vec<_> = text
        .lines()
        .enumerate()
        .filter(|(_, l)| !l.trim().is_empty())
        .collect();
    if rows.len() > 20_000 {
        return Err("Too many names".into());
    }
    let mut groups = BTreeMap::<String, usize>::new();
    for (_, s) in &rows {
        *groups
            .entry(s.replace('\\', "/").to_lowercase())
            .or_insert(0) += 1;
    }
    let mut r = Report {
        entries: rows.len(),
        flagged: 0,
        rows: vec![],
        notice: "Naming policy for text list only; no file discovery or renames.",
    };
    for (i, s) in rows {
        let mut issues = vec![];
        let parts: Vec<_> = s.split(['/', '\\']).collect();
        let n = parts.last().copied().unwrap_or("");
        let (stem, ext) = n.rsplit_once('.').unwrap_or((n, ""));
        if !style_ok(stem, style) {
            issues.push("stem_style")
        }
        if !ext.is_empty()
            && !ext
                .bytes()
                .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        {
            issues.push("extension_style")
        }
        if n.chars().count() > max {
            issues.push("length")
        }
        if parts.iter().any(|c| {
            c.is_empty()
                || *c == "."
                || *c == ".."
                || c.ends_with(['.', ' '])
                || c.chars().any(|x| x.is_control() || "<>:\"|?*".contains(x))
        }) {
            issues.push("nonportable_component")
        }
        if groups[&s.replace('\\', "/").to_lowercase()] > 1 {
            issues.push("duplicate_or_case_collision")
        }
        if matches!(
            stem.to_ascii_uppercase().as_str(),
            "CON" | "PRN" | "AUX" | "NUL" | "COM1" | "LPT1"
        ) {
            issues.push("reserved_name")
        }
        if !issues.is_empty() {
            r.flagged += 1;
            r.rows.push(Issue {
                line: i + 1,
                name: names.then(|| {
                    s.chars()
                        .take(1024)
                        .map(|c| {
                            if c.is_control()
                                || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                            {
                                '�'
                            } else {
                                c
                            }
                        })
                        .collect()
                }),
                issues,
            });
        }
    }
    Ok(r)
}
pub fn read(p: &Path) -> Result<String, String> {
    local::read(p, 2 * 1024 * 1024)
}
pub fn save(p: &Path, r: &Report) -> Result<(), String> {
    local::report(p, r)
}
