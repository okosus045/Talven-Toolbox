pub mod fileguard;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::UnicodeNormalization;
#[derive(Clone, Debug, Serialize)]
pub struct Finding {
    pub path: String,
    pub kind: String,
    pub message: String,
    pub suggested_name: Option<String>,
    pub related: Vec<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub root: String,
    pub destination_prefix_units: usize,
    pub findings: Vec<Finding>,
    pub entries: usize,
    pub directories: usize,
    pub files: usize,
    pub excluded: usize,
    pub collisions: usize,
    pub cancelled: bool,
    pub truncated: bool,
}
pub fn units(s: &str) -> usize {
    s.encode_utf16().count()
}
fn hidden(c: char) -> bool {
    matches!(c,'\u{00ad}'|'\u{061c}'|'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}')
}
fn clean(s: &str) -> String {
    s.chars()
        .map(|c| {
            if c.is_control() || hidden(c) {
                format!("\\u{:04x}", c as u32)
            } else {
                c.to_string()
            }
        })
        .collect()
}
fn key(s: &str) -> String {
    s.trim_end_matches([' ', '.'])
        .nfc()
        .collect::<String>()
        .case_fold()
        .collect()
}
fn reserved(name: &str) -> bool {
    let b = name
        .trim_end_matches([' ', '.'])
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end_matches(' ')
        .to_uppercase();
    matches!(
        b.as_str(),
        "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$"
    ) || ["COM", "LPT"].iter().any(|a| {
        b.strip_prefix(*a).is_some_and(|x| {
            matches!(
                x,
                "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
            )
        })
    })
}
fn invalid(c: char) -> bool {
    (c as u32) < 32 || "<>:\"/\\|?*".contains(c)
}
fn fits(s: &str, u: usize, b: usize) -> bool {
    units(s) <= u && s.len() <= b
}
fn trim(s: &str, u: usize, b: usize) -> String {
    let mut out = String::new();
    let mut used = 0;
    for c in s.chars() {
        if used + c.len_utf16() > u || out.len() + c.len_utf8() > b {
            break;
        }
        used += c.len_utf16();
        out.push(c)
    }
    out
}
fn shorter(name: &str, u: usize, b: usize, suffix: &str) -> Option<String> {
    if u == 0 || b == 0 {
        return None;
    }
    let (mut stem, mut ext) = (name, String::new());
    if let Some((a, z)) = name.rsplit_once('.') {
        if !a.is_empty() && !z.is_empty() && units(z) <= 16 && z.len() <= 24 {
            stem = a;
            ext = format!(".{z}")
        }
    }
    if !fits(&format!("{suffix}{ext}_"), u, b) {
        ext.clear();
        stem = name
    }
    let tail = format!("{suffix}{ext}");
    let tu = units(&tail);
    let tb = tail.len();
    if tu >= u || tb >= b {
        return None;
    }
    let mut base = trim(stem, u - tu, b - tb)
        .trim_end_matches([' ', '.'])
        .to_owned();
    if base.is_empty() {
        base = "_".into()
    }
    let mut candidate = format!("{base}{tail}")
        .trim_end_matches([' ', '.'])
        .to_owned();
    if reserved(&candidate) {
        base = trim(&format!("_{base}"), u - tu, b - tb);
        candidate = format!("{base}{tail}")
            .trim_end_matches([' ', '.'])
            .to_owned()
    }
    if candidate.is_empty() || reserved(&candidate) || !fits(&candidate, u, b) {
        None
    } else {
        Some(candidate)
    }
}
fn sanitize(name: &str, u: usize, b: usize) -> Option<String> {
    let mut value = name
        .nfc()
        .map(|c| if invalid(c) || hidden(c) { '_' } else { c })
        .collect::<String>()
        .trim_end_matches([' ', '.'])
        .to_owned();
    if value.is_empty() {
        value = "unnamed".into()
    }
    if reserved(&value) {
        value.insert(0, '_')
    }
    shorter(&value, u, b, "")
}
fn row(path: &str, kind: &str, message: &str) -> Finding {
    Finding {
        path: path.into(),
        kind: kind.into(),
        message: message.into(),
        suggested_name: None,
        related: vec![],
    }
}
fn shown(parent: &[String], name: &str) -> String {
    let mut p = parent.iter().map(|x| clean(x)).collect::<Vec<_>>();
    if !name.is_empty() {
        p.push(clean(name))
    }
    if p.is_empty() {
        ".".into()
    } else {
        p.join("/")
    }
}
fn portability(name: &str, parent: &[String], prefix: usize) -> Vec<Finding> {
    let path = shown(parent, name);
    let mut rows = vec![];
    let mut add = |k, m| rows.push(row(&path, k, m));
    if name.chars().any(invalid) {
        add(
            "WINDOWS_INVALID_CHAR",
            "Reserved Windows character or control",
        )
    }
    if name.chars().any(hidden) {
        add(
            "INVISIBLE_FORMAT",
            "Invisible format or bidi character; name may be misleading",
        );
    }
    if name.ends_with([' ', '.']) {
        add("WINDOWS_TRAILING", "Trailing spaces or dots")
    }
    if reserved(name) {
        add("WINDOWS_DEVICE_NAME", "Reserved Windows device basename")
    }
    if name.nfc().collect::<String>() != name {
        add("NON_NFC", "Name is not NFC-normalized")
    }
    if units(name) > 255 {
        add(
            "WINDOWS_COMPONENT_LENGTH",
            "Component exceeds 255 UTF-16 units",
        )
    }
    if name.len() > 255 {
        add("UTF8_COMPONENT_LENGTH", "Component exceeds 255 UTF-8 bytes")
    }
    let rel16 = parent.iter().map(|p| units(p) + 1).sum::<usize>() + units(name);
    let rel8 = parent.iter().map(|p| p.len() + 1).sum::<usize>() + name.len();
    if prefix + rel16 >= 260 {
        add(
            "WINDOWS_LEGACY_LENGTH",
            "Estimated destination path exceeds legacy visible 259 UTF-16 units",
        )
    }
    if rel8 >= 4096 {
        add(
            "POSIX_PATH_LENGTH",
            "Relative path exceeds common 4095 bytes",
        )
    }
    rows
}
pub fn audit_names(names: &[String], parent: &[String], prefix: usize) -> (Vec<Finding>, usize) {
    let unique = names.iter().cloned().collect::<BTreeSet<_>>();
    let mut groups: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let mut all = BTreeMap::new();
    for name in unique {
        groups.entry(key(&name)).or_default().push(name.clone());
        all.insert(name.clone(), portability(&name, parent, prefix));
    }
    let mut collisions = 0;
    for group in groups.values() {
        if group.len() < 2 {
            continue;
        }
        collisions += 1;
        let mut nfc: BTreeMap<String, usize> = BTreeMap::new();
        let mut cases: BTreeMap<String, usize> = BTreeMap::new();
        for n in group {
            *nfc.entry(n.nfc().collect()).or_default() += 1;
            *cases.entry(n.case_fold().collect()).or_default() += 1
        }
        for n in group {
            let nk = n.nfc().collect::<String>();
            let ck = n.case_fold().collect::<String>();
            let (kind, msg) = if nfc[&nk] > 1 {
                (
                    "NFC_COLLISION",
                    "Sibling names collide after NFC normalization",
                )
            } else if cases[&ck] > 1 {
                ("CASE_COLLISION", "Sibling names collide under case folding")
            } else {
                (
                    "PORTABLE_COLLISION",
                    "Sibling names collide under portable normalization",
                )
            };
            let mut r = row(&shown(parent, n), kind, msg);
            r.related = group
                .iter()
                .filter(|x| *x != n)
                .take(16)
                .map(|x| clean(x))
                .collect();
            all.get_mut(n).unwrap().push(r);
        }
    }
    let used = groups.keys().cloned().collect::<BTreeSet<_>>();
    let mut allocated = BTreeSet::new();
    let mut next_suffix: BTreeMap<String, usize> = BTreeMap::new();
    let pu = parent.iter().map(|p| units(p) + 1).sum::<usize>();
    let pb = parent.iter().map(|p| p.len() + 1).sum::<usize>();
    let maxu = 259usize.saturating_sub(prefix + pu).min(255);
    let maxb = 4095usize.saturating_sub(pb).min(255);
    for (k, group) in &groups {
        for n in group {
            let rows = all.get_mut(n).unwrap();
            if rows.is_empty() {
                continue;
            }
            let leader = &group[0] == n;
            let available = |candidate: &str, allocated: &BTreeSet<String>| {
                let c = key(candidate);
                !allocated.contains(&c) && (!used.contains(&c) || (&c == k && leader))
            };
            let base = sanitize(n, maxu, maxb);
            let mut candidate = base.clone();
            if candidate.as_deref() == Some(n.as_str()) && leader {
                candidate = None;
            } else if !candidate
                .as_deref()
                .is_some_and(|c| available(c, &allocated))
            {
                candidate = None;
                if let Some(base) = base {
                    let base_key = key(&base);
                    let start = *next_suffix.get(&base_key).unwrap_or(&2);
                    for i in start..start + 1000 {
                        if let Some(c) = shorter(&base, maxu, maxb, &format!("_{i}")) {
                            if available(&c, &allocated) {
                                candidate = Some(c);
                                next_suffix.insert(base_key, i + 1);
                                break;
                            }
                        } else {
                            break;
                        }
                    }
                }
            }
            if let Some(c) = &candidate {
                allocated.insert(key(c));
            }
            for r in rows {
                r.suggested_name = candidate.clone()
            }
        }
    }
    (all.into_values().flatten().collect(), collisions)
}
pub fn audit(
    root: &Path,
    prefix: usize,
    max_entries: usize,
    max_depth: usize,
    cancel: &AtomicBool,
    mut progress: impl FnMut(usize),
) -> Result<Report, String> {
    if prefix > 259 || !(1..=1_000_000).contains(&max_entries) || !(1..=256).contains(&max_depth) {
        return Err("Scan bounds outside supported range".into());
    }
    fileguard::ordinary_tree(root)?;
    let root = std::path::absolute(root).map_err(|_| "Invalid folder")?;
    if root.parent().is_none() {
        return Err("Select a delivery folder, not entire filesystem".into());
    }
    let mut report = Report {
        root: ".".into(),
        destination_prefix_units: prefix,
        findings: vec![],
        entries: 0,
        directories: 0,
        files: 0,
        excluded: 0,
        collisions: 0,
        cancelled: false,
        truncated: false,
    };
    let mut stack = vec![(root, Vec::<String>::new())];
    while let Some((dir, parent)) = stack.pop() {
        if cancel.load(Ordering::Relaxed) {
            report.cancelled = true;
            break;
        }
        if report.truncated {
            break;
        }
        let m = fs::symlink_metadata(&dir);
        if m.as_ref()
            .map(|x| fileguard::linked(x) || !x.is_dir())
            .unwrap_or(true)
        {
            report.excluded += 1;
            report.findings.push(row(
                &shown(&parent, ""),
                "LINK_OR_REPARSE",
                "Directory unavailable or changed; not traversed",
            ));
            continue;
        }
        let list = match fs::read_dir(&dir) {
            Ok(x) => x,
            Err(_) => {
                report.excluded += 1;
                report.findings.push(row(
                    &shown(&parent, ""),
                    "UNREADABLE_DIRECTORY",
                    "Directory entries unavailable",
                ));
                continue;
            }
        };
        let mut children = vec![];
        for e in list {
            if cancel.load(Ordering::Relaxed) {
                report.cancelled = true;
                break;
            }
            if report.entries >= max_entries {
                report.truncated = true;
                break;
            }
            report.entries += 1;
            if report.entries % 100 == 0 {
                progress(report.entries)
            }
            let e = match e {
                Ok(x) => x,
                Err(_) => {
                    report.excluded += 1;
                    report.findings.push(row(
                        &shown(&parent, ""),
                        "UNREADABLE_ENTRY",
                        "Entry metadata unavailable",
                    ));
                    continue;
                }
            };
            let name = match e.file_name().into_string() {
                Ok(x) => x,
                Err(_) => {
                    report.excluded += 1;
                    report.findings.push(row(
                        &shown(&parent, "[non-Unicode name]"),
                        "NON_UNICODE_NAME",
                        "Filename cannot be represented as Unicode; entry excluded",
                    ));
                    continue;
                }
            };
            let mut names = parent.clone();
            names.push(name.clone());
            let path = shown(&parent, &name);
            children.push(name);
            let m = match fs::symlink_metadata(e.path()) {
                Ok(m) => m,
                Err(_) => {
                    report.excluded += 1;
                    report.findings.push(row(
                        &path,
                        "UNREADABLE_ENTRY",
                        "Could not read entry metadata",
                    ));
                    continue;
                }
            };
            if fileguard::linked(&m) {
                report.excluded += 1;
                report.findings.push(row(
                    &path,
                    "LINK_OR_REPARSE",
                    "Link or reparse point; target not read",
                ))
            } else if m.is_dir() {
                report.directories += 1;
                if names.len() >= max_depth {
                    report.excluded += 1;
                    report
                        .findings
                        .push(row(&path, "DEPTH_LIMIT", "Directory depth limit reached"))
                } else {
                    stack.push((e.path(), names))
                }
            } else if m.is_file() {
                report.files += 1
            } else {
                report.excluded += 1;
                report.findings.push(row(
                    &path,
                    "SPECIAL_ENTRY",
                    "Not a regular file or directory",
                ))
            }
        }
        let (rows, collisions) = audit_names(&children, &parent, prefix);
        report.findings.extend(rows);
        report.collisions += collisions;
        if report.cancelled {
            break;
        }
    }
    report.findings.sort_by(|a, b| {
        a.path
            .to_lowercase()
            .cmp(&b.path.to_lowercase())
            .then(a.kind.cmp(&b.kind))
    });
    Ok(report)
}
pub fn save(r: &Report, p: &Path) -> Result<(), String> {
    fileguard::save_new(
        p,
        &serde_json::to_vec_pretty(r).map_err(|_| "Report encoding failed")?,
    )
}
