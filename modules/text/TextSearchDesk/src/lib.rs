pub mod fileguard;
use serde::Serialize;
use std::{
    collections::BTreeMap,
    fs,
    io::Read,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
#[derive(Clone, Copy)]
pub struct Limits {
    pub file_bytes: u64,
    pub total_bytes: u64,
    pub rows: usize,
    pub entries: usize,
    pub depth: usize,
}
impl Default for Limits {
    fn default() -> Self {
        Self {
            file_bytes: 1024 * 1024,
            total_bytes: 32 * 1024 * 1024,
            rows: 500,
            entries: 20000,
            depth: 32,
        }
    }
}
impl Limits {
    fn valid(self) -> bool {
        (1..=4 * 1024 * 1024).contains(&self.file_bytes)
            && (1..=128 * 1024 * 1024).contains(&self.total_bytes)
            && (1..=5000).contains(&self.rows)
            && (1..=100000).contains(&self.entries)
            && (1..=64).contains(&self.depth)
    }
}
#[derive(Clone, Debug, Serialize)]
pub struct Match {
    pub path: String,
    pub line: usize,
    #[serde(skip_serializing)]
    pub snippet: Option<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub format: u8,
    pub scanned: usize,
    pub bytes_read: u64,
    pub entries_seen: usize,
    pub skip: BTreeMap<String, usize>,
    pub stop: String,
    #[serde(rename = "matches")]
    pub results: Vec<Match>,
}
impl Report {
    fn new() -> Self {
        Self {
            format: 1,
            scanned: 0,
            bytes_read: 0,
            entries_seen: 0,
            skip: BTreeMap::new(),
            stop: "complete".into(),
            results: vec![],
        }
    }
    fn count(&mut self, k: &str) {
        *self.skip.entry(k.into()).or_default() += 1
    }
}
fn folded(s: &str) -> String {
    s.case_fold().collect()
}
fn clean(s: &str) -> String {
    s.chars().map(|c|{
        let v=c as u32;
        let format=matches!(v,0x00ad|0x0600..=0x0605|0x061c|0x06dd|0x070f|0x0890..=0x0891|0x08e2|0x180e|0x200b..=0x200f|0x202a..=0x202e|0x2060..=0x206f|0xfeff|0xfff9..=0xfffb|0x110bd|0x110cd|0x13430..=0x13440|0x1bca0..=0x1bca3|0x1d173..=0x1d17a|0xe0001|0xe0020..=0xe007f);
        if c.is_control()||format{format!("\\u{:04x}",v)}else{c.to_string()}
    }).collect()
}
fn secret(name: &str) -> bool {
    let n = folded(name);
    let list="secret secrets password passwords passwd credential credentials token tokens key keys private auth apikey api_key api-key id_rsa id_ed25519 wallet session sessions keystore cookie cookies";
    let skip =
        "node_modules vendor __pycache__ target dist build venv env private secrets credentials";
    let ext = "pem key pfx p12 kdbx env jks crt";
    n.starts_with('.')
        || skip.split_whitespace().any(|x| x == n)
        || extension(&n).is_some_and(|x| ext.split_whitespace().any(|e| e == x))
        || n.split(|c: char| !c.is_ascii_alphanumeric())
            .any(|x| list.split_whitespace().any(|k| k == x))
        || [
            "apikey",
            "api_key",
            "api-key",
            "access_token",
            "accesstoken",
            "id_rsa",
            "id_ed25519",
            "github_pat_",
            "ghp_",
            "gho_",
            "ghu_",
            "ghs_",
            "ghr_",
            "sk-",
        ]
        .iter()
        .any(|x| n.contains(x))
        || n.as_bytes().windows(20).any(|w| {
            (w.starts_with(b"akia") || w.starts_with(b"asia"))
                && w.iter().all(u8::is_ascii_alphanumeric)
        })
}
fn extension(name: &str) -> Option<&str> {
    name.rsplit_once('.').map(|x| x.1)
}
fn supported(name: &str) -> bool {
    let n = name.to_ascii_lowercase();
    let names =
        "readme license licence makefile dockerfile cmakelists.txt changelog authors notice";
    let exts="txt md markdown rst csv tsv json jsonl yaml yml toml xml html htm css js jsx ts tsx py rs c h cpp hpp cc cs java kt kts go rb php lua sh ps1 bat cmd sql ini conf cfg properties gradle tvn log vue svelte tex adoc diff patch";
    names.split_whitespace().any(|x| x == n)
        || extension(&n).is_some_and(|x| exts.split_whitespace().any(|e| e == x))
}
fn decode(raw: &[u8]) -> Option<String> {
    if raw.starts_with(&[0xff, 0xfe, 0, 0]) || raw.starts_with(&[0, 0, 0xfe, 0xff]) {
        return None;
    }
    let s = if raw.starts_with(&[0xff, 0xfe]) || raw.starts_with(&[0xfe, 0xff]) {
        let le = raw[0] == 0xff;
        let body = &raw[2..];
        if body.len() % 2 != 0 {
            return None;
        }
        String::from_utf16(
            &body
                .chunks_exact(2)
                .map(|p| {
                    if le {
                        u16::from_le_bytes([p[0], p[1]])
                    } else {
                        u16::from_be_bytes([p[0], p[1]])
                    }
                })
                .collect::<Vec<_>>(),
        )
        .ok()?
    } else {
        String::from_utf8(
            raw.strip_prefix(&[0xef, 0xbb, 0xbf])
                .unwrap_or(raw)
                .to_vec(),
        )
        .ok()?
    };
    if s.contains('\0') {
        None
    } else {
        Some(s)
    }
}
fn text_lines(text: &str) -> impl Iterator<Item = &str> {
    let mut remaining = text;
    std::iter::from_fn(move || {
        if remaining.is_empty() {
            return None;
        }
        let sep = remaining.char_indices().find(|(_, c)| {
            matches!(
                *c,
                '\n' | '\r'
                    | '\u{000b}'
                    | '\u{000c}'
                    | '\u{001c}'
                    | '\u{001d}'
                    | '\u{001e}'
                    | '\u{0085}'
                    | '\u{2028}'
                    | '\u{2029}'
            )
        });
        if let Some((i, c)) = sep {
            let original = remaining;
            let mut end = i + c.len_utf8();
            if c == '\r' && original[end..].starts_with('\n') {
                end += 1
            }
            remaining = &original[end..];
            Some(&original[..i])
        } else {
            let original = remaining;
            remaining = "";
            Some(original)
        }
    })
}
fn preview(line: &str, needle: &str, ignore: bool) -> String {
    let hay = if ignore {
        folded(line)
    } else {
        line.to_owned()
    };
    let at = hay.find(needle).unwrap_or(0);
    let chars: Vec<char> = line.chars().collect();
    let mut pos = 0;
    let mut index = 0;
    for (i, c) in chars.iter().enumerate() {
        let len = if ignore {
            folded(&c.to_string()).len()
        } else {
            c.len_utf8()
        };
        if pos + len > at {
            index = i;
            break;
        }
        pos += len;
    }
    let start = index.saturating_sub(70);
    let end = (index + 130).min(chars.len());
    format!(
        "{}{}{}",
        if start > 0 { "…" } else { "" },
        clean(&chars[start..end].iter().collect::<String>()),
        if end < chars.len() { "…" } else { "" }
    )
}
pub fn search(
    root: &Path,
    query: &str,
    ignore: bool,
    snippets: bool,
    limits: Limits,
    cancel: &AtomicBool,
) -> Result<Report, String> {
    if query.is_empty()
        || query.chars().count() > 256
        || query.contains(['\n', '\r', '\0'])
        || !limits.valid()
    {
        return Err("Invalid query or scan limits".into());
    }
    fileguard::ordinary_tree(root)?;
    let root = std::path::absolute(root).map_err(|_| "Invalid folder")?;
    let needle = if ignore {
        folded(query)
    } else {
        query.to_owned()
    };
    let mut report = Report::new();
    struct Scan<'a> {
        root: &'a Path,
        needle: &'a str,
        ignore: bool,
        snippets: bool,
        limits: Limits,
        cancel: &'a AtomicBool,
        r: &'a mut Report,
    }
    impl Scan<'_> {
        fn stop(&mut self) -> bool {
            let reason = if self.cancel.load(Ordering::Relaxed) {
                "cancelled"
            } else if self.r.results.len() >= self.limits.rows {
                "row_limit"
            } else if self.r.entries_seen >= self.limits.entries {
                "entry_limit"
            } else if self.r.bytes_read >= self.limits.total_bytes {
                "byte_limit"
            } else {
                return false;
            };
            self.r.stop = reason.into();
            true
        }
        fn walk(&mut self, folder: &Path, depth: usize) {
            if self.stop() {
                return;
            }
            let m = match fs::symlink_metadata(folder) {
                Ok(m) => m,
                Err(_) => {
                    self.r.count("unreadable_directory");
                    return;
                }
            };
            if fileguard::linked(&m) || !m.is_dir() {
                self.r.count("link_or_special");
                return;
            }
            let entries = match fs::read_dir(folder) {
                Ok(e) => e,
                Err(_) => {
                    self.r.count("unreadable_directory");
                    return;
                }
            };
            for e in entries {
                if self.stop() {
                    return;
                }
                self.r.entries_seen += 1;
                let e = match e {
                    Ok(e) => e,
                    Err(_) => {
                        self.r.count("unreadable");
                        continue;
                    }
                };
                let name = match e.file_name().into_string() {
                    Ok(n) => n,
                    Err(_) => {
                        self.r.count("unsupported_name");
                        continue;
                    }
                };
                if secret(&name) {
                    self.r.count("excluded_name");
                    continue;
                }
                let p = e.path();
                let m = match fs::symlink_metadata(&p) {
                    Ok(m) => m,
                    Err(_) => {
                        self.r.count("unreadable");
                        continue;
                    }
                };
                if fileguard::linked(&m) {
                    self.r.count("link_or_special")
                } else if m.is_dir() {
                    if depth >= self.limits.depth {
                        self.r.count("depth_limit")
                    } else {
                        self.walk(&p, depth + 1)
                    }
                } else if m.is_file() && supported(&name) {
                    self.file(&p, &m)
                } else {
                    self.r.count("unsupported_type")
                }
                if self.r.stop != "complete" {
                    return;
                }
            }
        }
        fn file(&mut self, p: &Path, m: &fs::Metadata) {
            if m.len() > self.limits.file_bytes {
                self.r.count("large_file");
                return;
            }
            if m.len() > self.limits.total_bytes - self.r.bytes_read {
                self.r.count("remaining_budget");
                return;
            }
            let (mut f, opened) = match fileguard::open_regular(p, self.limits.file_bytes, true) {
                Ok(x) => x,
                Err(_) => {
                    self.r.count("link_or_unreadable");
                    return;
                }
            };
            if !fileguard::same(m, &opened) {
                self.r.count("changed");
                return;
            }
            let mut raw = Vec::with_capacity(opened.len() as usize);
            let mut buf = [0u8; 65536];
            let mut left = opened.len();
            while left > 0 {
                if self.cancel.load(Ordering::Relaxed) {
                    self.r.stop = "cancelled".into();
                    return;
                }
                let cap = left.min(buf.len() as u64) as usize;
                let n = match f.read(&mut buf[..cap]) {
                    Ok(0) | Err(_) => {
                        self.r.count("changed_or_unreadable");
                        return;
                    }
                    Ok(n) => n,
                };
                left -= n as u64;
                self.r.bytes_read += n as u64;
                raw.extend_from_slice(&buf[..n]);
            }
            if !fileguard::unchanged(p, &f, &opened, raw.len() as u64) {
                self.r.count("changed");
                return;
            }
            let decoded = match decode(&raw) {
                Some(t) => t,
                None => {
                    self.r.count("unsupported_encoding_or_binary");
                    return;
                }
            };
            self.r.scanned += 1;
            let rel = match p.strip_prefix(self.root).ok().and_then(|path| {
                path.components()
                    .map(|c| c.as_os_str().to_str())
                    .collect::<Option<Vec<_>>>()
            }) {
                Some(s) => clean(&s.join("/")),
                None => {
                    self.r.count("unsupported_name");
                    return;
                }
            };
            for (i, line) in text_lines(&decoded).enumerate() {
                if self.cancel.load(Ordering::Relaxed) {
                    self.r.stop = "cancelled".into();
                    return;
                }
                if (if self.ignore {
                    folded(line)
                } else {
                    line.to_owned()
                })
                .contains(self.needle)
                {
                    self.r.results.push(Match {
                        path: rel.clone(),
                        line: i + 1,
                        snippet: self
                            .snippets
                            .then(|| preview(line, self.needle, self.ignore)),
                    });
                    if self.r.results.len() >= self.limits.rows {
                        self.r.stop = "row_limit".into();
                        return;
                    }
                }
            }
        }
    }
    Scan {
        root: &root,
        needle: &needle,
        ignore,
        snippets,
        limits,
        cancel,
        r: &mut report,
    }
    .walk(&root, 0);
    if cancel.load(Ordering::Relaxed) {
        report.stop = "cancelled".into()
    }
    Ok(report)
}
pub fn export(report: &Report, path: &Path) -> Result<(), String> {
    fileguard::save_new(
        path,
        &serde_json::to_vec_pretty(report).map_err(|_| "Report encoding failed")?,
    )
}
#[cfg(test)]
mod tests {
    use super::*;
    fn temp() -> std::path::PathBuf {
        let p = std::env::temp_dir().join(format!(
            "textsearch-{}-{:?}",
            std::process::id(),
            std::thread::current().id()
        ));
        let _ = fs::create_dir_all(&p);
        if cfg!(windows) {
            p
        } else {
            p.canonicalize().unwrap()
        }
    }
    #[test]
    fn literal_and_redacted() {
        let p = temp();
        fs::write(p.join("a.txt"), "Straße fixture\n.*\n").unwrap();
        let r = search(
            &p,
            "STRASSE",
            true,
            true,
            Limits::default(),
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(r.results[0].line, 1);
        assert!(r.results[0].snippet.as_ref().unwrap().contains("fixture"));
        assert!(!serde_json::to_string(&r).unwrap().contains("fixture"));
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn secrets() {
        assert!(secret("ghp_FIXTURE_ONLY.txt"));
        assert!(secret("password=FIXTURE.txt"));
        assert!(!secret("README.md"));
    }
    #[test]
    fn utf16() {
        assert_eq!(decode(&[0xff, 0xfe, 0x41, 0]).unwrap(), "A");
        assert!(decode(&[0, 0]).is_none());
    }
    #[test]
    fn cancel() {
        let p = temp();
        let r = search(
            &p,
            "a",
            false,
            false,
            Limits::default(),
            &AtomicBool::new(true),
        )
        .unwrap();
        assert_eq!(r.stop, "cancelled");
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn cap() {
        let p = temp();
        fs::write(p.join("a.txt"), "a\na\na\n").unwrap();
        let r = search(
            &p,
            "a",
            false,
            false,
            Limits {
                rows: 1,
                ..Limits::default()
            },
            &AtomicBool::new(false),
        )
        .unwrap();
        assert_eq!(r.stop, "row_limit");
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn exclusive() {
        let p = temp();
        let f = p.join("out.json");
        fileguard::save_new(&f, b"1").unwrap();
        assert!(fileguard::save_new(&f, b"2").is_err());
        assert_eq!(fs::read(&f).unwrap(), b"1");
        fs::remove_dir_all(p).unwrap();
    }
    #[cfg(unix)]
    #[test]
    fn links() {
        let p = temp();
        fs::write(p.join("a.txt"), "needle").unwrap();
        std::os::unix::fs::symlink(p.join("a.txt"), p.join("b.txt")).unwrap();
        fs::hard_link(p.join("a.txt"), p.join("c.txt")).unwrap();
        let r = search(
            &p,
            "needle",
            false,
            false,
            Limits::default(),
            &AtomicBool::new(false),
        )
        .unwrap();
        assert!(r.results.is_empty());
        fs::remove_dir_all(p).unwrap();
    }
}
