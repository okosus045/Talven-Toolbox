pub mod common;
use serde::Serialize;
use std::collections::BTreeMap;
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct Dependency {
    pub name: String,
    pub package: Option<String>,
    pub scope: String,
    pub source_kind: &'static str,
    pub version: Option<String>,
    pub invalid_version: bool,
    pub optional: bool,
    pub feature_count: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub dependencies: Vec<Dependency>,
    pub count: usize,
    pub source_counts: BTreeMap<String, usize>,
    pub invalid_versions: usize,
    pub note: &'static str,
}
fn safe_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 256
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
}
fn collect(v: &toml::Value, prefix: &str, out: &mut Vec<Dependency>) -> Result<()> {
    for key in ["dependencies", "dev-dependencies", "build-dependencies"] {
        let Some(tbl) = v.get(key) else { continue };
        let t = tbl.as_table().ok_or("Dependency section must be a table")?;
        for (name, dep) in t {
            if !safe_name(name) {
                return Err("Invalid dependency name".into());
            }
            let (ver, source, package, optional, feature_count) = if let Some(s) = dep.as_str() {
                (Some(s), "registry", None, false, 0)
            } else {
                let t = dep
                    .as_table()
                    .ok_or("Dependency entry must be string/table")?;
                let mut srcs = vec![];
                for (k, label) in [("git", "git"), ("path", "path"), ("registry", "registry")] {
                    if t.contains_key(k) {
                        srcs.push(label)
                    }
                }
                if t.get("workspace").and_then(toml::Value::as_bool) == Some(true) {
                    srcs.push("workspace")
                }
                let source = if srcs.len() > 1 {
                    "mixed/unresolved"
                } else {
                    srcs.first().copied().unwrap_or("registry")
                };
                let package = t
                    .get("package")
                    .and_then(toml::Value::as_str)
                    .filter(|s| safe_name(s))
                    .map(str::to_owned);
                let ver = t.get("version").and_then(toml::Value::as_str);
                let opt = t.get("optional").and_then(toml::Value::as_bool) == Some(true);
                let n = t
                    .get("features")
                    .and_then(toml::Value::as_array)
                    .map(Vec::len)
                    .unwrap_or(0);
                (ver, source, package, opt, n)
            };
            let version = ver
                .filter(|s| s.len() <= 256)
                .and_then(|s| semver::VersionReq::parse(s).ok())
                .map(|r| r.to_string());
            let invalid_version = ver.is_some() && version.is_none()
                || dep
                    .as_table()
                    .is_some_and(|t| t.contains_key("version") && ver.is_none());
            out.push(Dependency {
                name: name.clone(),
                package,
                scope: format!("{prefix}{key}"),
                source_kind: source,
                version,
                invalid_version,
                optional,
                feature_count,
            });
            if out.len() > 10000 {
                return Err("Dependency entry limit".into());
            }
        }
    }
    Ok(())
}
pub fn index(s: &str) -> Result<Report> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("Manifest limit".into());
    }
    let v: toml::Value = toml::from_str(s).map_err(|_| "Invalid TOML or duplicate keys")?;
    let mut deps = vec![];
    collect(&v, "", &mut deps)?;
    if let Some(w) = v.get("workspace") {
        collect(w, "workspace.", &mut deps)?
    }
    if let Some(t) = v.get("target").and_then(toml::Value::as_table) {
        for (i, (_, cond)) in t.iter().enumerate() {
            collect(cond, &format!("target-group-{}.", i + 1), &mut deps)?
        }
    }
    let mut counts = BTreeMap::new();
    for d in &deps {
        *counts.entry(d.source_kind.into()).or_insert(0) += 1
    }
    let invalid_versions = deps.iter().filter(|d| d.invalid_version).count();
    Ok(Report{count:deps.len(),dependencies:deps,source_counts:counts,invalid_versions,note:"Lexical dependency inventory of selected Cargo.toml only; no Cargo execution, workspace inheritance or target resolution. Git URLs, registry values, path values, target conditions, and invalid version text omitted."})
}
