mod fileguard;
mod local;
use serde::Serialize;
use std::path::Path;
#[derive(Clone, Debug, Serialize)]
pub struct Line {
    pub line: usize,
    pub byte_offset: usize,
    pub byte_length: usize,
    pub chars: usize,
    pub ending: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Summary {
    pub bytes: usize,
    pub lines: usize,
    pub longest_bytes: usize,
    pub index: Vec<Line>,
    pub notice: &'static str,
}
pub struct Index {
    pub summary: Summary,
    text: String,
}
pub fn index(p: &Path) -> Result<Index, String> {
    let text = local::read(p, 8 * 1024 * 1024)?;
    let b = text.as_bytes();
    let mut pos = 0;
    let mut r=Summary{bytes:b.len(),lines:0,longest_bytes:0,index:vec![],notice:"UTF-8 byte offsets from start, lengths exclude line ending; CRLF/LF/CR supported. Raw lines only by explicit selection. No source changes."};
    while pos < b.len() {
        if r.lines >= 100_000 {
            return Err("Line count limit exceeded".into());
        }
        let start = pos;
        while pos < b.len() && !matches!(b[pos], b'\n' | b'\r') {
            pos += 1
        }
        let len = pos - start;
        let chars = text[start..pos].chars().count();
        let e = if pos == b.len() {
            "none"
        } else if b[pos] == b'\r' && b.get(pos + 1) == Some(&b'\n') {
            pos += 2;
            "crlf"
        } else if b[pos] == b'\r' {
            pos += 1;
            "cr"
        } else {
            pos += 1;
            "lf"
        };
        r.lines += 1;
        r.longest_bytes = r.longest_bytes.max(len);
        r.index.push(Line {
            line: r.lines,
            byte_offset: start,
            byte_length: len,
            chars,
            ending: e,
        });
    }
    Ok(Index { summary: r, text })
}
impl Index {
    pub fn line(&self, n: usize) -> Result<&str, String> {
        let l = self
            .summary
            .index
            .get(n.checked_sub(1).ok_or("Line numbers start at 1")?)
            .ok_or("Line outside selected file")?;
        if l.byte_length > 256 * 1024 {
            return Err("Selected line exceeds retrieval cap".into());
        }
        Ok(&self.text[l.byte_offset..l.byte_offset + l.byte_length])
    }
}
pub fn save(p: &Path, r: &Summary) -> Result<(), String> {
    local::report(p, r)
}
