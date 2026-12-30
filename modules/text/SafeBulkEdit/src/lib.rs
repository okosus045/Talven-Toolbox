use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::HashSet,
    fs::{self, File, Metadata, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};
use unicode_casefold::UnicodeCaseFold;
use unicode_normalization::UnicodeNormalization;
pub type Result<T> = std::result::Result<T, String>;
const MAX_FILE: usize = 4 * 1024 * 1024;
const MAX_TOTAL: usize = 32 * 1024 * 1024;
const MAX_FILES: usize = 128;
fn err<T>(s: &str) -> Result<T> {
    Err(s.into())
}
fn cancel(c: Option<&AtomicBool>) -> Result<()> {
    if c.is_some_and(|x| x.load(Ordering::Relaxed)) {
        return err("Cancelled");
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
fn meta(p: &Path) -> Result<Metadata> {
    fs::symlink_metadata(p).map_err(|_| "Path unavailable".into())
}
fn absolute(p: &Path) -> Result<PathBuf> {
    if p.to_string_lossy().starts_with("\\\\") || p.to_string_lossy().starts_with("//") {
        return err("UNC paths unsupported");
    }
    if p.is_absolute() {
        Ok(p.to_path_buf())
    } else {
        Ok(std::env::current_dir().map_err(|e| e.to_string())?.join(p))
    }
}
fn folder_check(p: &Path) -> Result<Metadata> {
    for x in p.ancestors() {
        let m = meta(x)?;
        if !m.is_dir() || link(&m) {
            return err("Select real directories without links/reparse points");
        }
    }
    meta(p)
}
fn signature(a: &Metadata, b: &Metadata) -> bool {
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
#[derive(Clone, Copy, Debug, Eq, PartialEq, Hash)]
struct Identity(u64, u64);
fn identity(f: &File) -> Result<Identity> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let m = f.metadata().map_err(|e| e.to_string())?;
        if m.ino() == 0 {
            return err("File identity unavailable");
        }
        Ok(Identity(m.dev(), m.ino()))
    }
    #[cfg(windows)]
    {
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
        Ok(Identity(info.volume as u64, ino))
    }
    #[cfg(not(any(unix, windows)))]
    {
        let _ = f;
        err("File identity unsupported on this platform")
    }
}
fn read_opts() -> OpenOptions {
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        o.custom_flags(0x00200000);
    }
    o
}
fn read_regular(p: &Path) -> Result<(Vec<u8>, Identity)> {
    folder_check(p.parent().ok_or("Input parent unavailable")?)?;
    let before = meta(p)?;
    if !before.is_file() || link(&before) || before.len() > MAX_FILE as u64 {
        return err("Select regular non-link text file up to 4 MiB");
    }
    let mut f = read_opts()
        .open(p)
        .map_err(|_| "File unavailable".to_string())?;
    let opened = f.metadata().map_err(|e| e.to_string())?;
    if !opened.is_file() || link(&opened) || !signature(&before, &opened) {
        return err("File changed before read");
    }
    let id = identity(&f)?;
    let mut raw = Vec::new();
    Read::by_ref(&mut f)
        .take(MAX_FILE as u64 + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Read failed".to_string())?;
    let after = f.metadata().map_err(|e| e.to_string())?;
    let final_m = meta(p)?;
    let final_f = read_opts()
        .open(p)
        .map_err(|_| "File unavailable".to_string())?;
    if !final_m.is_file()
        || link(&final_m)
        || identity(&final_f)? != id
        || !signature(&opened, &after)
        || !signature(&after, &final_m)
        || raw.len() as u64 != after.len()
        || raw.len() > MAX_FILE
    {
        return err("File changed during read");
    }
    Ok((raw, id))
}
fn valid_name(s: &str) -> bool {
    if s.is_empty()
        || s == "."
        || s == ".."
        || s.ends_with(['.', ' '])
        || s.chars().any(|c| c < ' ' || "<>:\"/\\|?*".contains(c))
    {
        return false;
    }
    let stem = s
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end_matches(' ')
        .to_uppercase();
    !matches!(
        stem.as_str(),
        "CON" | "CONIN$" | "CONOUT$" | "PRN" | "AUX" | "NUL"
    ) && !["COM", "LPT"].iter().any(|p| {
        stem.strip_prefix(p)
            .is_some_and(|x| x.chars().count() == 1 && "123456789¹²³".contains(x))
    })
}
fn controls(s: &str) -> bool {
    s.chars()
        .any(|c| c < ' ' && !matches!(c, '\n' | '\r' | '\t'))
}
fn decode(raw: &[u8]) -> Result<(&str, bool)> {
    let bom = raw.starts_with(&[0xef, 0xbb, 0xbf]);
    let text = std::str::from_utf8(if bom { &raw[3..] } else { raw })
        .map_err(|_| "Strict UTF-8 only".to_string())?;
    if controls(text) {
        return err("Binary/control characters not accepted");
    }
    Ok((text, bom))
}
#[derive(Clone)]
pub struct Edit {
    pub path: PathBuf,
    pub filename: String,
    id: Identity,
    digest: [u8; 32],
    pub old: Vec<u8>,
    pub new: Vec<u8>,
    pub count: usize,
    pub bom: bool,
}
#[derive(Serialize)]
pub struct Item {
    pub file: usize,
    pub matches: usize,
    pub changed: bool,
    pub input_bytes: usize,
    pub output_bytes: usize,
    pub utf8_bom: bool,
}
#[derive(Serialize)]
pub struct Counts {
    pub schema: u32,
    pub files: usize,
    pub total_matches: usize,
    pub items: Vec<Item>,
}
pub fn preview(
    paths: &[PathBuf],
    find: &str,
    replace: &str,
    c: Option<&AtomicBool>,
) -> Result<Vec<Edit>> {
    if find.is_empty()
        || find.chars().count() > 65536
        || replace.chars().count() > 65536
        || controls(find)
        || controls(replace)
    {
        return err("Invalid find/replace text");
    }
    if paths.is_empty() || paths.len() > MAX_FILES {
        return err("Select 1–128 files");
    }
    let mut names = HashSet::new();
    let mut ids = HashSet::new();
    let mut edits = vec![];
    let mut input = 0;
    let mut output = 0;
    for p in paths {
        cancel(c)?;
        let p = absolute(p)?;
        let name = p
            .file_name()
            .and_then(|n| n.to_str())
            .ok_or("Unsafe basename")?
            .to_owned();
        if !valid_name(&name)
            || !names.insert(
                name.nfc()
                    .collect::<String>()
                    .case_fold()
                    .collect::<String>(),
            )
        {
            return err("Unsafe or colliding basename");
        }
        let (raw, id) = read_regular(&p)?;
        if !ids.insert(id) {
            return err("Duplicate input file identity");
        }
        input += raw.len();
        if input > MAX_TOTAL {
            return err("Input batch exceeds 32 MiB");
        }
        let (text, bom) = decode(&raw)?;
        let count = text.matches(find).count();
        let estimate =
            raw.len() as i128 + (replace.len() as i128 - find.len() as i128) * count as i128;
        if estimate < 0
            || estimate > MAX_FILE as i128
            || output as i128 + estimate > MAX_TOTAL as i128
        {
            return err("Output size limit exceeded");
        }
        let mut new = Vec::with_capacity(estimate as usize);
        if bom {
            new.extend_from_slice(&[0xef, 0xbb, 0xbf]);
        }
        new.extend_from_slice(text.replace(find, replace).as_bytes());
        output += new.len();
        let digest = Sha256::digest(&raw).into();
        edits.push(Edit {
            path: p,
            filename: name,
            id,
            digest,
            old: raw,
            new,
            count,
            bom,
        });
    }
    Ok(edits)
}
pub fn counts(edits: &[Edit]) -> Counts {
    Counts {
        schema: 1,
        files: edits.len(),
        total_matches: edits.iter().map(|e| e.count).sum(),
        items: edits
            .iter()
            .enumerate()
            .map(|(i, e)| Item {
                file: i + 1,
                matches: e.count,
                changed: e.old != e.new,
                input_bytes: e.old.len(),
                output_bytes: e.new.len(),
                utf8_bom: e.bom,
            })
            .collect(),
    }
}
pub fn local_diff(e: &Edit) -> String {
    if e.old.len().max(e.new.len()) > 65536 {
        return "Diff omitted: file exceeds 64 KiB preview limit. Counts remain valid.".into();
    }
    let a = decode(&e.old).map(|x| x.0).unwrap_or("");
    let b = decode(&e.new).map(|x| x.0).unwrap_or("");
    if a.lines().count().max(b.lines().count()) > 1000 {
        return "Diff omitted: file exceeds 1,000-line preview limit.".into();
    }
    let visible = |s: &str| {
        s.split_inclusive('\n')
            .map(|l| l.replace('\r', "␍").replace('\n', "␊") + "\n")
            .collect::<String>()
    };
    let aa = visible(a);
    let bb = visible(b);
    let diff = similar::TextDiff::from_lines(&aa, &bb)
        .unified_diff()
        .context_radius(2)
        .header("original", "preview")
        .to_string();
    if diff.is_empty() {
        return "No changes.".into();
    }
    let truncated = diff.chars().count() > 20_000;
    let mut out = diff.chars().take(20_000).collect::<String>();
    if truncated {
        out.push_str("\n[Diff truncated]");
    }
    out
}
fn dir_handle(p: &Path) -> Result<File> {
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        o.custom_flags(0x02000000 | 0x00200000);
    }
    o.open(p).map_err(|_| "Cannot pin export directory".into())
}
fn pinned_empty(parent: &Path, handle: &File) -> Result<bool> {
    #[cfg(target_os = "linux")]
    {
        use std::os::fd::AsRawFd;
        let _ = parent;
        let pinned = PathBuf::from(format!("/proc/self/fd/{}", handle.as_raw_fd()));
        let mut entries = fs::read_dir(pinned)
            .map_err(|_| "Cannot inspect pinned output directory".to_string())?;
        match entries.next() {
            None => Ok(true),
            Some(Ok(_)) => Ok(false),
            Some(Err(_)) => err("Cannot inspect pinned directory"),
        }
    }
    #[cfg(not(target_os = "linux"))]
    {
        let id = identity(handle)?;
        if identity(&dir_handle(parent)?)? != id {
            return err("Export directory identity changed");
        }
        let mut entries =
            fs::read_dir(parent).map_err(|_| "Cannot inspect output directory".to_string())?;
        let empty = match entries.next() {
            None => true,
            Some(Ok(_)) => false,
            Some(Err(_)) => return err("Cannot inspect output directory"),
        };
        if identity(&dir_handle(parent)?)? != id {
            return err("Export directory identity changed");
        }
        Ok(empty)
    }
}
fn output_file(parent: &Path, handle: &File, name: &str) -> Result<File> {
    #[cfg(unix)]
    {
        use std::os::fd::{AsRawFd, FromRawFd};
        let _ = parent;
        let n = std::ffi::CString::new(name).map_err(|_| "Invalid basename")?;
        let fd = unsafe {
            libc::openat(
                handle.as_raw_fd(),
                n.as_ptr(),
                libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL | libc::O_NOFOLLOW | libc::O_CLOEXEC,
                0o600,
            )
        };
        if fd < 0 {
            return err("Cannot create new output");
        }
        Ok(unsafe { File::from_raw_fd(fd) })
    }
    #[cfg(not(unix))]
    {
        let _ = handle;
        OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(parent.join(name))
            .map_err(|_| "Cannot create new output".into())
    }
}
pub fn export(edits: &[Edit], directory: &Path, c: Option<&AtomicBool>) -> Result<Counts> {
    if edits.is_empty() {
        return err("Preview required");
    }
    for e in edits {
        cancel(c)?;
        let (raw, id) = read_regular(&e.path)?;
        if id != e.id || Sha256::digest(&raw).as_slice() != e.digest {
            return err("Input changed since preview; review again");
        }
    }
    let p = absolute(directory)?;
    folder_check(&p)?;
    let handle = dir_handle(&p)?;
    let id = identity(&handle)?;
    if !pinned_empty(&p, &handle)? {
        return err("Export directory must be empty");
    }
    let mut created = 0;
    let result = (|| -> Result<()> {
        for e in edits {
            cancel(c)?;
            folder_check(&p)?;
            if identity(&dir_handle(&p)?)? != id {
                return err("Export directory identity changed");
            }
            if !valid_name(&e.filename) {
                return err("Unsafe output basename");
            }
            let mut f = output_file(&p, &handle, &e.filename)?;
            created += 1;
            f.write_all(&e.new)
                .and_then(|_| f.sync_all())
                .map_err(|_| "Output write failed".to_string())?;
            let saved = read_opts()
                .open(p.join(&e.filename))
                .map_err(|_| "Output path unavailable".to_string())?;
            if identity(&saved)? != identity(&f)?
                || saved.metadata().map_err(|e| e.to_string())?.len() != e.new.len() as u64
            {
                return err("Output identity/size changed");
            }
        }
        if identity(&dir_handle(&p)?)? != id {
            return err("Export directory identity changed");
        }
        Ok(())
    })();
    match result{Ok(())=>Ok(counts(edits)),Err(e)if created>0=>Err(format!("Export incomplete: {created} new file(s) may remain. No automatic deletion; review contents. {e}")),Err(e)=>Err(e)}
}
