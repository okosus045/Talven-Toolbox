pub mod fileguard;
pub mod local;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::Read,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
#[derive(Clone, Debug, Serialize)]
pub struct Rule {
    pub kind: String,
    pub pattern: String,
    pub folder: String,
}
const MAX_RULES: usize = 50;
fn extension(name: &str) -> String {
    local::split_name(name).1.to_lowercase()
}
fn ext_ok(e: &str) -> bool {
    e.starts_with('.')
        && (2..=25).contains(&e.len())
        && e[1..]
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'+' | b'-'))
}
fn category(name: &str) -> &'static str {
    let e = extension(name);
    if e.is_empty() {
        return "No extension";
    }
    for (k, v) in [
        (
            "Images",
            "png jpg jpeg gif webp bmp tif tiff svg heic raw ico",
        ),
        ("Videos", "mp4 mkv mov avi webm m4v wmv mpeg mpg"),
        ("Audio", "mp3 wav flac ogg opus aac m4a wma"),
        (
            "Documents",
            "txt md pdf doc docx xls xlsx ppt pptx csv rtf odt ods",
        ),
        ("Archives", "zip 7z rar tar gz xz bz2 iso"),
        (
            "Code",
            "py c cpp h rs js ts java cs go html css json xml yaml yml toml lua tvn",
        ),
        ("Programs", "exe dll msi so dylib apk jar bat cmd ps1"),
    ] {
        if v.split_whitespace().any(|x| e.trim_start_matches('.') == x) {
            return k;
        }
    }
    "Other"
}
pub fn safe_relative(p: &str) -> bool {
    !p.is_empty()
        && p.len() <= 4096
        && !p.starts_with(['/', '\\'])
        && !p.contains('\\')
        && p.as_bytes().get(1) != Some(&b':')
        && p.split('/').all(|c| {
            !matches!(c, "" | "." | "..")
                && !c.ends_with(['.', ' '])
                && !local::reserved(c)
                && c.len() <= 255
                && c.encode_utf16().count() <= 255
                && !c.chars().any(|x| local::invalid(x) || local::invisible(x))
        })
}
fn date_valid(s: &str) -> bool {
    let full = match s.len() {
        4 => format!("{s}-01-01"),
        7 => format!("{s}-01"),
        10 => s.into(),
        _ => return false,
    };
    chrono::NaiveDate::parse_from_str(&full, "%Y-%m-%d").is_ok_and(|d| {
        use chrono::Datelike;
        (1..=9999).contains(&d.year()) && d.format("%Y-%m-%d").to_string() == full
    })
}
fn expand(s: &str, mut field: impl FnMut(&str) -> Option<String>) -> Result<String, String> {
    let mut out = String::new();
    let mut iter = s.chars();
    while let Some(c) = iter.next() {
        if c == '{' {
            let mut f = String::new();
            let mut closed = false;
            for c in iter.by_ref() {
                if c == '}' {
                    closed = true;
                    break;
                }
                if c == '{' {
                    return Err("Invalid destination template".into());
                }
                f.push(c)
            }
            if !closed {
                return Err("Invalid destination template".into());
            }
            out.push_str(&field(&f).ok_or("Unknown destination placeholder")?)
        } else if c == '}' {
            return Err("Invalid destination template".into());
        } else {
            out.push(c)
        }
    }
    Ok(out)
}
impl Rule {
    pub fn validate(&self) -> Result<(), String> {
        if self.pattern.is_empty()
            || self.pattern.chars().count() > 512
            || self.pattern.chars().any(local::invisible)
            || self.folder.chars().count() > 512
        {
            return Err("Invalid rule pattern or destination".into());
        }
        match self.kind.as_str() {
            "glob" => {
                if self.pattern.starts_with(['/', '\\'])
                    || self.pattern.contains('\\')
                    || self.pattern.as_bytes().get(1) == Some(&b':')
                    || self.pattern.split('/').any(|p| p == "..")
                {
                    return Err("Glob must match relative paths".into());
                }
                local::glob_pattern(&self.pattern.case_fold().collect::<String>())?;
            }
            "extension" => {
                if self.pattern.split(',').any(|p| {
                    let p = p.trim().to_lowercase();
                    p != "none" && !ext_ok(&p)
                }) {
                    return Err("Extension rule must use .ext[, .ext] or none".into());
                }
            }
            "date" => {
                if !date_valid(&self.pattern) {
                    return Err("Invalid date rule; use YYYY, YYYY-MM or YYYY-MM-DD".into());
                }
            }
            _ => return Err("Rule kind must be glob, extension or date".into()),
        }
        let example = expand(&self.folder, |f| {
            matches!(f, "year" | "month" | "extension" | "category").then(|| "Value".into())
        })?;
        if !safe_relative(&example) || example.split('/').count() > 16 {
            return Err("Destination must be portable relative folder".into());
        }
        Ok(())
    }
    fn destination(&self, name: &str, day: Option<&str>) -> Result<String, String> {
        let e = extension(name);
        let extension: String = if e.is_empty() {
            "No extension".into()
        } else if ext_ok(&e) {
            e.trim_start_matches('.').into()
        } else {
            "Other".into()
        };
        let folder = expand(&self.folder, |f| match f {
            "year" => day.and_then(|d| d.get(..4)).map(str::to_owned),
            "month" => day.and_then(|d| d.get(5..7)).map(str::to_owned),
            "extension" => Some(extension.clone()),
            "category" => Some(category(name).into()),
            _ => None,
        })?;
        let path = format!("{folder}/{name}");
        if !safe_relative(&folder) || !safe_relative(&path) {
            return Err("Expanded destination is not portable".into());
        }
        Ok(path)
    }
}
pub fn parse_rules(text: &str) -> Result<Vec<Rule>, String> {
    if text.len() > 65536 {
        return Err("Rule file exceeds 64 KiB".into());
    }
    let mut rules = vec![];
    for (i, line) in text.lines().enumerate() {
        if line.trim().is_empty() || line.trim_start().starts_with('#') {
            continue;
        }
        let parts = line.split('|').map(str::trim).collect::<Vec<_>>();
        if parts.len() != 3 {
            return Err(format!("Rule line {}: use kind|pattern|folder", i + 1));
        }
        let r = Rule {
            kind: parts[0].into(),
            pattern: parts[1].into(),
            folder: parts[2].into(),
        };
        r.validate()?;
        rules.push(r);
        if rules.len() > MAX_RULES {
            return Err("Choose 1–50 prioritized rules".into());
        }
    }
    if rules.is_empty() {
        return Err("Choose 1–50 prioritized rules".into());
    }
    Ok(rules)
}
pub fn builtin(name: &str) -> Result<Vec<Rule>, String> {
    parse_rules(match name {
        "type" => "glob|*|{category}",
        "date" => "glob|*|By date/{year}/{month}",
        "extension" => "glob|*|By extension/{extension}",
        _ => return Err("Unknown recipe".into()),
    })
}
pub fn load_rules(path: &Path) -> Result<Vec<Rule>, String> {
    let (mut f, m) = fileguard::open_regular(path, 65536, false)?;
    let mut data = vec![];
    (&mut f)
        .take(65537)
        .read_to_end(&mut data)
        .map_err(|_| "Unable to read rule file")?;
    if !fileguard::unchanged(path, &f, &m, data.len() as u64) {
        return Err("Rule file changed during reading".into());
    }
    parse_rules(std::str::from_utf8(&data).map_err(|_| "Rules must be UTF-8")?)
}
#[derive(Clone)]
struct Entry {
    path: String,
    name: String,
    kind: &'static str,
    day: Option<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Issue {
    pub code: String,
    pub path: String,
}
#[derive(Clone, Debug, Serialize)]
pub struct Proposal {
    pub source: String,
    pub destination: Option<String>,
    pub rule: Option<usize>,
    pub status: String,
    pub reasons: Vec<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub schema: u8,
    pub preview_only: bool,
    pub recursive_sources: bool,
    pub inventory_complete: bool,
    pub observed_entries: usize,
    pub rules: Vec<Rule>,
    pub counts: BTreeMap<String, usize>,
    pub issue_count: usize,
    pub issues: Vec<Issue>,
    pub proposals: Vec<Proposal>,
    pub warning: String,
}
impl Report {
    pub fn conflicts(&self) -> bool {
        !self.inventory_complete || self.counts.get("conflict").copied().unwrap_or(0) > 0
    }
}
fn check(c: &AtomicBool) -> Result<(), String> {
    if c.load(Ordering::Relaxed) {
        Err("Preview cancelled".into())
    } else {
        Ok(())
    }
}
struct Inventory {
    entries: BTreeMap<String, Entry>,
    complete: bool,
    issues: Vec<Issue>,
    count: usize,
}
impl Inventory {
    fn issue(&mut self, code: &str, rel: &str, incomplete: bool) {
        self.count += 1;
        if incomplete {
            self.complete = false
        }
        if self.issues.len() < 1000 {
            self.issues.push(Issue {
                code: code.into(),
                path: local::display(rel),
            })
        }
    }
}
fn inventory(
    root: &Path,
    max_entries: usize,
    max_depth: usize,
    c: &AtomicBool,
    mut progress: impl FnMut(usize),
) -> Result<Inventory, String> {
    let root_meta = fs::symlink_metadata(root).map_err(|_| "Folder unavailable")?;
    let mut result = Inventory {
        entries: BTreeMap::new(),
        complete: true,
        issues: vec![],
        count: 0,
    };
    let mut queue = vec![(root.to_owned(), 0usize)];
    let mut visited = 0;
    'folders: while let Some((dir, depth)) = queue.pop() {
        check(c)?;
        let rel = local::relative(root, &dir).unwrap_or_default();
        if depth >= max_depth {
            result.issue("depth-limit", &rel, true);
            continue;
        }
        let meta = fs::symlink_metadata(&dir);
        if meta
            .as_ref()
            .map(|m| !m.is_dir() || fileguard::linked(m) || !local::same_volume(m, &root_meta))
            .unwrap_or(true)
        {
            result.issue("changed-directory", &rel, true);
            continue;
        }
        let scan = match fs::read_dir(&dir) {
            Ok(x) => x,
            Err(_) => {
                result.issue("unreadable-directory", &rel, true);
                continue;
            }
        };
        for item in scan {
            check(c)?;
            if visited >= max_entries {
                result.issue("entry-limit", &rel, true);
                break 'folders;
            }
            visited += 1;
            let item = match item {
                Ok(x) => x,
                Err(_) => {
                    result.issue("unreadable", &rel, true);
                    continue;
                }
            };
            let path = item.path();
            let name = match item.file_name().into_string() {
                Ok(x) => x,
                Err(_) => {
                    result.issue("non-unicode", &rel, true);
                    continue;
                }
            };
            let full = match local::relative(root, &path) {
                Some(x) => x,
                None => {
                    result.issue("non-unicode", &rel, true);
                    continue;
                }
            };
            let (kind, day) = match fs::symlink_metadata(&path) {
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
                    (
                        k,
                        if k == "file" {
                            local::day(m.modified().ok())
                        } else {
                            None
                        },
                    )
                }
                Err(_) => ("unknown", None),
            };
            match kind {
                "directory" => queue.push((path, depth + 1)),
                "link" => result.issue("link-skipped", &full, false),
                "special" => result.issue("special-skipped", &full, false),
                "other-volume" | "unknown" => result.issue("unreadable", &full, true),
                _ => {}
            }
            result.entries.insert(
                full.clone(),
                Entry {
                    path: full,
                    name,
                    kind,
                    day,
                },
            );
            if visited % 100 == 0 {
                progress(visited)
            }
        }
    }
    progress(visited);
    Ok(result)
}
pub fn plan(
    root: &Path,
    rules: &[Rule],
    recursive: bool,
    max_entries: usize,
    max_depth: usize,
    c: &AtomicBool,
    progress: impl FnMut(usize),
) -> Result<Report, String> {
    if rules.is_empty()
        || rules.len() > MAX_RULES
        || !(1..=50000).contains(&max_entries)
        || !(1..=32).contains(&max_depth)
    {
        return Err("Invalid scan bounds or rules".into());
    }
    fileguard::ordinary_tree(root)?;
    let root = std::path::absolute(root).map_err(|_| "Invalid folder")?;
    if root.parent().is_none() {
        return Err("Choose a specific folder".into());
    }
    let mut compiled = vec![];
    for rule in rules {
        rule.validate()?;
        compiled.push(if rule.kind == "glob" {
            Some(local::glob_pattern(
                &rule.pattern.case_fold().collect::<String>(),
            )?)
        } else {
            None
        });
    }
    let inv = inventory(&root, max_entries, max_depth, c, progress)?;
    let mut existing: BTreeMap<String, Vec<&Entry>> = BTreeMap::new();
    for entry in inv.entries.values() {
        existing
            .entry(local::path_key(&entry.path))
            .or_default()
            .push(entry)
    }
    let mut selected = inv
        .entries
        .values()
        .filter(|e| e.kind == "file" && (recursive || !e.path.contains('/')))
        .collect::<Vec<_>>();
    selected.sort_by_key(|e| (e.path.case_fold().collect::<String>(), e.path.clone()));
    let mut rows = vec![];
    let mut proposed: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    let mut planned_dirs: BTreeMap<String, (BTreeSet<String>, Vec<usize>)> = BTreeMap::new();
    for e in selected {
        check(c)?;
        let mut row = Proposal {
            source: local::display(&e.path),
            destination: None,
            rule: None,
            status: "unmatched".into(),
            reasons: vec![],
        };
        let folded = e.path.case_fold().collect::<String>();
        let ext = extension(&e.name);
        let matched = rules
            .iter()
            .enumerate()
            .find(|(i, r)| match r.kind.as_str() {
                "glob" => compiled[*i]
                    .as_ref()
                    .is_some_and(|p| local::matches(p, &folded)),
                "date" => e.day.as_ref().is_some_and(|d| d.starts_with(&r.pattern)),
                "extension" => r.pattern.split(',').any(|x| {
                    x.trim()
                        .eq_ignore_ascii_case(if ext.is_empty() { "none" } else { &ext })
                }),
                _ => false,
            });
        let (index, rule) = match matched {
            Some(x) => x,
            None => {
                rows.push(row);
                continue;
            }
        };
        row.rule = Some(index + 1);
        let destination = if safe_relative(&e.path) {
            rule.destination(&e.name, e.day.as_deref())
        } else {
            Err("Invalid source".into())
        };
        let dest = match destination {
            Ok(d) => d,
            Err(_) => {
                row.status = "conflict".into();
                row.reasons.push("invalid-source-or-destination".into());
                rows.push(row);
                continue;
            }
        };
        row.destination = Some(local::display(&dest));
        let key = local::path_key(&dest);
        if dest == e.path {
            if existing.get(&key).is_some_and(|v| v.len() > 1) {
                row.status = "conflict".into();
                row.reasons.push("portable-name-collision".into())
            } else {
                row.status = "already-in-place".into()
            }
            rows.push(row);
            continue;
        }
        row.status = "proposed".into();
        proposed.entry(key.clone()).or_default().push(rows.len());
        if let Some(occ) = existing.get(&key) {
            row.reasons.push(
                if occ.iter().any(|x| x.path == dest) {
                    "destination-occupied"
                } else {
                    "portable-name-collision"
                }
                .into(),
            )
        }
        let parts = dest.split('/').collect::<Vec<_>>();
        for i in 1..parts.len() {
            let parent = parts[..i].join("/");
            let group = planned_dirs.entry(local::path_key(&parent)).or_default();
            group.0.insert(parent.clone());
            group.1.push(rows.len());
            if let Some(matches) = existing.get(&local::path_key(&parent)) {
                if matches.iter().any(|e| e.kind != "directory") {
                    row.reasons.push("destination-parent-blocked".into());
                    break;
                }
                if matches.len() > 1 || matches.iter().any(|e| e.path != parent) {
                    row.reasons.push("portable-parent-name-collision".into());
                    break;
                }
            }
        }
        rows.push(row);
    }
    for (spellings, indices) in planned_dirs.values() {
        if spellings.len() > 1 {
            for idx in indices {
                rows[*idx]
                    .reasons
                    .push("planned-portable-parent-name-collision".into());
            }
        }
    }
    for (key, group) in &proposed {
        check(c)?;
        if group.len() > 1 {
            for idx in group {
                rows[*idx]
                    .reasons
                    .push("multiple-sources-same-destination".into())
            }
        }
        let parts = key.split('/').collect::<Vec<_>>();
        for i in 1..parts.len() {
            if let Some(parents) = proposed.get(&parts[..i].join("/")) {
                for idx in group {
                    rows[*idx].reasons.push("planned-parent-is-file".into())
                }
                for idx in parents {
                    rows[*idx].reasons.push("planned-file-is-parent".into())
                }
            }
        }
    }
    let mut counts = BTreeMap::new();
    for row in &mut rows {
        row.reasons = std::mem::take(&mut row.reasons)
            .into_iter()
            .collect::<BTreeSet<_>>()
            .into_iter()
            .collect();
        if !row.reasons.is_empty() {
            row.status = "conflict".into()
        } else if row.status == "proposed" && !inv.complete {
            row.status = "unknown".into();
            row.reasons.push("inventory-incomplete".into())
        }
        *counts.entry(row.status.clone()).or_default() += 1;
    }
    Ok(Report{schema:1,preview_only:true,recursive_sources:recursive,inventory_complete:inv.complete,observed_entries:inv.entries.len(),rules:rules.to_vec(),counts,issue_count:inv.count,issues:inv.issues,proposals:rows,warning:"Preview only. No operations will be executed. Apparent free destinations are not reservations.".into()})
}
pub fn save(path: &Path, r: &Report) -> Result<(), String> {
    local::save(r, path, 64 * 1024 * 1024)
}
