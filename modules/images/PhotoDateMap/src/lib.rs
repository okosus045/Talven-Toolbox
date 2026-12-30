mod input;
use chrono::{DateTime, NaiveDateTime, Utc};
use serde::Serialize;
use std::{
    collections::BTreeMap,
    fs,
    io::Write,
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};
pub const MAX_FILES: usize = 2000;
pub const MAX_ENTRIES: usize = 20000;
#[derive(Clone, Debug)]
pub struct Item {
    pub path: PathBuf,
    pub month: String,
    pub source: &'static str,
    pub known: bool,
}
#[derive(Default, Debug)]
pub struct Scan {
    pub items: Vec<Item>,
    pub examined: usize,
    pub skipped: usize,
    pub truncated: bool,
    pub cancelled: bool,
}
#[derive(Serialize, Debug)]
pub struct Month {
    pub month: String,
    pub date_source: String,
    pub timezone: String,
    pub count: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub schema: u32,
    pub examined_entries: usize,
    pub photo_count: usize,
    pub skipped: usize,
    pub truncated: bool,
    pub cancelled: bool,
    pub months: Vec<Month>,
    pub note: &'static str,
}
impl Scan {
    pub fn report(&self) -> Report {
        let mut counts = BTreeMap::new();
        for i in &self.items {
            *counts
                .entry((
                    i.month.clone(),
                    i.source,
                    if i.known { "known" } else { "unknown" },
                ))
                .or_insert(0) += 1;
        }
        Report{schema:1,examined_entries:self.examined,photo_count:self.items.len(),skipped:self.skipped,truncated:self.truncated,cancelled:self.cancelled,months:counts.into_iter().map(|((month,s,z),count)|Month{month,date_source:s.into(),timezone:z.into(),count}).collect(),note:"EXIF capture month uses camera wall time; modified fallback uses UTC. Metadata may be missing, wrong or edited."}
    }
}
pub fn capture(raw: &str, offset: Option<&str>) -> Option<(String, bool)> {
    if raw.len() != 19
        || !raw.bytes().enumerate().all(|(i, x)| match i {
            4 | 7 | 13 | 16 => x == b':',
            10 => x == b' ',
            _ => x.is_ascii_digit(),
        })
        || raw.starts_with("0000")
    {
        return None;
    }
    let d = NaiveDateTime::parse_from_str(raw, "%Y:%m:%d %H:%M:%S").ok()?;
    let known = offset.is_some_and(|s| {
        let b = s.as_bytes();
        if b.len() != 6
            || !matches!(b[0], b'+' | b'-')
            || b[3] != b':'
            || ![1, 2, 4, 5].iter().all(|&i| b[i].is_ascii_digit())
        {
            return false;
        }
        let h = (b[1] - 48) * 10 + b[2] - 48;
        let m = (b[4] - 48) * 10 + b[5] - 48;
        h <= 14 && m < 60 && (h < 14 || m == 0)
    });
    Some((d.format("%Y-%m").to_string(), known))
}
pub fn read_item(path: &Path, fallback: bool) -> Result<Item, String> {
    let l = input::load(path, 64 * 1024 * 1024, 32_000_000, false, false)?;
    let (month, source, known) = if let Some((m, k)) = l
        .tags
        .date
        .as_deref()
        .and_then(|d| capture(d, l.tags.offset.as_deref()))
    {
        (m, "exif_capture", k)
    } else if fallback {
        match l.metadata.modified() {
            Ok(s) => (
                DateTime::<Utc>::from(s).format("%Y-%m").to_string(),
                "filesystem_modified",
                true,
            ),
            Err(_) => ("unknown".into(), "unknown", false),
        }
    } else {
        ("unknown".into(), "unknown", false)
    };
    Ok(Item {
        path: path.to_path_buf(),
        month,
        source,
        known,
    })
}
pub fn thumbnail_scoped(root: &Path, item: &Item) -> Result<image::RgbImage, String> {
    if !input::safe_child(root, &item.path) {
        return Err("Image no longer in selected directory".into());
    }
    thumbnail(item)
}
pub fn thumbnail(item: &Item) -> Result<image::RgbImage, String> {
    Ok(
        input::load(&item.path, 64 * 1024 * 1024, 32_000_000, false, true)?
            .image
            .unwrap()
            .thumbnail(300, 220)
            .to_rgb8(),
    )
}
fn candidate(p: &Path) -> bool {
    matches!(
        p.extension()
            .and_then(|x| x.to_str())
            .unwrap_or("")
            .to_ascii_lowercase()
            .as_str(),
        "jpg" | "jpeg" | "png" | "tif" | "tiff" | "webp" | "bmp"
    )
}
pub fn scan(
    folder: &Path,
    recursive: bool,
    fallback: bool,
    limit: usize,
    cancel: &AtomicBool,
) -> Result<Scan, String> {
    if !(1..=MAX_FILES).contains(&limit) {
        return Err("Photo limit must be 1–2000.".into());
    }
    let m = fs::symlink_metadata(folder).map_err(|_| "Choose a real local folder")?;
    if !m.is_dir() || !input::real(&m) {
        return Err("Choose a real local folder, not a link.".into());
    }
    let mut s = Scan::default();
    let mut todo = vec![folder.to_path_buf()];
    let mut attempted = 0;
    'outer: while let Some(p) = todo.pop() {
        if cancel.load(Ordering::Relaxed) {
            s.cancelled = true;
            break;
        }
        if !fs::symlink_metadata(&p).is_ok_and(|m| m.is_dir() && input::real(&m)) {
            s.skipped += 1;
            continue;
        }
        let entries = match fs::read_dir(p) {
            Ok(e) => e,
            Err(_) => {
                s.skipped += 1;
                continue;
            }
        };
        for entry in entries {
            if cancel.load(Ordering::Relaxed) {
                s.cancelled = true;
                break 'outer;
            }
            if s.examined >= MAX_ENTRIES || attempted >= limit {
                s.truncated = true;
                break 'outer;
            }
            s.examined += 1;
            let p = match entry {
                Ok(e) => e.path(),
                Err(_) => {
                    s.skipped += 1;
                    continue;
                }
            };
            match fs::symlink_metadata(&p) {
                Ok(m) if recursive && m.is_dir() && input::real(&m) => todo.push(p),
                Ok(_) if candidate(&p) => {
                    attempted += 1;
                    match if input::safe_child(folder, &p) {
                        read_item(&p, fallback)
                    } else {
                        Err("Linked path".into())
                    } {
                        Ok(i) => s.items.push(i),
                        Err(_) => s.skipped += 1,
                    }
                }
                Err(_) => s.skipped += 1,
                _ => {}
            }
        }
    }
    Ok(s)
}
pub fn export(s: &Scan, p: &Path) -> Result<(), String> {
    if !p
        .extension()
        .is_some_and(|x| x.eq_ignore_ascii_case("json"))
    {
        return Err("Choose new JSON file".into());
    }
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)
        .map_err(|e| e.to_string())?;
    let text = serde_json::to_string_pretty(&s.report()).map_err(|e| e.to_string())?;
    writeln!(f, "{text}").map_err(|e| e.to_string())
}
