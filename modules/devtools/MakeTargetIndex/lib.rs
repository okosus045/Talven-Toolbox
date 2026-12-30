pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Target {
    pub name: String,
    pub lines: Vec<usize>,
    pub dependencies: Vec<String>,
    pub declared_phony: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub targets: Vec<Target>,
    pub rule_lines: usize,
    pub skipped_recipe_lines: usize,
    pub unsupported_lines: usize,
    pub distinct_dependency_names: usize,
    pub unresolved_target_names: Vec<String>,
    pub note: &'static str,
}
fn atom(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 256
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.' | b'/' | b'+'))
}
pub fn index(input: &str) -> Result<Report> {
    if input.len() > 4 * 1024 * 1024 {
        return Err("Makefile limit".into());
    }
    let mut refs: BTreeMap<String, (Vec<usize>, BTreeSet<String>)> = BTreeMap::new();
    let mut phony = BTreeSet::new();
    let (mut rule_lines, mut skipped_recipe_lines, mut unsupported_lines, mut edge_count) =
        (0, 0, 0, 0);
    let mut continuation = false;
    let mut define_depth = 0usize;
    for (i, line) in input.lines().enumerate() {
        if i >= 100000 {
            return Err("Line count limit".into());
        }
        let t = line.trim();
        if continuation {
            continuation = t.ends_with('\\');
            unsupported_lines += 1;
            continue;
        }
        if define_depth > 0 {
            if t == "endef" {
                define_depth -= 1;
            } else if t == "define" || t.starts_with("define ") {
                define_depth += 1;
            }
            unsupported_lines += 1;
            continue;
        }
        if line.starts_with('\t') {
            continuation = t.ends_with('\\');
            skipped_recipe_lines += 1;
            continue;
        }
        if t.is_empty() || t.starts_with('#') {
            continue;
        }
        if t.starts_with("define ") || t == "define" {
            define_depth = 1;
            unsupported_lines += 1;
            continue;
        }
        if t.ends_with('\\') {
            continuation = true;
            unsupported_lines += 1;
            continue;
        }
        let t = t.split('#').next().unwrap_or("").trim();
        if t.starts_with(".RECIPEPREFIX") {
            return Err("Custom recipe prefix unsupported".into());
        }
        if t.contains(['$', '%', '=', ';', '|', '\\'])
            || [
                "include ",
                "-include ",
                "sinclude ",
                "ifeq",
                "ifneq",
                "ifdef",
                "ifndef",
                "else",
                "endif",
                "override ",
                "export ",
                "unexport ",
            ]
            .iter()
            .any(|x| t.starts_with(x))
        {
            unsupported_lines += 1;
            continue;
        }
        let Some((l, r)) = t.split_once(':') else {
            unsupported_lines += 1;
            continue;
        };
        if r.contains(':') {
            unsupported_lines += 1;
            continue;
        }
        let names: Vec<_> = l.split_whitespace().collect();
        let deps: Vec<_> = r.split_whitespace().collect();
        if names.is_empty()
            || names.len() > 100
            || deps.len() > 1000
            || !names.iter().chain(deps.iter()).all(|s| atom(s))
        {
            unsupported_lines += 1;
            continue;
        }
        if names == [".PHONY"] {
            phony.extend(deps.into_iter().map(str::to_owned));
            if phony.len() > 10000 {
                return Err("Phony target limit".into());
            }
            continue;
        }
        if names.iter().any(|s| s.starts_with('.')) {
            unsupported_lines += 1;
            continue;
        }
        rule_lines += 1;
        for n in names {
            let v = refs.entry(n.into()).or_default();
            v.0.push(i + 1);
            for d in &deps {
                v.1.insert((*d).into());
                edge_count += 1;
                if edge_count > 50000 {
                    return Err("Dependency edge limit".into());
                }
            }
            if refs.len() > 10000 {
                return Err("Target count limit".into());
            }
        }
    }
    let all: BTreeSet<_> = refs.values().flat_map(|(_, d)| d.iter().cloned()).collect();
    let unresolved_target_names = all
        .iter()
        .filter(|d| !refs.contains_key(*d))
        .cloned()
        .collect();
    Ok(Report{targets:refs.into_iter().map(|(name,(lines,deps))|Target{declared_phony:phony.contains(&name),name,lines,dependencies:deps.into_iter().collect()}).collect(),rule_lines,skipped_recipe_lines,unsupported_lines,distinct_dependency_names:all.len(),unresolved_target_names,note:"Lexical subset of literal single-line target: dependency rules. Recipes not read into report, no commands/expansion/includes/conditional evaluation. Target-less dependencies may be files, not errors."})
}
