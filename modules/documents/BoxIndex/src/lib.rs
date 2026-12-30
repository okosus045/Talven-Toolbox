use serde::{Deserialize, Serialize};
use std::{
    collections::HashSet,
    fs::{File, OpenOptions},
    io::{Read, Write},
    path::Path,
};
use unicode_casefold::UnicodeCaseFold;
use unicode_general_category::{get_general_category, GeneralCategory};
pub type Result<T> = std::result::Result<T, String>;
const MAX_BYTES: u64 = 4 * 1024 * 1024;
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Item {
    pub id: String,
    pub name: String,
    pub qty: u32,
    pub category: String,
    #[serde(rename = "box")]
    pub box_id: String,
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Inventory {
    pub schema: u32,
    pub boxes: Vec<String>,
    pub items: Vec<Item>,
}
impl Default for Inventory {
    fn default() -> Self {
        Self {
            schema: 1,
            boxes: vec![],
            items: vec![],
        }
    }
}
fn valid_id(id: &str) -> bool {
    let bytes = id.as_bytes();
    !bytes.is_empty()
        && bytes.len() <= 32
        && bytes[0].is_ascii_alphanumeric()
        && bytes
            .iter()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
}
fn printable(c: char) -> bool {
    if c == ' ' {
        return true;
    }
    !matches!(
        get_general_category(c),
        GeneralCategory::Control
            | GeneralCategory::Format
            | GeneralCategory::PrivateUse
            | GeneralCategory::Surrogate
            | GeneralCategory::Unassigned
            | GeneralCategory::LineSeparator
            | GeneralCategory::ParagraphSeparator
            | GeneralCategory::SpaceSeparator
    )
}
pub fn validate(i: &Inventory) -> Result<()> {
    if i.schema != 1 || i.boxes.len() > 1000 || i.items.len() > 10_000 {
        return Err("Invalid schema or collection size limit exceeded".into());
    }
    let mut seen = HashSet::new();
    for b in &i.boxes {
        if !valid_id(b) || !seen.insert(b.to_ascii_lowercase()) {
            return Err("Invalid or duplicate box identifier".into());
        }
    }
    let boxes = i.boxes.iter().collect::<HashSet<_>>();
    seen.clear();
    for r in &i.items {
        if !valid_id(&r.id) || !seen.insert(r.id.to_ascii_lowercase()) {
            return Err("Invalid or duplicate item identifier".into());
        }
        if !boxes.contains(&r.box_id) {
            return Err("Unknown box".into());
        }
        if !(1..=1_000_000).contains(&r.qty) {
            return Err("Quantity must be 1–1000000".into());
        }
        if r.name.trim().is_empty()
            || [&r.name, &r.category]
                .iter()
                .any(|s| s.chars().count() > 120 || !s.chars().all(printable))
        {
            return Err("Invalid name or category".into());
        }
    }
    Ok(())
}
fn same(a: &std::fs::Metadata, b: &std::fs::Metadata) -> bool {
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
pub fn read(path: &Path) -> Result<Inventory> {
    let m = std::fs::metadata(path).map_err(|_| "Unable to read inventory")?;
    if !m.is_file() || m.len() > MAX_BYTES {
        return Err("Choose ordinary inventory file up to 4 MiB".into());
    }
    let mut file = File::open(path).map_err(|_| "Unable to read inventory")?;
    let before = file.metadata().map_err(|_| "Unable to inspect inventory")?;
    if !same(&m, &before) {
        return Err("Inventory changed before read".into());
    }
    let mut raw = vec![];
    Read::by_ref(&mut file)
        .take(MAX_BYTES + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Unable to read inventory")?;
    let after = file.metadata().map_err(|_| "Unable to inspect inventory")?;
    let current = std::fs::metadata(path).map_err(|_| "Inventory unavailable")?;
    if !same(&before, &after) || !same(&after, &current) || raw.len() as u64 != before.len() {
        return Err("Inventory changed during read".into());
    }
    if raw.len() as u64 > MAX_BYTES {
        return Err("Inventory exceeds 4 MiB".into());
    }
    let data: Inventory =
        serde_json::from_slice(&raw).map_err(|_| "Invalid UTF-8 inventory or structure")?;
    validate(&data)?;
    Ok(data)
}
fn new_write(path: &Path, data: &[u8]) -> Result<()> {
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Cannot create new file (existing files are not overwritten)")?;
    f.write_all(data)
        .map_err(|_| "Incomplete output write".into())
}
pub fn save(path: &Path, i: &Inventory) -> Result<()> {
    validate(i)?;
    let mut data = serde_json::to_vec_pretty(i).map_err(|_| "Serialization failed")?;
    data.push(b'\n');
    if data.len() as u64 > MAX_BYTES {
        return Err("Inventory exceeds 4 MiB".into());
    }
    new_write(path, &data)
}
pub fn add_box(i: &Inventory, b: String) -> Result<Inventory> {
    let mut next = i.clone();
    next.boxes.push(b);
    validate(&next)?;
    Ok(next)
}
pub fn set_item(i: &Inventory, item: Item) -> Result<Inventory> {
    let mut next = i.clone();
    if let Some(existing) = next.items.iter_mut().find(|r| r.id == item.id) {
        *existing = item;
    } else {
        next.items.push(item);
    }
    validate(&next)?;
    Ok(next)
}
pub fn search(i: &Inventory, q: &str) -> Vec<Item> {
    let needle = q.case_fold().collect::<String>();
    i.items
        .iter()
        .filter(|r| {
            [&r.id, &r.name, &r.category, &r.box_id]
                .iter()
                .any(|v| v.case_fold().collect::<String>().contains(&needle))
        })
        .cloned()
        .collect()
}
pub fn labels(path: &Path, i: &Inventory) -> Result<()> {
    validate(i)?;
    let height = i.boxes.len().max(1) * 36;
    let mut svg=format!("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100mm\" height=\"{height}mm\" viewBox=\"0 0 100 {height}\">\n");
    for (n, b) in i.boxes.iter().enumerate() {
        let y = n * 36;
        svg.push_str(&format!("<rect x=\"1\" y=\"{}\" width=\"98\" height=\"34\" fill=\"white\" stroke=\"black\" stroke-width=\".4\"/><text x=\"50\" y=\"{}\" text-anchor=\"middle\" font-family=\"sans-serif\" font-size=\"4.3\">{b}</text>\n",y+1,y+20));
    }
    svg.push_str("</svg>\n");
    new_write(path, svg.as_bytes())
}
