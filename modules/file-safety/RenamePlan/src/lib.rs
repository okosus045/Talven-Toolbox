pub mod fileguard;
pub mod local;
use serde::Serialize;
use std::{
    collections::BTreeMap,
    fs,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_normalization::UnicodeNormalization;
const DEFAULT_PATTERN: &str = "{date}-{n:03d}{ext}";
#[derive(Clone, Debug, Serialize)]
pub struct Issue {
    pub code: String,
    pub message: String,
    pub severity: String,
}
fn issue(code: &str, msg: &str, severity: &str) -> Issue {
    Issue {
        code: code.into(),
        message: msg.into(),
        severity: severity.into(),
    }
}
#[derive(Clone, Debug)]
struct Entry {
    relative: String,
    name: String,
    parent: String,
    kind: &'static str,
    mtime: Option<std::time::SystemTime>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Row {
    pub original: String,
    pub proposed: String,
    pub changed: bool,
    pub issues: Vec<Issue>,
    pub status: String,
}
#[derive(Clone, Debug, Serialize)]
pub struct Reverse {
    pub original: String,
    pub proposed: String,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub format: String,
    pub version: String,
    pub preview_only: bool,
    pub mode: String,
    pub pattern: Option<String>,
    #[serde(rename = "match")]
    pub selection: String,
    pub recursive: bool,
    pub include_hidden: bool,
    pub start: u64,
    pub fixed_date: Option<String>,
    pub entries_examined: usize,
    pub counts: BTreeMap<String, usize>,
    pub global_issues: Vec<Issue>,
    pub rows: Vec<Row>,
    pub collision_free_preview: bool,
    pub reverse_preview: Vec<Reverse>,
}
#[derive(Clone)]
pub struct Options {
    pub mode: String,
    pub pattern: String,
    pub selection: String,
    pub recursive: bool,
    pub include_hidden: bool,
    pub start: u64,
    pub forced_date: Option<String>,
    pub limit: usize,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            mode: "normalize".into(),
            pattern: DEFAULT_PATTERN.into(),
            selection: "*".into(),
            recursive: false,
            include_hidden: false,
            start: 1,
            forced_date: None,
            limit: 200000,
        }
    }
}
pub fn check_name(name: &str) -> Vec<Issue> {
    let mut i = vec![];
    if matches!(name, "" | "." | "..") {
        i.push(issue(
            "empty-name",
            "Name must not be empty, dot or dot-dot",
            "error",
        ))
    }
    if name.chars().any(local::invalid) {
        i.push(issue(
            "invalid-windows-character",
            "Name contains Windows-forbidden or control character",
            "error",
        ))
    }
    if name.ends_with([' ', '.']) {
        i.push(issue(
            "trailing-space-dot",
            "Windows name ends with space or dot",
            "error",
        ))
    }
    if local::reserved(name) {
        i.push(issue(
            "reserved-windows-name",
            "Reserved Windows device basename",
            "error",
        ))
    }
    if name.encode_utf16().count() > 255 {
        i.push(issue(
            "windows-component-length",
            "More than 255 UTF-16 units",
            "error",
        ))
    }
    if name.len() > 255 {
        i.push(issue(
            "unix-component-length",
            "More than 255 UTF-8 bytes",
            "error",
        ))
    }
    if name.nfc().collect::<String>() != name {
        i.push(issue(
            "not-nfc",
            "Filename differs from NFC normalization",
            "warning",
        ))
    }
    if name.chars().any(local::invisible) {
        i.push(issue(
            "invisible-control",
            "Filename contains invisible/control formatting",
            "warning",
        ))
    }
    i
}
#[derive(Clone, Debug)]
enum Part {
    Literal(String),
    Field(String, Option<(usize, bool)>),
}
fn template(s: &str) -> Result<Vec<Part>, String> {
    if s.is_empty() || s.chars().count() > 1024 {
        return Err("Pattern must contain 1–1024 characters".into());
    }
    let mut chars = s.chars().peekable();
    let mut result = vec![];
    let mut literal = String::new();
    while let Some(c) = chars.next() {
        if c == '{' {
            if chars.peek() == Some(&'{') {
                chars.next();
                literal.push('{');
                continue;
            }
            if !literal.is_empty() {
                result.push(Part::Literal(std::mem::take(&mut literal)))
            }
            let mut field = String::new();
            let mut closed = false;
            for x in chars.by_ref() {
                if x == '}' {
                    closed = true;
                    break;
                }
                if x == '{' {
                    return Err("Invalid template braces".into());
                }
                field.push(x)
            }
            if !closed {
                return Err("Invalid template braces".into());
            }
            let (name, fmt) = field
                .split_once(':')
                .map(|(a, b)| (a, Some(b)))
                .unwrap_or((&field, None));
            if !matches!(name, "name" | "stem" | "ext" | "n" | "date") {
                return Err("Use only name/stem/ext/n/date fields; no expressions".into());
            }
            let format = if let Some(f) = fmt {
                if f.is_empty() {
                    None
                } else {
                    if name != "n" || !f.ends_with('d') {
                        return Err("Only n width up to 32 supported".into());
                    }
                    let digits = &f[..f.len() - 1];
                    let width = digits
                        .parse::<usize>()
                        .map_err(|_| "Invalid number width")?;
                    if !(1..=32).contains(&width)
                        || digits.len() > 3
                        || !digits.bytes().all(|x| x.is_ascii_digit())
                    {
                        return Err("Invalid number width".into());
                    }
                    Some((width, digits.starts_with('0')))
                }
            } else {
                None
            };
            result.push(Part::Field(name.into(), format));
        } else if c == '}' {
            if chars.peek() == Some(&'}') {
                chars.next();
                literal.push('}')
            } else {
                return Err("Invalid template braces".into());
            }
        } else {
            literal.push(c)
        }
    }
    if !literal.is_empty() {
        result.push(Part::Literal(literal))
    }
    Ok(result)
}
fn render_name(e: &Entry, o: &Options, n: u64, parts: &[Part]) -> Result<String, String> {
    let (stem, ext) = local::split_name(&e.name);
    if matches!(o.mode.as_str(), "pattern" | "date-number") {
        let mut out = String::new();
        for part in parts {
            match part {
                Part::Literal(x) => out.push_str(x),
                Part::Field(f, width) => match f.as_str() {
                    "name" => out.push_str(&e.name),
                    "stem" => out.push_str(stem),
                    "ext" => out.push_str(ext),
                    "n" => {
                        let v = if let Some((w, z)) = width {
                            if *z {
                                format!("{n:0width$}", width = *w)
                            } else {
                                format!("{n:width$}", width = *w)
                            }
                        } else {
                            n.to_string()
                        };
                        out.push_str(&v)
                    }
                    "date" => out.push_str(
                        &o.forced_date
                            .clone()
                            .or_else(|| local::day(e.mtime))
                            .ok_or("File timestamp unavailable; set explicit date")?,
                    ),
                    _ => return Err("Invalid template field".into()),
                },
            }
        }
        if out.len() > 8192 {
            return Err("Expanded template exceeds bound".into());
        }
        return Ok(out);
    }
    let nfc = stem.nfc().collect::<String>();
    let cleaned = match o.mode.as_str() {
        "normalize" => nfc
            .chars()
            .map(|c| {
                if local::invalid(c) || local::invisible(c) {
                    '_'
                } else {
                    c
                }
            })
            .collect::<String>()
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ")
            .trim_matches([' ', '.'])
            .to_owned(),
        "lowercase" => nfc.to_lowercase(),
        "spaces" => nfc.split_whitespace().collect::<Vec<_>>().join("_"),
        "slug" => {
            let mut out = String::new();
            let mut sep = false;
            for c in nfc.chars() {
                if c.is_alphanumeric() {
                    if sep && !out.is_empty() {
                        out.push('-')
                    }
                    out.extend(c.to_lowercase());
                    sep = false
                } else {
                    sep = true
                }
            }
            out
        }
        _ => return Err("Unknown naming mode".into()),
    };
    Ok(format!("{cleaned}{ext}"))
}
fn check(c: &AtomicBool) -> Result<(), String> {
    if c.load(Ordering::Relaxed) {
        Err("Preview cancelled".into())
    } else {
        Ok(())
    }
}
fn scan(
    root: &Path,
    o: &Options,
    c: &AtomicBool,
    mut progress: impl FnMut(usize),
) -> Result<(Vec<Entry>, Vec<Issue>), String> {
    let root_meta = fs::symlink_metadata(root).map_err(|_| "Folder unavailable")?;
    let mut entries = vec![];
    let mut issues = vec![];
    let mut visited = 0;
    let mut stack = vec![(root.to_owned(), String::new(), 0usize)];
    'folders: while let Some((dir, parent, depth)) = stack.pop() {
        check(c)?;
        let m = fs::symlink_metadata(&dir);
        if depth > 64
            || m.as_ref()
                .map(|m| fileguard::linked(m) || !m.is_dir() || !local::same_volume(m, &root_meta))
                .unwrap_or(true)
        {
            issues.push(issue(
                "directory-unavailable",
                &format!("Directory not traversed: {}", local::display(&parent)),
                "error",
            ));
            continue;
        }
        let list = match fs::read_dir(&dir) {
            Ok(x) => x,
            Err(_) => {
                issues.push(issue(
                    "directory-unreadable",
                    "Directory could not be enumerated",
                    "error",
                ));
                continue;
            }
        };
        for child in list {
            check(c)?;
            if visited >= o.limit {
                issues.push(issue(
                    "entry-limit",
                    "Entry limit reached; preview incomplete",
                    "error",
                ));
                break 'folders;
            }
            visited += 1;
            let child = match child {
                Ok(x) => x,
                Err(_) => {
                    issues.push(issue("entry-unavailable", "Entry unavailable", "error"));
                    continue;
                }
            };
            let name = match child.file_name().into_string() {
                Ok(x) => x,
                Err(_) => {
                    issues.push(issue(
                        "invalid-unicode",
                        "Non-Unicode entry omitted; inventory incomplete",
                        "error",
                    ));
                    continue;
                }
            };
            let relative = if parent.is_empty() {
                name.clone()
            } else {
                format!("{parent}/{name}")
            };
            let meta = fs::symlink_metadata(child.path());
            let (kind, mtime) = match meta {
                Ok(m) => {
                    let k = if fileguard::linked(&m) {
                        "link"
                    } else if !local::same_volume(&m, &root_meta) {
                        "other-volume"
                    } else if m.is_dir() {
                        "directory"
                    } else if m.is_file() {
                        "file"
                    } else {
                        "special"
                    };
                    (k, m.modified().ok())
                }
                Err(_) => ("unreadable", None),
            };
            if kind == "directory" && o.recursive && (o.include_hidden || !name.starts_with('.')) {
                stack.push((child.path(), relative.clone(), depth + 1))
            } else if matches!(kind, "other-volume" | "unreadable") {
                issues.push(issue(
                    "entry-unavailable",
                    &format!("Entry unavailable: {}", local::display(&relative)),
                    "error",
                ))
            } else if kind == "link" && o.recursive {
                issues.push(issue(
                    "link-skipped",
                    "Link/junction not traversed",
                    "warning",
                ))
            }
            entries.push(Entry {
                relative,
                name,
                parent: parent.clone(),
                kind,
                mtime,
            });
            if entries.len() % 128 == 1 {
                progress(entries.len())
            }
        }
    }
    Ok((entries, issues))
}
pub fn plan(
    root: &Path,
    o: &Options,
    c: &AtomicBool,
    progress: impl FnMut(usize),
) -> Result<Report, String> {
    fileguard::ordinary_tree(root)?;
    let root = std::path::absolute(root).map_err(|_| "Invalid folder")?;
    if root.parent().is_none() {
        return Err("Choose a specific folder, not entire drive/root".into());
    }
    if !matches!(
        o.mode.as_str(),
        "normalize" | "lowercase" | "slug" | "spaces" | "pattern" | "date-number"
    ) || o.start > 1_000_000_000
        || !(1..=1_000_000).contains(&o.limit)
        || o.selection.chars().count() > 1024
    {
        return Err("Invalid naming mode, sequence or scan limit".into());
    }
    if let Some(d) = &o.forced_date {
        if d.len() != 10
            || !chrono::NaiveDate::parse_from_str(d, "%Y-%m-%d").is_ok_and(|day| {
                use chrono::Datelike;
                (1..=9999).contains(&day.year()) && day.format("%Y-%m-%d").to_string() == *d
            })
        {
            return Err("Fixed date must be valid YYYY-MM-DD".into());
        }
    }
    let pattern = if o.mode == "pattern" {
        Some(o.pattern.clone())
    } else if o.mode == "date-number" {
        Some(DEFAULT_PATTERN.into())
    } else {
        None
    };
    let parts = if let Some(p) = &pattern {
        template(p)?
    } else {
        vec![]
    };
    let glob = local::glob_pattern(&o.selection)?;
    let (entries, global_issues) = scan(&root, o, c, progress)?;
    let mut existing: BTreeMap<String, Vec<&Entry>> = BTreeMap::new();
    for e in &entries {
        let k = local::path_key(&e.relative);
        existing.entry(k).or_default().push(e);
    }
    let mut selected = entries
        .iter()
        .filter(|e| {
            e.kind == "file"
                && (o.include_hidden || !e.name.starts_with('.'))
                && local::matches(&glob, &e.name)
        })
        .collect::<Vec<_>>();
    selected.sort_by_key(|e| (local::path_key(&e.relative), e.relative.clone()));
    let mut rows = vec![];
    let mut proposals: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    for (i, e) in selected.iter().enumerate() {
        check(c)?;
        let (new, mut issues) = match render_name(e, o, o.start + i as u64, &parts) {
            Ok(n) => {
                let i = check_name(&n);
                (n, i)
            }
            Err(err) => (e.name.clone(), vec![issue("template-error", &err, "error")]),
        };
        let dest = if e.parent.is_empty() {
            new.clone()
        } else {
            format!("{}/{new}", e.parent)
        };
        let changed = dest != e.relative;
        if !issues
            .iter()
            .any(|i| matches!(i.code.as_str(), "invalid-windows-character" | "empty-name"))
        {
            let dk = local::path_key(&dest);
            proposals.entry(dk.clone()).or_default().push(rows.len());
            if existing
                .get(&dk)
                .is_some_and(|v| v.iter().any(|x| x.relative != e.relative))
            {
                issues.push(issue(
                    "existing-destination",
                    "Destination conflicts with existing entry or entries",
                    "error",
                ))
            }
            if changed && dk == local::path_key(&e.relative) {
                issues.push(issue(
                    "spelling-only",
                    "Case/NFC/trailing spelling-only rename may require temporary name",
                    "warning",
                ))
            }
        }
        let parent = e
            .parent
            .split('/')
            .filter(|s| !s.is_empty())
            .collect::<Vec<_>>();
        if (1..=parent.len()).any(|j| {
            existing
                .get(&local::path_key(&parent[..j].join("/")))
                .is_some_and(|v| v.len() > 1)
        }) {
            issues.push(issue(
                "parent-collision",
                "Parent directory names collide under case/NFC rules",
                "error",
            ))
        }
        if parent
            .iter()
            .any(|p| check_name(p).iter().any(|x| x.severity == "error"))
        {
            issues.push(issue(
                "parent-not-portable",
                "Existing parent directory has nonportable name",
                "error",
            ))
        }
        rows.push(Row {
            original: local::display(&e.relative),
            proposed: local::display(&dest),
            changed,
            issues,
            status: String::new(),
        });
    }
    for group in proposals.values() {
        if group.len() > 1 {
            for &idx in group {
                rows[idx].issues.push(issue(
                    "planned-collision",
                    &format!(
                        "{} proposed names collide under case/NFC rules",
                        group.len()
                    ),
                    "error",
                ));
            }
        }
    }
    let mut counts = BTreeMap::new();
    for r in &mut rows {
        r.status = if r.issues.iter().any(|i| i.severity == "error") {
            "blocked"
        } else if !r.issues.is_empty() {
            "warning"
        } else if r.changed {
            "ready"
        } else {
            "unchanged"
        }
        .into();
        *counts.entry(r.status.clone()).or_default() += 1
    }
    let safe = !rows.is_empty()
        && !global_issues.iter().any(|x| x.severity == "error")
        && !counts.contains_key("blocked");
    let reverse_preview = if safe {
        rows.iter()
            .rev()
            .filter(|r| r.changed)
            .map(|r| Reverse {
                original: r.proposed.clone(),
                proposed: r.original.clone(),
            })
            .collect()
    } else {
        vec![]
    };
    Ok(Report {
        format: "renameplan-preview-1".into(),
        version: "0.2.0".into(),
        preview_only: true,
        mode: o.mode.clone(),
        pattern,
        selection: o.selection.clone(),
        recursive: o.recursive,
        include_hidden: o.include_hidden,
        start: o.start,
        fixed_date: o.forced_date.clone(),
        entries_examined: entries.len(),
        counts,
        global_issues,
        rows,
        collision_free_preview: safe,
        reverse_preview,
    })
}
pub fn save(root: &Path, path: &Path, r: &Report) -> Result<(), String> {
    local::outside(root, path)?;
    local::save(r, path, 128 * 1024 * 1024)
}
