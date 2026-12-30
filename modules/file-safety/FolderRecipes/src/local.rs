use std::{
    fs,
    io::{self, Write},
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::UnicodeNormalization;
pub fn key(s: &str) -> String {
    s.nfc()
        .collect::<String>()
        .case_fold()
        .collect::<String>()
        .nfc()
        .collect::<String>()
        .trim_end_matches(['.', ' '])
        .to_owned()
}
pub fn path_key(s: &str) -> String {
    s.split('/').map(key).collect::<Vec<_>>().join("/")
}
pub fn reserved(s: &str) -> bool {
    let b = s
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end_matches(['.', ' '])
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
pub fn invisible(c: char) -> bool {
    c.is_control()
        || matches!(c,'\u{00ad}'|'\u{061c}'|'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}')
}
pub fn invalid(c: char) -> bool {
    (c as u32) < 32 || "<>:\"/\\|?*".contains(c)
}
pub fn display(s: &str) -> String {
    s.chars()
        .map(|c| {
            if invisible(c) {
                format!("\\u{:04x}", c as u32)
            } else {
                c.to_string()
            }
        })
        .collect()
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
pub fn split_name(name: &str) -> (&str, &str) {
    let Some(i) = name.rfind('.') else {
        return (name, "");
    };
    if i == 0 || i + 1 == name.len() || name[..i].chars().all(|c| c == '.') {
        (name, "")
    } else {
        (&name[..i], &name[i..])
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
pub fn day(time: Option<SystemTime>) -> Option<String> {
    let t = time?;
    let (seconds, nanos) = match t.duration_since(UNIX_EPOCH) {
        Ok(d) => (i64::try_from(d.as_secs()).ok()?, d.subsec_nanos()),
        Err(e) => {
            let d = e.duration();
            let s = i64::try_from(d.as_secs()).ok()?;
            if d.subsec_nanos() == 0 {
                (-s, 0)
            } else {
                (-s - 1, 1_000_000_000 - d.subsec_nanos())
            }
        }
    };
    let d = chrono::DateTime::from_timestamp(seconds, nanos)?.date_naive();
    use chrono::Datelike;
    if !(1..=9999).contains(&d.year()) {
        return None;
    }
    Some(d.format("%Y-%m-%d").to_string())
}
pub fn glob_pattern(s: &str) -> Result<glob::Pattern, String> {
    if s.is_empty() || s.len() > 4096 {
        return Err("Invalid glob pattern".into());
    }
    // fnmatch treats consecutive stars alike, including across slash.
    let mut normalized = String::new();
    let mut bracket = false;
    let mut star = false;
    for c in s.chars() {
        if c == '[' {
            bracket = true
        }
        if c == ']' {
            bracket = false
        }
        if c == '*' && !bracket {
            if star {
                continue;
            }
            star = true
        } else {
            star = false
        }
        normalized.push(c)
    }
    glob::Pattern::new(&normalized).map_err(|_| "Invalid glob pattern".into())
}
pub fn matches(p: &glob::Pattern, s: &str) -> bool {
    p.matches_with(
        s,
        glob::MatchOptions {
            case_sensitive: true,
            require_literal_separator: false,
            require_literal_leading_dot: false,
        },
    )
}
pub fn outside(root: &Path, out: &Path) -> Result<(), String> {
    crate::fileguard::ordinary_tree(root)?;
    if crate::fileguard::remote(out) {
        return Err("Remote paths unsupported".into());
    }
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
        return Err("Choose output outside inspected folder".into());
    }
    Ok(())
}
pub struct Limited<W> {
    pub inner: W,
    pub remaining: u64,
}
impl<W: Write> Write for Limited<W> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if buf.len() as u64 > self.remaining {
            return Err(io::Error::other("Report size limit exceeded"));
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
