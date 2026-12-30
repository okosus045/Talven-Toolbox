use std::{
    fs,
    io::{self, Write},
    path::Path,
};
use unicode_casefold::UnicodeCaseFold;
pub fn sensitive(name: &str) -> bool {
    let n = name.case_fold().collect::<String>();
    let names=".ssh|.gnupg|.aws|.azure|.kube|.password-store|.env|login data|login data for account|cookies|cookies.sqlite|logins.json|key4.db|key3.db|web data|local state|credentials|credential|credentials.json|tokens.json|master password|secrets.json|secrets.yaml|secrets.yml|passwords.csv|wallet.dat|id_rsa|id_ed25519|id_ecdsa|id_dsa|user data|profiles|tdata|keyrings|keychains|credential manager|network|session storage|local storage|google-chrome|chromium|brave-browser|microsoft-edge|firefox";
    names.split('|').any(|x| x == n)
        || n.starts_with(".env.")
        || [".pem", ".key", ".p12", ".pfx", ".kdbx", ".jks", ".ppk"]
            .iter()
            .any(|x| n.ends_with(x))
        || n.split(|c: char| !c.is_ascii_alphanumeric()).any(|x| {
            matches!(
                x,
                "password"
                    | "passwords"
                    | "secret"
                    | "secrets"
                    | "credential"
                    | "credentials"
                    | "token"
                    | "tokens"
            )
        })
        || [
            "github_pat_",
            "ghp_",
            "gho_",
            "ghu_",
            "ghs_",
            "ghr_",
            "api_key",
            "api-key",
            "access_token",
            "access-token",
            "sk-",
        ]
        .iter()
        .any(|x| n.contains(x))
        || n.as_bytes().windows(20).any(|w| {
            (w.starts_with(b"akia") || w.starts_with(b"asia"))
                && w.iter().all(u8::is_ascii_alphanumeric)
        })
}
pub fn clean(s: &str) -> String {
    s.chars().map(|c|if c.is_control()||matches!(c,'\u{00ad}'|'\u{061c}'|'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}'){format!("\\u{:04x}",c as u32)}else{c.to_string()}).collect()
}
pub fn display(s: &str) -> String {
    let mut hidden = false;
    s.split('/')
        .map(|p| {
            if hidden {
                "[private entry]".into()
            } else if sensitive(p) {
                hidden = true;
                "[sensitive name]".into()
            } else {
                clean(p)
            }
        })
        .collect::<Vec<_>>()
        .join("/")
}
pub fn relative(root: &Path, p: &Path) -> Option<String> {
    Some(
        p.strip_prefix(root)
            .ok()?
            .components()
            .map(|c| c.as_os_str().to_str())
            .collect::<Option<Vec<_>>>()?
            .join("/"),
    )
}
pub fn offline(m: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        return m.file_attributes() & (0x1000 | 0x40000 | 0x400000) != 0;
    }
    #[cfg(not(windows))]
    {
        let _ = m;
        false
    }
}
pub fn same_volume(a: &fs::Metadata, b: &fs::Metadata) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        return a.dev() == b.dev();
    }
    #[cfg(not(unix))]
    {
        let _ = (a, b);
        true
    }
}
pub fn root(path: &Path) -> Result<std::path::PathBuf, String> {
    crate::fileguard::ordinary_tree(path)?;
    let p = std::path::absolute(path).map_err(|_| "Invalid folder")?;
    if p.parent().is_none() {
        return Err("Select specific folder, not entire system/drive".into());
    }
    for a in p.ancestors() {
        let m = fs::symlink_metadata(a).map_err(|_| "Folder unavailable")?;
        if offline(&m) {
            return Err("Offline/cloud folder not in scope".into());
        }
        if a.file_name()
            .and_then(|n| n.to_str())
            .is_some_and(sensitive)
        {
            return Err("Known sensitive/browser profile directory excluded".into());
        }
    }
    Ok(p)
}
pub fn overlap(a: &Path, b: &Path) -> Result<bool, String> {
    let a = fs::canonicalize(a).map_err(|_| "Folder unavailable")?;
    let b = fs::canonicalize(b).map_err(|_| "Folder unavailable")?;
    if a.starts_with(&b) || b.starts_with(&a) {
        return Ok(true);
    }
    if cfg!(windows) {
        let a = a.to_string_lossy().to_lowercase();
        let b = b.to_string_lossy().to_lowercase();
        return Ok(a == b || a.starts_with(&(b.clone() + "\\")) || b.starts_with(&(a + "\\")));
    }
    Ok(false)
}
pub fn outside(root: &Path, out: &Path) -> Result<(), String> {
    let parent = out
        .parent()
        .filter(|x| !x.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    crate::fileguard::ordinary_tree(parent)?;
    let r = fs::canonicalize(root).map_err(|_| "Folder unavailable")?;
    let p = fs::canonicalize(parent).map_err(|_| "Output folder unavailable")?;
    if p.starts_with(&r)
        || cfg!(windows) && {
            let a = r.to_string_lossy().to_lowercase();
            let b = p.to_string_lossy().to_lowercase();
            a == b || b.starts_with(&(a + "\\"))
        }
    {
        return Err("Choose output outside audited folders".into());
    }
    Ok(())
}
struct Limited<W> {
    inner: W,
    remaining: u64,
}
impl<W: Write> Write for Limited<W> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if buf.len() as u64 > self.remaining {
            return Err(io::Error::other("Report size limit"));
        }
        let n = self.inner.write(buf)?;
        self.remaining -= n as u64;
        Ok(n)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.inner.flush()
    }
}
pub fn save<T: serde::Serialize>(data: &T, path: &Path, limit: u64) -> Result<(), String> {
    if crate::fileguard::remote(path) {
        return Err("Remote paths unsupported".into());
    }
    let parent = path
        .parent()
        .filter(|x| !x.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    crate::fileguard::ordinary_tree(parent)?;
    let mut op = fs::OpenOptions::new();
    op.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        op.mode(0o600);
    }
    let f = op
        .open(path)
        .map_err(|_| "Unable to create new report (existing files refused)")?;
    let mut writer = Limited {
        inner: io::BufWriter::new(f),
        remaining: limit,
    };
    serde_json::to_writer_pretty(&mut writer, data).map_err(|_| {
        "Report export failed or size limit exceeded; new partial output may remain"
    })?;
    writer
        .write_all(b"\n")
        .and_then(|_| writer.flush())
        .map_err(|_| "Report export failed".into())
}
