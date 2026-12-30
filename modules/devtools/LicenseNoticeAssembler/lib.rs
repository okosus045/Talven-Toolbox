pub mod common;
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Clone, Debug)]
pub struct Snippet {
    pub label: String,
    pub path: PathBuf,
}
pub fn parse_spec(s: &str) -> Result<Snippet> {
    let (label, path) = s.split_once('=').ok_or("Expected LABEL=PATH")?;
    validate_label(label)?;
    if path.is_empty() {
        return Err("Empty path".into());
    }
    Ok(Snippet {
        label: label.into(),
        path: PathBuf::from(path),
    })
}
fn validate_label(s: &str) -> Result<()> {
    if s.trim() != s
        || s.is_empty()
        || s.chars().count() > 128
        || s.chars()
            .any(|c| c.is_control() || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}'))
    {
        return Err("Label must be 1–128 printable characters, no outer whitespace".into());
    }
    Ok(())
}
pub fn assemble(snippets: &[Snippet], title: &str) -> Result<String> {
    validate_label(title)?;
    if snippets.is_empty() || snippets.len() > 100 {
        return Err("Select 1–100 snippets".into());
    }
    let mut labels = BTreeSet::new();
    let mut out = format!(
        "{title}\n{}\n\n",
        (0..title.chars().count()).map(|_| '=').collect::<String>()
    );
    for (i, s) in snippets.iter().enumerate() {
        validate_label(&s.label)?;
        if !labels.insert(s.label.clone()) {
            return Err("Duplicate snippet label".into());
        }
        let text = common::read(&s.path, 512 * 1024)?;
        if text.is_empty() {
            return Err("Empty snippet".into());
        }
        out.push_str(&format!("----- {}. {} -----\n", i + 1, s.label));
        out.push_str(&text);
        if !text.ends_with('\n') {
            out.push('\n')
        }
        out.push_str(&format!("----- END {} -----\n\n", i + 1));
        if out.len() > 4 * 1024 * 1024 {
            return Err("Combined notice exceeds 4 MiB".into());
        }
    }
    Ok(out)
}
pub fn export(bytes: &str, p: &Path) -> Result<()> {
    if bytes.len() > 4 * 1024 * 1024 {
        return Err("Output limit".into());
    }
    common::write_new(p, bytes.as_bytes())
}
