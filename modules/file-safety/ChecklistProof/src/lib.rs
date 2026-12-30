use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, HashSet},
    fs::{self, File, Metadata, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::UnicodeNormalization;
pub type Result<T> = std::result::Result<T, String>;
const MAX_JSON: u64 = 1024 * 1024;
const MAX_EXPECTED: usize = 3000;
const MAX_ENTRIES: usize = 20_000;
const MAX_DEPTH: usize = 64;
const MAX_HASH: u64 = 256 * 1024 * 1024;
const TOTAL_HASH: u64 = 1024 * 1024 * 1024;
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FileReq {
    pub path: String,
    #[serde(
        default,
        skip_serializing_if = "Option::is_none",
        deserialize_with = "non_null_digest"
    )]
    pub sha256: Option<String>,
}
fn non_null_digest<'de, D: serde::Deserializer<'de>>(
    d: D,
) -> std::result::Result<Option<String>, D::Error> {
    String::deserialize(d).map(Some)
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Manual {
    pub text: String,
    #[serde(default)]
    pub checked: bool,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Checklist {
    pub version: u32,
    #[serde(default)]
    pub files: Vec<FileReq>,
    #[serde(default)]
    pub manual: Vec<Manual>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Row {
    pub path: String,
    pub status: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub reason: Option<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Issue {
    pub path: String,
    pub reason: String,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub inventory_complete: bool,
    pub counts: BTreeMap<String, usize>,
    pub files: Vec<Row>,
    pub inventory_issues: Vec<Issue>,
    pub manual: Vec<Manual>,
    pub notice: String,
}
fn err<T>(msg: &str) -> Result<T> {
    Err(msg.to_string())
}
fn key(s: &str) -> String {
    s.nfc().collect::<String>().case_fold().collect::<String>()
}
fn reserved(name: &str) -> bool {
    let stem = name
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end_matches(' ')
        .to_uppercase();
    matches!(
        stem.as_str(),
        "CON" | "CONIN$" | "CONOUT$" | "PRN" | "AUX" | "NUL"
    ) || ["COM", "LPT"].iter().any(|p| {
        stem.strip_prefix(p)
            .is_some_and(|x| x.chars().count() == 1 && "123456789¹²³".contains(x))
    })
}
fn safe_relative(s: &str) -> bool {
    !s.is_empty()
        && s.chars().count() <= 1024
        && s.split('/').count() <= MAX_DEPTH
        && s.split('/').all(|p| {
            !p.is_empty()
                && p != "."
                && p != ".."
                && !p.ends_with([' ', '.'])
                && !reserved(p)
                && !p.chars().any(|c| c < ' ' || "\\:*?\"<>|".contains(c))
        })
}
pub fn validate(mut c: Checklist) -> Result<Checklist> {
    if c.version != 1 || c.files.len() > MAX_EXPECTED || c.manual.len() > MAX_EXPECTED {
        return err("Invalid or oversized checklist");
    }
    let mut keys = HashSet::new();
    for f in &mut c.files {
        if !safe_relative(&f.path) || !keys.insert(key(&f.path)) {
            return err("Unsafe, duplicate or colliding path");
        }
        if let Some(h) = &mut f.sha256 {
            if h.len() != 64 || !h.bytes().all(|b| b.is_ascii_hexdigit()) {
                return err("Invalid SHA-256 requirement");
            }
            h.make_ascii_lowercase();
        }
    }
    for k in &keys {
        for (i, _) in k.match_indices('/') {
            if keys.contains(&k[..i]) {
                return err("A required file is an ancestor of another");
            }
        }
    }
    for m in &c.manual {
        if m.text.is_empty() || m.text.chars().count() > 1000 || m.text.chars().any(|c| c < ' ') {
            return err("Invalid manual checklist text");
        }
    }
    Ok(c)
}
fn local(p: &Path) -> Result<()> {
    if cfg!(windows)
        && (p.to_string_lossy().starts_with("\\\\") || p.to_string_lossy().starts_with("//"))
    {
        return err("Remote paths unsupported");
    }
    Ok(())
}
fn link(m: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        m.file_type().is_symlink() || m.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        m.file_type().is_symlink()
    }
}
fn metadata(p: &Path) -> Result<Metadata> {
    fs::symlink_metadata(p).map_err(|_| "Path unavailable".into())
}
fn absolute(p: &Path) -> Result<PathBuf> {
    local(p)?;
    if p.is_absolute() {
        Ok(p.to_path_buf())
    } else {
        Ok(std::env::current_dir().map_err(|e| e.to_string())?.join(p))
    }
}
fn check_components(p: &Path) -> Result<PathBuf> {
    let p = absolute(p)?;
    for component in p.ancestors() {
        let m = metadata(component)?;
        if link(&m) {
            return err("Link/reparse path unsupported");
        }
    }
    Ok(p)
}
fn same(a: &Metadata, b: &Metadata) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        (
            a.dev(),
            a.ino(),
            a.len(),
            a.mtime(),
            a.mtime_nsec(),
            a.ctime(),
            a.ctime_nsec(),
        ) == (
            b.dev(),
            b.ino(),
            b.len(),
            b.mtime(),
            b.mtime_nsec(),
            b.ctime(),
            b.ctime_nsec(),
        )
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        (
            a.file_size(),
            a.last_write_time(),
            a.creation_time(),
            a.file_attributes(),
        ) == (
            b.file_size(),
            b.last_write_time(),
            b.creation_time(),
            b.file_attributes(),
        )
    }
    #[cfg(not(any(unix, windows)))]
    {
        a.len() == b.len() && a.modified().ok() == b.modified().ok()
    }
}
#[cfg(windows)]
fn win_id(f: &File) -> Result<(u32, u64)> {
    use std::os::windows::io::AsRawHandle;
    #[repr(C)]
    struct Info {
        attributes: u32,
        creation: [u32; 2],
        access: [u32; 2],
        write: [u32; 2],
        volume: u32,
        size_hi: u32,
        size_lo: u32,
        links: u32,
        index_hi: u32,
        index_lo: u32,
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn GetFileInformationByHandle(h: *mut std::ffi::c_void, info: *mut Info) -> i32;
    }
    let mut info = std::mem::MaybeUninit::<Info>::uninit();
    if unsafe { GetFileInformationByHandle(f.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return err("File identity unavailable");
    }
    let info = unsafe { info.assume_init() };
    let ino = ((info.index_hi as u64) << 32) | info.index_lo as u64;
    if ino == 0 {
        return err("File identity unavailable");
    }
    Ok((info.volume, ino))
}
fn final_identity(f: &File, p: &Path) -> Result<bool> {
    #[cfg(windows)]
    {
        let (new, _) = open_regular(p)?;
        Ok(win_id(f)? == win_id(&new)?)
    }
    #[cfg(not(windows))]
    {
        let _ = (f, p);
        Ok(true)
    }
}
fn open_regular(p: &Path) -> Result<(File, Metadata)> {
    let initial = metadata(p)?;
    if !initial.is_file() || link(&initial) {
        return err("Select regular file");
    }
    let mut opts = OpenOptions::new();
    opts.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        opts.custom_flags(0x00200000);
    }
    let f = opts.open(p).map_err(|_| "File unavailable".to_string())?;
    let opened = f.metadata().map_err(|_| "File unavailable".to_string())?;
    if !opened.is_file() || link(&opened) || !same(&initial, &opened) {
        return err("File changed before reading");
    }
    Ok((f, opened))
}
pub fn load(p: &Path) -> Result<Checklist> {
    let p = check_components(p)?;
    let (mut f, m) = open_regular(&p)?;
    let mut raw = Vec::new();
    Read::by_ref(&mut f)
        .take(MAX_JSON + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Cannot read checklist".to_string())?;
    if raw.len() as u64 > MAX_JSON {
        return err("Checklist exceeds 1 MiB");
    }
    if !same(&m, &f.metadata().map_err(|e| e.to_string())?)
        || !same(&m, &metadata(&p)?)
        || !final_identity(&f, &p)?
    {
        return err("Checklist changed during reading");
    }
    let raw = raw.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(&raw);
    validate(serde_json::from_slice(raw).map_err(|_| "Invalid UTF-8 JSON checklist".to_string())?)
}
fn inventory(root: &Path) -> (BTreeMap<String, String>, Vec<Issue>, bool) {
    let mut entries = BTreeMap::new();
    let mut issues = vec![];
    let mut complete = true;
    let mut seen = 0usize;
    let mut stack = vec![(root.to_path_buf(), String::new(), 0usize)];
    let mut visited = vec![];
    while let Some((folder, prefix, depth)) = stack.pop() {
        let m = match metadata(&folder) {
            Ok(m) if m.is_dir() && !link(&m) => m,
            _ => {
                issues.push(Issue {
                    path: prefix.clone(),
                    reason: "directory unavailable".into(),
                });
                complete = false;
                continue;
            }
        };
        visited.push((folder.clone(), prefix.clone(), m));
        match fs::read_dir(&folder) {
            Err(_) => {
                issues.push(Issue {
                    path: prefix,
                    reason: "directory unavailable".into(),
                });
                complete = false;
            }
            Ok(iter) => {
                for child in iter {
                    seen += 1;
                    if seen > MAX_ENTRIES {
                        issues.push(Issue {
                            path: "".into(),
                            reason: "entry limit reached".into(),
                        });
                        return (entries, issues, false);
                    }
                    let child = match child {
                        Ok(c) => c,
                        Err(_) => {
                            complete = false;
                            continue;
                        }
                    };
                    let Some(name) = child.file_name().to_str().map(str::to_owned) else {
                        complete = false;
                        issues.push(Issue {
                            path: prefix.clone(),
                            reason: "non-Unicode entry".into(),
                        });
                        continue;
                    };
                    let rel = if prefix.is_empty() {
                        name
                    } else {
                        format!("{prefix}/{name}")
                    };
                    let kind = match metadata(&child.path()) {
                        Ok(m) if link(&m) => "link",
                        Ok(m) if m.is_dir() => {
                            if depth + 1 >= MAX_DEPTH {
                                complete = false;
                                issues.push(Issue {
                                    path: rel.clone(),
                                    reason: "depth limit reached".into(),
                                });
                            } else {
                                stack.push((child.path(), rel.clone(), depth + 1));
                            }
                            "directory"
                        }
                        Ok(m) if m.is_file() => "file",
                        Ok(_) => "unsupported",
                        Err(_) => {
                            complete = false;
                            "unreadable"
                        }
                    };
                    entries.insert(rel, kind.into());
                }
            }
        }
    }
    for (path, rel, m) in visited {
        if !metadata(&path).is_ok_and(|n| n.is_dir() && !link(&n) && same(&m, &n)) {
            complete = false;
            issues.push(Issue {
                path: rel,
                reason: "directory changed during scan".into(),
            });
        }
    }
    (entries, issues, complete)
}
fn hash(p: &Path, budget: u64) -> Result<(String, u64)> {
    let p = check_components(p)?;
    let (mut f, before) = open_regular(&p)?;
    let limit = MAX_HASH.min(budget);
    if before.len() > limit {
        return err("hash byte limit");
    }
    let mut h = Sha256::new();
    let mut used = 0;
    let mut buf = vec![0; 1024 * 1024];
    loop {
        let cap = (limit - used + 1).min(buf.len() as u64) as usize;
        let n = f
            .read(&mut buf[..cap])
            .map_err(|_| "file unavailable".to_string())?;
        if n == 0 {
            break;
        }
        used += n as u64;
        if used > limit {
            return err("hash byte limit");
        }
        h.update(&buf[..n]);
    }
    let after = f.metadata().map_err(|_| "file unavailable".to_string())?;
    let final_m = metadata(&p)?;
    if !final_m.is_file()
        || link(&final_m)
        || used != before.len()
        || !same(&before, &after)
        || !same(&after, &final_m)
        || !final_identity(&f, &p)?
    {
        return err("file changed during hashing");
    }
    Ok((format!("{:x}", h.finalize()), used))
}
pub fn audit(root: &Path, c: &Checklist) -> Result<Report> {
    let c = validate(c.clone())?;
    let root = check_components(root)?;
    if !metadata(&root)?.is_dir() {
        return err("Select regular local folder");
    }
    let (entries, issues, complete) = inventory(&root);
    let mut rows = vec![];
    let mut budget = TOTAL_HASH;
    let required: HashSet<_> = c.files.iter().map(|f| f.path.as_str()).collect();
    for item in &c.files {
        let kind = entries.get(&item.path).map(String::as_str);
        let mut reason = None;
        let status = match kind {
            Some("file") => {
                if let Some(expected) = &item.sha256 {
                    let p = root.join(&item.path);
                    let charge = MAX_HASH.min(budget);
                    match hash(&p, budget) {
                        Ok((h, used)) => {
                            budget = budget.saturating_sub(used);
                            if &h == expected {
                                "hash-match"
                            } else {
                                "hash-mismatch"
                            }
                        }
                        Err(e) => {
                            budget = budget.saturating_sub(charge);
                            reason = Some(e);
                            "unknown"
                        }
                    }
                } else if check_components(&root.join(&item.path))
                    .and_then(|p| metadata(&p))
                    .is_ok_and(|m| m.is_file() && !link(&m))
                {
                    "present-unverified"
                } else {
                    reason = Some("file unavailable".into());
                    "unknown"
                }
            }
            Some(k) => {
                reason = Some(k.into());
                "unknown"
            }
            None if item.path.match_indices('/').any(|(i, _)| {
                entries
                    .get(&item.path[..i])
                    .is_some_and(|k| k != "directory")
            }) =>
            {
                reason = Some("ancestor is not a normal directory".into());
                "unknown"
            }
            None if complete => "missing",
            None => {
                reason = Some("inventory incomplete".into());
                "unknown"
            }
        };
        rows.push(Row {
            path: item.path.clone(),
            status: status.into(),
            reason,
        });
    }
    for (path, kind) in entries {
        if !required.contains(path.as_str()) && kind != "directory" {
            rows.push(Row {
                path,
                status: if kind == "file" { "extra" } else { "unknown" }.into(),
                reason: Some(if kind == "file" {
                    "not required".into()
                } else {
                    kind
                }),
            });
        }
    }
    let mut counts = BTreeMap::new();
    for row in &rows {
        *counts.entry(row.status.clone()).or_insert(0) += 1;
    }
    Ok(Report{inventory_complete:complete,counts,files:rows,inventory_issues:issues,manual:c.manual,notice:"Evidence only; present-unverified checks existence, not content. No original files changed.".into()})
}
pub fn save_new<T: Serialize>(path: &Path, data: &T) -> Result<()> {
    local(path)?;
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new destination (no overwrite)".to_string())?;
    serde_json::to_writer_pretty(&mut f, data).map_err(|e| e.to_string())?;
    f.write_all(b"\n").map_err(|e| e.to_string())?;
    Ok(())
}
