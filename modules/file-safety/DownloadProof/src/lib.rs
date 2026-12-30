pub mod fileguard;
use regex::Regex;
use serde::Serialize;
use sha2::{Digest, Sha256, Sha512};
use std::{
    collections::BTreeMap,
    io::Read,
    path::Path,
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
pub const MAX_MANIFEST: u64 = 4 * 1024 * 1024;
pub const MAX_FILE: u64 = 64 * 1024 * 1024 * 1024;
pub const NOTICE:&str="Checksum matching proves byte equality to the supplied digest, not publisher identity or safety. Verify through a trusted independent source. Without a trusted expected size, truncation cannot be distinguished from another mismatch.";
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Expected {
    pub algorithm: String,
    pub digest: String,
    pub size: Option<u64>,
}
pub fn expected(digest: &str, algorithm: &str, size: Option<u64>) -> Result<Expected, String> {
    let value = digest.trim().to_ascii_lowercase();
    if value.is_empty() || !value.bytes().all(|x| x.is_ascii_hexdigit()) {
        return Err("Expected checksum must be hexadecimal".into());
    }
    let a = match (algorithm, value.len()) {
        ("auto", 64) | ("sha256", 64) => "sha256",
        ("auto", 128) | ("sha512", 128) => "sha512",
        _ => return Err("Checksum length must match SHA-256 or SHA-512".into()),
    };
    Ok(Expected {
        algorithm: a.into(),
        digest: value,
        size,
    })
}
pub type Manifest = BTreeMap<String, Vec<Expected>>;
pub fn parse_bytes(raw: &[u8]) -> Result<Manifest, String> {
    if raw.len() as u64 > MAX_MANIFEST {
        return Err("Manifest exceeds 4 MiB limit".into());
    }
    let text = std::str::from_utf8(raw.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(raw))
        .map_err(|_| "Use a UTF-8 checksum manifest")?;
    let g = Regex::new(r"^([A-Fa-f0-9]{64}|[A-Fa-f0-9]{128}) [ *](.+)$")
        .map_err(|_| "Parser unavailable")?;
    let b = Regex::new(r"(?i)^(SHA256|SHA512) \((.+)\) = ([A-Fa-f0-9]+)$")
        .map_err(|_| "Parser unavailable")?;
    let mut records: Manifest = BTreeMap::new();
    let mut count = 0;
    for (i, line) in text.lines().enumerate() {
        if line.trim().is_empty() || line.trim_start().starts_with('#') {
            continue;
        }
        let (name, e) = if let Some(c) = b.captures(line) {
            (
                c[2].to_owned(),
                expected(&c[3], &c[1].to_ascii_lowercase(), None)?,
            )
        } else if let Some(c) = g.captures(line) {
            (c[2].to_owned(), expected(&c[1], "auto", None)?)
        } else {
            return Err(format!("Unsupported checksum entry at line {}", i + 1));
        };
        let name = name.replace('\\', "/");
        let basename = name.rsplit('/').next().unwrap_or("");
        if name.contains('\0') || basename.trim().is_empty() || matches!(basename, "." | "..") {
            return Err(format!("Invalid checksum filename at line {}", i + 1));
        }
        records.entry(basename.into()).or_default().push(e);
        count += 1;
        if count > 20000 {
            return Err("Manifest entry limit exceeded".into());
        }
    }
    if records.is_empty() {
        return Err("Manifest contains no supported checksums".into());
    }
    Ok(records)
}
pub fn parse_manifest(path: &Path) -> Result<Manifest, String> {
    let (mut f, m) = fileguard::open_regular(path, MAX_MANIFEST, false)?;
    let mut raw = Vec::with_capacity(m.len() as usize);
    (&mut f)
        .take(MAX_MANIFEST + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Unable to read manifest")?;
    if !fileguard::unchanged(path, &f, &m, raw.len() as u64) {
        return Err("Manifest changed during reading".into());
    }
    parse_bytes(&raw)
}
pub fn resolve(
    records: &Manifest,
    filename: &str,
    algorithm: &str,
) -> Result<Expected, &'static str> {
    let q: String = filename.case_fold().collect();
    let mut matches = vec![];
    for (n, es) in records {
        if n.case_fold().collect::<String>() == q {
            for e in es {
                if algorithm == "auto" || algorithm == e.algorithm {
                    matches.push((n, e))
                }
            }
        }
    }
    if matches.is_empty() {
        return Err("missing-manifest-name");
    }
    if matches.len() != 1 || matches[0].0 != filename {
        return Err("ambiguous-manifest-name");
    }
    Ok(matches[0].1.clone())
}
#[derive(Clone, Debug, Serialize)]
pub struct Row {
    pub status: String,
    pub algorithm: Option<String>,
    pub bytes: Option<u64>,
    pub expected_bytes: Option<u64>,
    pub digest_matches: Option<bool>,
    pub expected_sha: Option<String>,
    pub actual_sha: Option<String>,
    pub file_number: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub basename: Option<String>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Report {
    pub schema: u8,
    pub files: Vec<Row>,
    pub notice: &'static str,
}
enum Hasher {
    S256(Sha256),
    S512(Sha512),
}
impl Hasher {
    fn new(algo: &str) -> Result<Self, String> {
        match algo {
            "sha256" => Ok(Self::S256(Sha256::new())),
            "sha512" => Ok(Self::S512(Sha512::new())),
            _ => Err("Unknown algorithm".into()),
        }
    }
    fn update(&mut self, buf: &[u8]) {
        match self {
            Self::S256(h) => h.update(buf),
            Self::S512(h) => h.update(buf),
        }
    }
    fn finish(self) -> String {
        match self {
            Self::S256(h) => format!("{:x}", h.finalize()),
            Self::S512(h) => format!("{:x}", h.finalize()),
        }
    }
}
fn verify(
    path: &Path,
    reference: &Expected,
    progress: &mut dyn FnMut(u64, u64),
    cancel: &AtomicBool,
) -> Result<Row, String> {
    let (ref_expected, mut hash) = (
        expected(&reference.digest, &reference.algorithm, reference.size)?,
        Hasher::new(&reference.algorithm)?,
    );
    let (mut f, m) = fileguard::open_regular(path, MAX_FILE, false)?;
    let mut total = 0;
    let mut buf = vec![0; 1024 * 1024];
    loop {
        if cancel.load(Ordering::Relaxed) {
            return Err("Verification cancelled".into());
        }
        let n = f
            .read(&mut buf)
            .map_err(|_| "Unable to read selected file")?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > MAX_FILE {
            return Err("File exceeds size limit".into());
        }
        hash.update(&buf[..n]);
        progress(total, m.len());
    }
    if !fileguard::unchanged(path, &f, &m, total) {
        return Err("File changed during verification".into());
    }
    let actual = hash.finish();
    let matched = actual == ref_expected.digest;
    let status = match ref_expected.size {
        Some(s) if total < s => "truncated-relative-to-expected-size",
        Some(s) if total != s => "size-mismatch",
        _ if matched => "match",
        _ => "checksum-mismatch",
    };
    Ok(Row {
        status: status.into(),
        algorithm: Some(ref_expected.algorithm),
        bytes: Some(total),
        expected_bytes: ref_expected.size,
        digest_matches: Some(matched),
        expected_sha: Some(ref_expected.digest),
        actual_sha: Some(actual),
        file_number: 0,
        basename: None,
    })
}
pub enum Reference {
    Digest(Expected),
    Manifest(Manifest, String),
}
pub fn report_files(
    paths: &[std::path::PathBuf],
    reference: &Reference,
    include_names: bool,
    mut progress: impl FnMut(usize, u64, u64),
    cancel: &AtomicBool,
) -> Result<Report, String> {
    if paths.is_empty() || paths.len() > 20000 {
        return Err("Select 1–20000 files".into());
    }
    if matches!(reference, Reference::Digest(_)) && paths.len() != 1 {
        return Err("Pasted checksum requires exactly one file".into());
    }
    let mut files = vec![];
    for (i, p) in paths.iter().enumerate() {
        if cancel.load(Ordering::Relaxed) {
            return Err("Verification cancelled".into());
        }
        let name = p.file_name().and_then(|s| s.to_str());
        let ref_result = match reference {
            Reference::Digest(e) => Ok(e.clone()),
            Reference::Manifest(m, a) => name
                .map(|n| resolve(m, n, a))
                .unwrap_or(Err("missing-manifest-name")),
        };
        let mut row = match ref_result {
            Ok(e) => verify(p, &e, &mut |x, y| progress(i + 1, x, y), cancel)?,
            Err(status) => Row {
                status: status.into(),
                algorithm: None,
                bytes: None,
                expected_bytes: None,
                digest_matches: None,
                expected_sha: None,
                actual_sha: None,
                file_number: 0,
                basename: None,
            },
        };
        row.file_number = i + 1;
        if include_names {
            row.basename = name.map(str::to_owned)
        }
        files.push(row);
    }
    Ok(Report {
        schema: 1,
        files,
        notice: NOTICE,
    })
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
    use std::{fs, path::PathBuf};
    const SHA: &str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    fn temp() -> PathBuf {
        let p = std::env::temp_dir().join(format!(
            "downloadproof-{}-{:?}",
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
    fn checksum_validation() {
        assert!(expected("not hex", "auto", None).is_err());
        assert!(expected(SHA, "sha512", None).is_err());
        assert_eq!(expected(SHA, "auto", None).unwrap().algorithm, "sha256");
    }
    #[test]
    fn manifests() {
        let m = parse_bytes(
            format!("{SHA}  folder/fixture.zip\nSHA256 (other.zip) = {SHA}\n").as_bytes(),
        )
        .unwrap();
        assert_eq!(resolve(&m, "fixture.zip", "auto").unwrap().digest, SHA);
        assert!(resolve(&m, "missing.zip", "auto").is_err());
        assert_eq!(
            resolve(&m, "Fixture.zip", "auto"),
            Err("ambiguous-manifest-name")
        );
    }
    #[test]
    fn ambiguity() {
        let m = parse_bytes(format!("{SHA}  fixture\n{SHA}  FIXTURE\n").as_bytes()).unwrap();
        assert_eq!(
            resolve(&m, "fixture", "auto"),
            Err("ambiguous-manifest-name")
        );
    }
    #[test]
    fn verify_and_privacy() {
        let p = temp();
        let file = p.join("FIXTURE_PRIVATE.zip");
        fs::write(&file, b"").unwrap();
        let e = Reference::Digest(expected(SHA, "auto", None).unwrap());
        let r = report_files(&[file], &e, false, |_, _, _| {}, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.files[0].status, "match");
        assert!(!serde_json::to_string(&r)
            .unwrap()
            .contains("FIXTURE_PRIVATE"));
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn truncation() {
        let p = temp();
        let file = p.join("a");
        fs::write(&file, b"").unwrap();
        let e = Reference::Digest(expected(SHA, "auto", Some(1)).unwrap());
        let r = report_files(&[file], &e, false, |_, _, _| {}, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.files[0].status, "truncated-relative-to-expected-size");
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn sha512() {
        let p = temp();
        let file = p.join("a");
        fs::write(&file, b"fixture").unwrap();
        let digest = format!("{:x}", Sha512::digest(b"fixture"));
        let e = Reference::Digest(expected(&digest, "auto", None).unwrap());
        let r = report_files(&[file], &e, true, |_, _, _| {}, &AtomicBool::new(false)).unwrap();
        assert_eq!(r.files[0].status, "match");
        assert_eq!(r.files[0].basename.as_deref(), Some("a"));
        fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn cancel() {
        let e = Reference::Digest(expected(SHA, "auto", None).unwrap());
        assert!(report_files(
            &[PathBuf::from("nonexistent")],
            &e,
            false,
            |_, _, _| {},
            &AtomicBool::new(true)
        )
        .is_err())
    }
    #[test]
    fn exclusive() {
        let p = temp();
        let f = p.join("out.json");
        fileguard::save_new(&f, b"1").unwrap();
        assert!(fileguard::save_new(&f, b"2").is_err());
        fs::remove_dir_all(p).unwrap();
    }
    #[cfg(unix)]
    #[test]
    fn symlink() {
        let p = temp();
        let f = p.join("a");
        fs::write(&f, b"").unwrap();
        let l = p.join("b");
        std::os::unix::fs::symlink(&f, &l).unwrap();
        let e = Reference::Digest(expected(SHA, "auto", None).unwrap());
        assert!(report_files(&[l], &e, false, |_, _, _| {}, &AtomicBool::new(false)).is_err());
        fs::remove_dir_all(p).unwrap();
    }
}
