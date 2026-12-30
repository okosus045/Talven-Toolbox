pub mod common;
pub mod table;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Clone, Debug)]
pub struct Requirement {
    pub id: String,
    pub distinct_tests: usize,
    pub passed: usize,
    pub failed: usize,
    pub pending: usize,
    pub blocked: usize,
    pub conflicting_or_unknown: usize,
    pub state: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub requirements: usize,
    pub distinct_mappings: usize,
    pub missing_requirement_rows: usize,
    pub missing_test_rows: usize,
    pub unknown_status_rows: usize,
    pub duplicate_mapping_rows: usize,
    pub conflicting_mappings: usize,
    pub unmapped_requirements: usize,
    pub fully_passed_requirements: usize,
    pub incomplete_requirements: usize,
    pub details: Option<Vec<Requirement>>,
    pub note: &'static str,
}
pub fn analyze(
    t: &table::Table,
    req: &str,
    test: &str,
    status: &str,
    detail: bool,
) -> Result<Report> {
    if req == test || req == status || test == status {
        return Err("Select three distinct column names".into());
    }
    if t.rows.iter().any(|r| r.len() != t.headers.len()) {
        return Err("Invalid table geometry".into());
    }
    let col = |s: &str| {
        t.headers
            .iter()
            .position(|v| v == s)
            .ok_or("Selected header not found")
    };
    let (a, b, c) = (col(req)?, col(test)?, col(status)?);
    let mut map: BTreeMap<&str, BTreeMap<&str, BTreeSet<String>>> = BTreeMap::new();
    let (
        mut missing_requirement_rows,
        mut missing_test_rows,
        mut unknown_status_rows,
        mut duplicate_mapping_rows,
    ) = (0, 0, 0, 0);
    for r in &t.rows {
        let req = r[a].trim();
        let test = r[b].trim();
        let st = r[c].trim().to_ascii_lowercase();
        if req.is_empty() {
            missing_requirement_rows += 1;
            continue;
        }
        let tests = map.entry(req).or_default();
        if test.is_empty() {
            missing_test_rows += 1;
            continue;
        }
        if !matches!(st.as_str(), "pass" | "fail" | "pending" | "blocked") {
            unknown_status_rows += 1
        }
        let set = tests.entry(test).or_default();
        if !set.is_empty() {
            duplicate_mapping_rows += 1
        }
        set.insert(st);
    }
    let (mut distinct_mappings, mut conflicting_mappings, mut unmapped, mut fully_passed) =
        (0, 0, 0, 0);
    let mut details = vec![];
    for (id, tests) in &map {
        let (mut passed, mut failed, mut pending, mut blocked, mut uncertain) = (0, 0, 0, 0, 0);
        distinct_mappings += tests.len();
        for s in tests.values() {
            if s.len() != 1 {
                conflicting_mappings += 1;
                uncertain += 1;
                continue;
            }
            match s.iter().next().unwrap().as_str() {
                "pass" => passed += 1,
                "fail" => failed += 1,
                "pending" => pending += 1,
                "blocked" => blocked += 1,
                _ => uncertain += 1,
            }
        }
        let state = if tests.is_empty() {
            unmapped += 1;
            "unmapped"
        } else if passed == tests.len() {
            fully_passed += 1;
            "all-recorded-tests-pass"
        } else {
            "incomplete-or-failed"
        };
        if detail {
            details.push(Requirement {
                id: (*id).into(),
                distinct_tests: tests.len(),
                passed,
                failed,
                pending,
                blocked,
                conflicting_or_unknown: uncertain,
                state,
            });
        }
    }
    Ok(Report{rows:t.rows.len(),requirements:map.len(),distinct_mappings,missing_requirement_rows,missing_test_rows,unknown_status_rows,duplicate_mapping_rows,conflicting_mappings,unmapped_requirements:unmapped,fully_passed_requirements:fully_passed,incomplete_requirements:map.len()-unmapped-fully_passed,details:if detail{Some(details)}else{None},note:"The table is user-supplied evidence. All-recorded-tests-pass does not prove requirement coverage, test correctness or system safety."})
}
