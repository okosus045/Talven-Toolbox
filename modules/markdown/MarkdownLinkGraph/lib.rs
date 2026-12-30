use regex::Regex;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::Read,
    path::{Component, Path, PathBuf},
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Clone, Debug)]
pub struct Edge {
    pub source: String,
    pub target: String,
    pub kind: &'static str,
    pub line: usize,
}
#[derive(Serialize, Debug)]
pub struct Node {
    pub file: String,
    pub incoming: usize,
    pub outgoing: usize,
}
#[derive(Serialize, Debug)]
pub struct Graph {
    pub nodes: Vec<Node>,
    pub edges: Vec<Edge>,
    pub unreadable: usize,
    pub skipped: usize,
    pub limited: bool,
}
fn link(m: &fs::Metadata) -> bool {
    if m.file_type().is_symlink() {
        return true;
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if m.file_attributes() & 0x400 != 0 {
            return true;
        }
    }
    false
}
fn allowed(path: &Path, root: &Path) -> bool {
    path.canonicalize().is_ok_and(|p| p.starts_with(root))
        && path.strip_prefix(root).ok().is_some_and(|p| {
            let mut curr = root.to_owned();
            p.components().all(|c| {
                curr.push(c);
                fs::symlink_metadata(&curr).is_ok_and(|m| !link(&m))
            })
        })
}
fn display(p: &Path) -> String {
    p.to_string_lossy()
        .replace('\\', "/")
        .chars()
        .map(|c| if c.is_control() { '�' } else { c })
        .collect()
}
fn resolve(source: &Path, dest: &str) -> Option<PathBuf> {
    if dest.starts_with('/') || dest.starts_with('\\') {
        return None;
    }
    let v = percent_encoding::percent_decode_str(dest)
        .decode_utf8()
        .ok()?;
    if v.contains('\\') || v.contains('\0') {
        return None;
    }
    let mut root = source.parent().unwrap_or(Path::new("")).to_owned();
    for c in Path::new(&*v).components() {
        match c {
            Component::Normal(s) => root.push(s),
            Component::CurDir => {}
            Component::ParentDir => {
                if !root.pop() {
                    return None;
                }
            }
            _ => return None,
        }
    }
    Some(root)
}
fn bounded(path: &Path) -> Result<String> {
    let m = fs::symlink_metadata(path)?;
    if link(&m) || !m.is_file() || m.len() > 1024 * 1024 {
        return Err("Not a bounded regular Markdown file".into());
    }
    let mut b = vec![];
    fs::File::open(path)?
        .take(1024 * 1024 + 1)
        .read_to_end(&mut b)?;
    if b.len() > 1024 * 1024 {
        return Err("File size limit".into());
    }
    Ok(String::from_utf8(b)?)
}
pub fn analyze(root: &Path, recursive: bool, cancel: &impl Fn() -> bool) -> Result<Graph> {
    let m = fs::symlink_metadata(root)?;
    if link(&m) || !m.is_dir() {
        return Err("Choose a real directory".into());
    }
    let root = root.canonicalize()?;
    let mut files = BTreeSet::new();
    let mut stack = vec![(root.clone(), 0)];
    let (mut visited, mut skipped, mut limited) = (0, 0, false);
    while let Some((dir, d)) = stack.pop() {
        if cancel() {
            return Err("Cancelled".into());
        }
        if !allowed(&dir, &root) {
            skipped += 1;
            continue;
        }
        let rd = match fs::read_dir(&dir) {
            Ok(r) => r,
            Err(_) => {
                skipped += 1;
                continue;
            }
        };
        let mut items = vec![];
        for e in rd {
            if visited >= 10000 {
                limited = true;
                break;
            }
            visited += 1;
            if let Ok(e) = e {
                items.push(e)
            } else {
                skipped += 1
            }
        }
        items.sort_by_key(|e| e.file_name());
        for e in items {
            if files.len() >= 1000 {
                limited = true;
                break;
            }
            let p = e.path();
            let m = match fs::symlink_metadata(&p) {
                Ok(m) => m,
                Err(_) => {
                    skipped += 1;
                    continue;
                }
            };
            if link(&m) {
                skipped += 1;
                continue;
            }
            if m.is_dir() {
                if recursive && d < 16 {
                    stack.push((p, d + 1))
                } else if recursive {
                    limited = true
                }
            } else if m.is_file()
                && matches!(
                    p.extension()
                        .and_then(|e| e.to_str())
                        .unwrap_or("")
                        .to_ascii_lowercase()
                        .as_str(),
                    "md" | "markdown"
                )
            {
                files.insert(p.strip_prefix(&root)?.to_owned());
            }
        }
        if limited && visited >= 10000 || files.len() >= 1000 {
            limited = true;
            break;
        }
    }
    let re =
        Regex::new(r"\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s()]+))(?:\s+[^\n()]*)?\s*\)").unwrap();
    let scheme = Regex::new(r"^[A-Za-z][A-Za-z0-9+.-]*:").unwrap();
    let mut nodes: BTreeMap<PathBuf, (usize, usize)> =
        files.iter().cloned().map(|p| (p, (0, 0))).collect();
    let (mut edges, mut unreadable) = (vec![], 0);
    for source in &files {
        if cancel() {
            return Err("Cancelled".into());
        }
        let path = root.join(source);
        if !allowed(&path, &root) {
            unreadable += 1;
            continue;
        }
        let text = match bounded(&path) {
            Ok(t) => t,
            Err(_) => {
                unreadable += 1;
                continue;
            }
        };
        let mut fence = None;
        for (i, line) in text.lines().enumerate() {
            if i % 128 == 0 && cancel() {
                return Err("Cancelled".into());
            }
            let t = line.trim_start();
            if t.starts_with("```") || t.starts_with("~~~") {
                let f = t.as_bytes()[0];
                if fence == Some(f) {
                    fence = None
                } else if fence.is_none() {
                    fence = Some(f)
                }
                continue;
            }
            if fence.is_some() || line.starts_with("    ") || line.starts_with('\t') {
                continue;
            }
            for c in re.captures_iter(line) {
                let whole = c.get(0).unwrap();
                if line[..whole.start()].ends_with('!')
                    || line[..whole.start()].ends_with('\\')
                    || line[..whole.start()].matches('`').count() % 2 == 1
                {
                    continue;
                }
                let raw = c.get(1).or_else(|| c.get(2)).unwrap().as_str();
                let base = raw.split(['#', '?']).next().unwrap_or("");
                let (target, kind) = if scheme.is_match(raw) || raw.starts_with("//") {
                    ("<external link>".to_owned(), "external")
                } else if base.is_empty() {
                    (display(source), "fragment-unchecked")
                } else if let Some(p) = resolve(source, base) {
                    if files.contains(&p) {
                        nodes.get_mut(&p).unwrap().0 += 1;
                        (display(&p), "markdown")
                    } else if matches!(
                        p.extension()
                            .and_then(|s| s.to_str())
                            .unwrap_or("")
                            .to_ascii_lowercase()
                            .as_str(),
                        "md" | "markdown"
                    ) {
                        (display(&p), "missing-or-excluded")
                    } else {
                        (display(&p), "non-markdown-unchecked")
                    }
                } else {
                    ("<outside or invalid path>".into(), "outside-or-invalid")
                };
                nodes.get_mut(source).unwrap().1 += 1;
                edges.push(Edge {
                    source: display(source),
                    target,
                    kind,
                    line: i + 1,
                });
                if edges.len() >= 20000 {
                    limited = true;
                    break;
                }
            }
            if edges.len() >= 20000 {
                break;
            }
        }
        if edges.len() >= 20000 {
            break;
        }
    }
    Ok(Graph {
        nodes: nodes
            .into_iter()
            .map(|(p, (incoming, outgoing))| Node {
                file: display(&p),
                incoming,
                outgoing,
            })
            .collect(),
        edges,
        unreadable,
        skipped,
        limited,
    })
}
pub fn save(graph: &Graph, path: &Path) -> Result<()> {
    use std::io::Write;
    let bytes = serde_json::to_vec_pretty(graph)?;
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)?;
    f.write_all(&bytes)?;
    f.sync_all()?;
    Ok(())
}
