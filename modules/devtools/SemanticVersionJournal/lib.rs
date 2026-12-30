pub mod common;
use semver::Version;
use serde::{Deserialize, Serialize};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub const CATEGORIES: [&str; 5] = ["breaking", "feature", "fix", "docs", "other"];
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Change {
    pub category: String,
    pub description: String,
}
#[derive(Serialize, Debug)]
pub struct Proposal {
    pub current: String,
    pub proposed: String,
    pub bump: &'static str,
    pub change_count: usize,
    pub note: &'static str,
}
pub fn parse_change(s: &str) -> Result<Change> {
    let (c, d) = s.split_once('=').ok_or("Expected category=description")?;
    let ch = Change {
        category: c.into(),
        description: d.into(),
    };
    validate(&ch)?;
    Ok(ch)
}
fn validate(c: &Change) -> Result<()> {
    if !CATEGORIES.contains(&c.category.as_str())
        || c.description.trim().is_empty()
        || c.description.len() > 4096
        || c.description.chars().any(|c| c.is_control())
    {
        return Err(
            "Use known category and one nonempty printable description (≤4096 bytes)".into(),
        );
    }
    Ok(())
}
pub fn propose(current: &str, changes: &[Change]) -> Result<Proposal> {
    if changes.len() > 1000 {
        return Err("Change count limit".into());
    }
    let mut v = Version::parse(current).map_err(|_| "Invalid SemVer release")?;
    if !v.pre.is_empty() || !v.build.is_empty() {
        return Err("Use stable current version without prerelease/build metadata".into());
    }
    let mut level = 0;
    for c in changes {
        validate(c)?;
        level = level.max(match c.category.as_str() {
            "breaking" => 3,
            "feature" => 2,
            "fix" => 1,
            _ => 0,
        })
    }
    let bump = match level {
        3 => {
            v.major = v.major.checked_add(1).ok_or("Version overflow")?;
            v.minor = 0;
            v.patch = 0;
            "major"
        }
        2 => {
            v.minor = v.minor.checked_add(1).ok_or("Version overflow")?;
            v.patch = 0;
            "minor"
        }
        1 => {
            v.patch = v.patch.checked_add(1).ok_or("Version overflow")?;
            "patch"
        }
        _ => "none",
    };
    Ok(Proposal{current:current.into(),proposed:v.to_string(),bump,change_count:changes.len(),note:"Manual category-based proposal, not automatic compatibility analysis. Breaking→major (including 0.x), feature→minor, fix→patch, docs/other→none. Review before release."})
}
pub fn markdown(p: &Proposal, changes: &[Change]) -> Result<String> {
    if propose(&p.current, changes)?.proposed != p.proposed {
        return Err("Proposal differs from current changes".into());
    }
    let mut s = format!("## [{}]\n\n", p.proposed);
    for cat in CATEGORIES {
        let v: Vec<_> = changes.iter().filter(|c| c.category == cat).collect();
        if v.is_empty() {
            continue;
        }
        s.push_str(&format!("### {cat}\n"));
        for c in v {
            s.push_str(&format!("- {}\n", c.description))
        }
        s.push('\n')
    }
    Ok(s)
}
