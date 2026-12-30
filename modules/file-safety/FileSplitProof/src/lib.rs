pub mod fileguard;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};
pub const MAX_FILE: u64 = 64 * 1024 * 1024 * 1024;
const MAX_MANIFEST: u64 = 1024 * 1024;
const MAX_PARTS: u64 = 512;
const BLOCK: usize = 1024 * 1024;
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Part {
    pub name: String,
    pub bytes: u64,
    pub sha256: String,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Manifest {
    pub schema: u8,
    pub algorithm: String,
    pub bytes: u64,
    pub part_bytes: u64,
    pub sha256: String,
    pub parts: Vec<Part>,
}
#[derive(Clone, Debug, Serialize)]
pub struct Rejoined {
    pub bytes: u64,
    pub sha256: String,
    pub parts: usize,
}
pub fn part_name(i: u64) -> String {
    format!("part-{i:06}.bin")
}
fn valid_hash(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}
fn check(cancel: &AtomicBool) -> Result<(), String> {
    if cancel.load(Ordering::Relaxed) {
        Err("Operation cancelled".into())
    } else {
        Ok(())
    }
}
fn parent(p: &Path) -> &Path {
    p.parent()
        .filter(|x| !x.as_os_str().is_empty())
        .unwrap_or(Path::new("."))
}
pub fn validate(m: &Manifest) -> Result<(), String> {
    if m.schema != 1
        || m.algorithm != "sha256"
        || m.bytes > MAX_FILE
        || m.part_bytes == 0
        || m.part_bytes > MAX_FILE
        || !valid_hash(&m.sha256)
    {
        return Err("Invalid manifest schema, size or hash".into());
    }
    let count = m.bytes.div_ceil(m.part_bytes).max(1);
    if count > MAX_PARTS || m.parts.len() != count as usize {
        return Err("Invalid part count".into());
    }
    for (i, p) in m.parts.iter().enumerate() {
        let want = m
            .bytes
            .saturating_sub(i as u64 * m.part_bytes)
            .min(m.part_bytes);
        if p.name != part_name(i as u64 + 1) || p.bytes != want || !valid_hash(&p.sha256) {
            return Err("Invalid, duplicate or unsafe part entry".into());
        }
    }
    Ok(())
}
pub fn load_manifest(path: &Path) -> Result<Manifest, String> {
    let (mut f, m) = fileguard::open_regular(path, MAX_MANIFEST, false)?;
    let mut raw = Vec::with_capacity(m.len() as usize);
    (&mut f)
        .take(MAX_MANIFEST + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Unable to read manifest")?;
    if !fileguard::unchanged(path, &f, &m, raw.len() as u64) {
        return Err("Manifest changed during reading".into());
    }
    if raw.len() as u64 > MAX_MANIFEST {
        return Err("Manifest exceeds limit".into());
    }
    let manifest: Manifest =
        serde_json::from_slice(&raw).map_err(|_| "Malformed or duplicate manifest field")?;
    validate(&manifest)?;
    Ok(manifest)
}
struct Owned {
    path: PathBuf,
    file: File,
}
fn identity(path: &Path, file: &File) -> bool {
    if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
        if fileguard::ordinary_tree(parent).is_err() {
            return false;
        }
    }
    let a = match fs::symlink_metadata(path) {
        Ok(x) => x,
        Err(_) => return false,
    };
    let b = match file.metadata() {
        Ok(x) => x,
        Err(_) => return false,
    };
    if !a.is_file() || fileguard::linked(&a) || !b.is_file() {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        return a.ino() != 0 && a.ino() == b.ino() && a.dev() == b.dev();
    }
    #[cfg(windows)]
    {
        use std::os::windows::{fs::OpenOptionsExt, io::AsRawHandle};
        #[link(name = "kernel32")]
        extern "system" {
            fn GetFileInformationByHandle(h: *mut std::ffi::c_void, i: *mut u32) -> i32;
        }
        fn info(f: &File) -> Option<(u32, u32, u32)> {
            let mut a = [0u32; 13];
            if unsafe { GetFileInformationByHandle(f.as_raw_handle(), a.as_mut_ptr()) } == 0
                || a[0] & 0x400 != 0
            {
                None
            } else {
                Some((a[7], a[11], a[12]))
            }
        }
        let current = match OpenOptions::new()
            .read(true)
            .custom_flags(0x00200000)
            .open(path)
        {
            Ok(f) => f,
            Err(_) => return false,
        };
        let x = info(file);
        return x.is_some_and(|id| id.1 != 0 || id.2 != 0) && x == info(&current);
    }
    #[allow(unreachable_code)]
    false
}
fn create(path: &Path, owned: &mut Vec<Owned>) -> Result<usize, String> {
    fileguard::ordinary_tree(parent(path))?;
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let f = options
        .open(path)
        .map_err(|_| "Unable to create new output (existing outputs refused)")?;
    owned.push(Owned {
        path: path.to_owned(),
        file: f,
    });
    Ok(owned.len() - 1)
}
fn verify_outputs(owned: &[Owned]) -> Result<(), String> {
    if owned.iter().all(|o| identity(&o.path, &o.file)) {
        Ok(())
    } else {
        Err("Output identity changed or unavailable".into())
    }
}
fn cleanup(owned: &mut Vec<Owned>) -> bool {
    let mut uncertain = false;
    for o in owned.iter().rev() {
        match fs::symlink_metadata(&o.path) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(_) => {
                uncertain = true;
                continue;
            }
            Ok(_) => {}
        }
        if !identity(&o.path, &o.file) || fs::remove_file(&o.path).is_err() {
            uncertain = true
        }
    }
    owned.clear();
    uncertain
}
pub fn split(
    source: &Path,
    outdir: &Path,
    chunk: u64,
    cancel: &AtomicBool,
    mut progress: impl FnMut(u64, u64),
) -> Result<Manifest, String> {
    if chunk == 0 || chunk > MAX_FILE {
        return Err("Part size must be 1 byte to 64 GiB".into());
    }
    if fileguard::remote(outdir) {
        return Err("Remote paths unsupported".into());
    }
    fileguard::ordinary_tree(parent(outdir))?;
    let (mut src, m) = fileguard::open_regular(source, MAX_FILE, false)?;
    let size = m.len();
    let count = size.div_ceil(chunk).max(1);
    if count > MAX_PARTS {
        return Err("Maximum 512 parts. Increase part size.".into());
    }
    check(cancel)?;
    fs::create_dir(outdir)
        .map_err(|_| "Unable to create new directory (existing paths refused)")?;
    let mut owned = vec![];
    let result = (|| {
        let mut whole = Sha256::new();
        let mut parts = vec![];
        let mut total = 0;
        let mut buf = vec![0; BLOCK];
        for i in 1..=count {
            check(cancel)?;
            let name = part_name(i);
            let n = size.saturating_sub(total).min(chunk);
            let mut remaining = n;
            let mut h = Sha256::new();
            let index = create(&outdir.join(&name), &mut owned)?;
            while remaining > 0 {
                check(cancel)?;
                let cap = remaining.min(BLOCK as u64) as usize;
                let read = src
                    .read(&mut buf[..cap])
                    .map_err(|_| "Unable to read source")?;
                if read == 0 {
                    return Err("Source became shorter".into());
                }
                owned[index]
                    .file
                    .write_all(&buf[..read])
                    .map_err(|_| "Unable to write part")?;
                h.update(&buf[..read]);
                whole.update(&buf[..read]);
                remaining -= read as u64;
                total += read as u64;
                progress(total, size);
            }
            owned[index]
                .file
                .flush()
                .map_err(|_| "Unable to flush part")?;
            parts.push(Part {
                name,
                bytes: n,
                sha256: format!("{:x}", h.finalize()),
            });
        }
        if src
            .read(&mut buf[..1])
            .map_err(|_| "Unable to read source")?
            != 0
            || !fileguard::unchanged(source, &src, &m, total)
        {
            return Err("Source changed during operation".into());
        }
        check(cancel)?;
        let manifest = Manifest {
            schema: 1,
            algorithm: "sha256".into(),
            bytes: size,
            part_bytes: chunk,
            sha256: format!("{:x}", whole.finalize()),
            parts,
        };
        let raw = serde_json::to_vec_pretty(&manifest).map_err(|_| "Manifest encoding failed")?;
        let index = create(&outdir.join("manifest.json"), &mut owned)?;
        owned[index]
            .file
            .write_all(&raw)
            .map_err(|_| "Unable to write manifest")?;
        owned[index]
            .file
            .flush()
            .map_err(|_| "Unable to flush manifest")?;
        verify_outputs(&owned)?;
        Ok(manifest)
    })();
    if result.is_err() && cleanup(&mut owned) {
        return Err(
            "Split failed; uncertain outputs retained. Inspect the new directory manually.".into(),
        );
    }
    result
}
pub fn rejoin(
    manifest_path: &Path,
    parts_dir: &Path,
    output: &Path,
    cancel: &AtomicBool,
    mut progress: impl FnMut(u64, u64),
) -> Result<Rejoined, String> {
    let m = load_manifest(manifest_path)?;
    fileguard::ordinary_tree(parts_dir)?;
    if fileguard::remote(output) {
        return Err("Remote paths unsupported".into());
    }
    fileguard::ordinary_tree(parent(output))?;
    check(cancel)?;
    let mut owned = vec![];
    let result = (|| {
        let index = create(output, &mut owned)?;
        let mut whole = Sha256::new();
        let mut total = 0;
        let mut buf = vec![0; BLOCK];
        for p in &m.parts {
            check(cancel)?;
            let path = parts_dir.join(&p.name);
            let (mut f, meta) = fileguard::open_regular(&path, MAX_FILE, false)
                .map_err(|_| format!("Missing or unreadable part {}", p.name))?;
            if meta.len() != p.bytes {
                return Err(format!("Size mismatch in {}", p.name));
            }
            let mut h = Sha256::new();
            let mut count = 0;
            loop {
                check(cancel)?;
                let read = f.read(&mut buf).map_err(|_| "Unable to read part")?;
                if read == 0 {
                    break;
                }
                count += read as u64;
                if count > p.bytes {
                    return Err(format!("Part grew: {}", p.name));
                }
                owned[index]
                    .file
                    .write_all(&buf[..read])
                    .map_err(|_| "Unable to write rejoined file")?;
                h.update(&buf[..read]);
                whole.update(&buf[..read]);
                total += read as u64;
                progress(total, m.bytes);
            }
            if !fileguard::unchanged(&path, &f, &meta, count)
                || count != p.bytes
                || format!("{:x}", h.finalize()) != p.sha256
            {
                return Err(format!("Checksum mismatch or changed part {}", p.name));
            }
        }
        check(cancel)?;
        let digest = format!("{:x}", whole.finalize());
        if total != m.bytes || digest != m.sha256 {
            return Err("Whole-file checksum mismatch".into());
        }
        owned[index]
            .file
            .flush()
            .map_err(|_| "Unable to flush output")?;
        verify_outputs(&owned)?;
        Ok(Rejoined {
            bytes: total,
            sha256: digest,
            parts: m.parts.len(),
        })
    })();
    if result.is_err() && cleanup(&mut owned) {
        return Err("Rejoin failed; uncertain output retained. Inspect manually.".into());
    }
    result
}
