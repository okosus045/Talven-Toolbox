pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Status {
    Pass,
    Fail,
    Error,
    Skipped,
    Unknown,
}
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
pub struct Key {
    pub suite: Vec<String>,
    pub classname: String,
    pub name: String,
}
pub type Tests = BTreeMap<Key, Status>;
pub fn parse(s: &str) -> Result<Tests> {
    if s.len() > 8 * 1024 * 1024 {
        return Err("XML limit 8 MiB".into());
    }
    if s.contains("<!DOCTYPE") || s.contains("<!ENTITY") {
        return Err("DTD/entities not supported".into());
    }
    let doc = roxmltree::Document::parse_with_options(
        s,
        roxmltree::ParsingOptions {
            allow_dtd: false,
            nodes_limit: 200000,
        },
    )
    .map_err(|_| "Invalid or unsupported XML")?;
    let root = doc.root_element();
    if !matches!(root.tag_name().name(), "testsuite" | "testsuites") {
        return Err("Expected JUnit testsuite/testsuites XML root".into());
    }
    let mut tests = BTreeMap::new();
    for node in root
        .descendants()
        .filter(|n| n.is_element() && n.tag_name().name() == "testcase")
    {
        if !node
            .parent()
            .is_some_and(|p| p.is_element() && p.tag_name().name() == "testsuite")
        {
            return Err("Unexpected testcase nesting".into());
        }
        let name = node.attribute("name").ok_or("Testcase missing name")?;
        let class = node.attribute("classname").unwrap_or("");
        let mut suite: Vec<_> = node
            .ancestors()
            .skip(1)
            .filter(|n| n.is_element() && n.tag_name().name() == "testsuite")
            .map(|n| n.attribute("name").unwrap_or("").to_owned())
            .collect();
        suite.reverse();
        if name.is_empty()
            || name.len() > 1024
            || class.len() > 1024
            || suite.len() > 32
            || suite.iter().any(|x| x.len() > 512)
        {
            return Err("Test identity limit".into());
        }
        let outcomes: BTreeSet<_> = node
            .children()
            .filter(|n| n.is_element())
            .filter_map(|n| match n.tag_name().name() {
                "failure" => Some(0),
                "error" => Some(1),
                "skipped" => Some(2),
                _ => None,
            })
            .collect();
        let status = if outcomes.len() > 1 {
            Status::Unknown
        } else {
            match outcomes.iter().next() {
                Some(0) => Status::Fail,
                Some(1) => Status::Error,
                Some(2) => Status::Skipped,
                _ => match node.attribute("status").map(|s| s.to_ascii_lowercase()) {
                    None => Status::Pass,
                    Some(s) if matches!(s.as_str(), "pass" | "passed" | "success") => Status::Pass,
                    Some(s) if matches!(s.as_str(), "fail" | "failed" | "failure") => Status::Fail,
                    Some(s) if s == "error" => Status::Error,
                    Some(s) if matches!(s.as_str(), "skipped" | "notrun" | "disabled") => {
                        Status::Skipped
                    }
                    _ => Status::Unknown,
                },
            }
        };
        let key = Key {
            suite,
            classname: class.into(),
            name: name.into(),
        };
        if tests.insert(key, status).is_some() {
            return Err("Duplicate testcase identity; comparison ambiguous".into());
        }
        if tests.len() > 50000 {
            return Err("Testcase limit".into());
        }
    }
    Ok(tests)
}
#[derive(Serialize, Debug)]
pub struct Change {
    pub key: Key,
    pub old: Option<Status>,
    pub new: Option<Status>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_count: usize,
    pub new_count: usize,
    pub added: usize,
    pub removed: usize,
    pub unchanged: usize,
    pub changed: usize,
    pub pass_to_nonpass: usize,
    pub nonpass_to_pass: usize,
    pub changes: Option<Vec<Change>>,
    pub note: &'static str,
}
pub fn compare(a: &Tests, b: &Tests, detail: bool) -> Report {
    let keys: BTreeSet<_> = a.keys().chain(b.keys()).collect();
    let (mut added, mut removed, mut unchanged, mut changed, mut worse, mut better) =
        (0, 0, 0, 0, 0, 0);
    let mut changes = vec![];
    for k in keys {
        let (old, new) = (a.get(k).copied(), b.get(k).copied());
        match (old, new) {
            (None, Some(_)) => added += 1,
            (Some(_), None) => removed += 1,
            (Some(x), Some(y)) if x == y => {
                unchanged += 1;
                continue;
            }
            (Some(x), Some(y)) => {
                changed += 1;
                if x == Status::Pass && y != Status::Pass {
                    worse += 1
                }
                if x != Status::Pass && y == Status::Pass {
                    better += 1
                }
            }
            _ => unreachable!(),
        }
        if detail {
            changes.push(Change {
                key: k.clone(),
                old,
                new,
            })
        }
    }
    Report{old_count:a.len(),new_count:b.len(),added,removed,unchanged,changed,pass_to_nonpass:worse,nonpass_to_pass:better,changes:if detail{Some(changes)}else{None},note:"Comparison of supplied JUnit testcase outcomes only; no test execution or correctness guarantee. Duplicate identities rejected, missing/added tests not silently treated as pass."}
}
