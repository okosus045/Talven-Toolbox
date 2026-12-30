pub mod common;
use serde_json::{json, Value};
use unicode_segmentation::UnicodeSegmentation;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub fn analyze(s: &str, _: &str) -> Result<Value> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("UTF-8 input limit".into());
    }
    let mut max_line = 0;
    let mut nonblank = 0;
    let mut lines = 0;
    for l in s.lines() {
        lines += 1;
        nonblank += usize::from(!l.trim().is_empty());
        max_line = max_line.max(l.graphemes(true).count());
    }
    Ok(
        json!({"utf8_bytes":s.len(),"unicode_scalars":s.chars().count(),"grapheme_clusters":s.graphemes(true).count(),"unicode_words":s.unicode_words().count(),"whitespace_delimited_fields":s.split_whitespace().count(),"lines":lines,"nonblank_lines":nonblank,"max_line_graphemes":max_line,"note":"Unicode word/grapheme boundaries (not LLM tokenizer); LF/CRLF line semantics, no extra trailing empty line; no sample text in report."}),
    )
}
