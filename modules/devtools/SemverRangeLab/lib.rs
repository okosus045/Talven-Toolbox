pub mod common;
use semver::{Version, VersionReq};
use serde::Serialize;
use std::collections::BTreeSet;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Sample {
    pub version: String,
    pub matches: Option<bool>,
    pub error: Option<&'static str>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub requirement: String,
    pub canonical_requirement: String,
    pub samples: Vec<Sample>,
    pub matching: usize,
    pub nonmatching: usize,
    pub invalid: usize,
    pub note: &'static str,
}
pub fn patch_samples(from: &str, count: usize) -> Result<Vec<String>> {
    if !(1..=1000).contains(&count) {
        return Err("Sample count 1–1000".into());
    }
    let v = Version::parse(from).map_err(|_| "Invalid start version")?;
    if !v.pre.is_empty() || !v.build.is_empty() {
        return Err("Sample start requires stable release, no pre/build".into());
    }
    let end = v
        .patch
        .checked_add(count as u64 - 1)
        .ok_or("Patch overflow")?;
    Ok((v.patch..=end)
        .map(|p| format!("{}.{}.{}", v.major, v.minor, p))
        .collect())
}
pub fn evaluate(req: &str, candidates: &[String]) -> Result<Report> {
    if req.len() > 4096 || candidates.len() > 2000 || candidates.iter().any(|s| s.len() > 256) {
        return Err("Input limit".into());
    }
    let r = VersionReq::parse(req).map_err(|_| "Invalid Rust semver requirement")?;
    let mut samples = vec![];
    let (mut matching, mut nonmatching, mut invalid) = (0, 0, 0);
    let mut seen = BTreeSet::new();
    for raw in candidates {
        let s = raw.trim();
        if s.is_empty() || !seen.insert(s) {
            continue;
        }
        let m = match Version::parse(s) {
            Ok(v) => {
                let b = r.matches(&v);
                if b {
                    matching += 1
                } else {
                    nonmatching += 1
                }
                Some(b)
            }
            Err(_) => {
                invalid += 1;
                None
            }
        };
        samples.push(Sample {
            version: s.into(),
            matches: m,
            error: if m.is_none() {
                Some("invalid-version")
            } else {
                None
            },
        })
    }
    Ok(Report{requirement:req.into(),canonical_requirement:r.to_string(),samples,matching,nonmatching,invalid,note:"Rust semver crate requirement semantics, sampled candidates only. Not a full solver, registry lookup, dependency/security or compatibility guarantee."})
}
