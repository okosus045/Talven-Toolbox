mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Clone, Debug)]
pub struct Options {
    pub prefix: Option<String>,
    pub suffix: Option<String>,
    pub trim: bool,
    pub ignore_case: bool,
    pub preview: bool,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub lines: usize,
    pub prefix_matches: usize,
    pub suffix_matches: usize,
    pub matches: usize,
    pub positions: Vec<usize>,
    pub omitted_positions: usize,
    pub notice: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Preview {
    pub line: usize,
    pub text: String,
    pub truncated: bool,
}
pub struct Review {
    pub summary: Summary,
    pub preview: Vec<Preview>,
}
fn norm(s: &str, o: &Options) -> String {
    let s = if o.trim { s.trim() } else { s };
    if o.ignore_case {
        s.to_lowercase()
    } else {
        s.into()
    }
}
pub fn search(p: &Path, o: &Options) -> Result<Review, String> {
    if o.prefix.is_none() && o.suffix.is_none()
        || o.prefix
            .iter()
            .chain(o.suffix.iter())
            .any(|x| x.is_empty() || x.len() > 512)
    {
        return Err("Specify at least one nonempty prefix/suffix up to 512 bytes".into());
    }
    let text = local::read(p, 4 * 1024 * 1024)?;
    let prefix = o.prefix.as_deref().map(|s| norm(s, o));
    let suffix = o.suffix.as_deref().map(|s| norm(s, o));
    if prefix.as_ref().is_some_and(String::is_empty)
        || suffix.as_ref().is_some_and(String::is_empty)
    {
        return Err("Comparison became empty after trim".into());
    }
    let mut r=Summary{lines:0,prefix_matches:0,suffix_matches:0,matches:0,positions:vec![],omitted_positions:0,notice:"Literal line prefix/suffix, both provided means AND. Optional trim/lowercase. Preview explicitly requested and bounded; metadata report never contains raw lines."};
    let mut preview = vec![];
    let b = text.as_bytes();
    let mut pos = 0;
    while pos < b.len() {
        if r.lines >= 100_000 {
            return Err("Line count exceeded".into());
        }
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\r' | b'\n') {
            pos += 1
        }
        let raw = &text[start..pos];
        if pos < b.len() {
            if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
                pos += 2
            } else {
                pos += 1
            }
        }
        r.lines += 1;
        let s = norm(raw, o);
        let pm = prefix.as_ref().is_some_and(|x| s.starts_with(x));
        let sm = suffix.as_ref().is_some_and(|x| s.ends_with(x));
        if pm {
            r.prefix_matches += 1
        }
        if sm {
            r.suffix_matches += 1
        }
        if (prefix.is_none() || pm) && (suffix.is_none() || sm) {
            r.matches += 1;
            if r.positions.len() < 20_000 {
                r.positions.push(r.lines)
            } else {
                r.omitted_positions += 1
            }
            if o.preview && preview.len() < 100 {
                let t: String = raw
                    .chars()
                    .take(1024)
                    .map(|c| {
                        if c.is_control()
                            || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
                        {
                            '�'
                        } else {
                            c
                        }
                    })
                    .collect();
                preview.push(Preview {
                    line: r.lines,
                    text: t,
                    truncated: raw.chars().count() > 1024,
                })
            }
        }
    }
    Ok(Review {
        summary: r,
        preview,
    })
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}
