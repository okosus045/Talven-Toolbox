pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug, Clone)]
pub struct Edge {
    pub from: String,
    pub target: String,
    pub kind: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Graph {
    pub features: Vec<String>,
    pub implicit_optional_features: Vec<String>,
    pub edges: Vec<Edge>,
    pub unresolved_plain_edges: usize,
    pub cycles: Vec<Vec<String>>,
    pub cycle_examples_limited: bool,
    pub note: &'static str,
}
fn optional_deps(v: &toml::Value, out: &mut BTreeSet<String>) {
    for key in ["dependencies", "build-dependencies", "dev-dependencies"] {
        if let Some(t) = v.get(key).and_then(toml::Value::as_table) {
            for (k, d) in t {
                if d.get("optional").and_then(toml::Value::as_bool) == Some(true) {
                    out.insert(k.clone());
                }
            }
        }
    }
}
pub fn parse(s: &str) -> Result<Graph> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("Manifest limit 2 MiB".into());
    }
    let v: toml::Value = toml::from_str(s).map_err(|_| "Invalid TOML or duplicate keys")?;
    let mut optional = BTreeSet::new();
    optional_deps(&v, &mut optional);
    if let Some(t) = v.get("target").and_then(toml::Value::as_table) {
        for x in t.values() {
            optional_deps(x, &mut optional)
        }
    }
    let empty = toml::map::Map::new();
    let features = v
        .get("features")
        .map(|v| v.as_table().ok_or("features must be a table"))
        .transpose()?
        .unwrap_or(&empty);
    if features.len() > 1000 {
        return Err("Feature count limit".into());
    }
    let mut plain = vec![];
    let mut suppressed = BTreeSet::new();
    for (name, entries) in features {
        if name.len() > 256 {
            return Err("Feature name limit".into());
        }
        let entries = entries.as_array().ok_or("Feature members must be arrays")?;
        for x in entries {
            let x = x.as_str().ok_or("Feature members must be strings")?;
            if x.len() > 256 {
                return Err("Feature reference limit".into());
            }
            if let Some(dep) = x.strip_prefix("dep:") {
                suppressed.insert(dep.to_owned());
            }
            plain.push((name.clone(), x.to_owned()));
            if plain.len() > 10000 {
                return Err("Feature edge limit".into());
            }
        }
    }
    let active: BTreeSet<_> = features
        .keys()
        .cloned()
        .chain(
            optional
                .difference(&suppressed)
                .filter(|n| !features.contains_key(*n))
                .cloned(),
        )
        .collect();
    let implicit: Vec<_> = active
        .iter()
        .filter(|n| !features.contains_key(*n))
        .cloned()
        .collect();
    let mut edges = vec![];
    let mut unresolved = 0;
    let mut adj: BTreeMap<String, Vec<String>> =
        active.iter().map(|n| (n.clone(), vec![])).collect();
    for (name, x) in plain {
        let kind = if x.starts_with("dep:") {
            "dependency-activation"
        } else if x.contains("?/") {
            "weak-dependency-feature"
        } else if x.contains('/') {
            "dependency-feature"
        } else if active.contains(&x) {
            adj.get_mut(&name).unwrap().push(x.clone());
            "local-feature"
        } else {
            unresolved += 1;
            "unresolved-plain-reference"
        };
        edges.push(Edge {
            from: name,
            target: x,
            kind,
        })
    }
    let mut colors: BTreeMap<&str, u8> = BTreeMap::new();
    let mut cycles = vec![];
    let mut capped = false;
    for root in adj.keys() {
        if colors.contains_key(root.as_str()) {
            continue;
        }
        let mut stack = vec![(root.as_str(), 0usize)];
        colors.insert(root, 1);
        while let Some((n, i)) = stack.last_mut() {
            let list = &adj[*n];
            if *i >= list.len() {
                colors.insert(*n, 2);
                stack.pop();
                continue;
            }
            let next = list[*i].as_str();
            *i += 1;
            match colors.get(next) {
                Some(1) => {
                    if cycles.len() < 100 {
                        let start = stack.iter().position(|(v, _)| *v == next).unwrap();
                        let mut c: Vec<String> =
                            stack[start..].iter().map(|(n, _)| (*n).into()).collect();
                        c.push(next.into());
                        cycles.push(c)
                    } else {
                        capped = true
                    }
                }
                Some(2) => {}
                _ => {
                    colors.insert(next, 1);
                    stack.push((next, 0));
                }
            }
        }
    }
    Ok(Graph{features:features.keys().cloned().collect(),implicit_optional_features:implicit,edges,unresolved_plain_edges:unresolved,cycles,cycle_examples_limited:capped,note:"Lexical graph only: no cargo execution or workspace/package resolution, target conditions ignored, dependency feature edges not expanded. Cycles are DFS examples, not exhaustive."})
}
pub fn closure(g: &Graph, start: &str) -> Result<Vec<String>> {
    let nodes: BTreeSet<_> = g
        .features
        .iter()
        .chain(g.implicit_optional_features.iter())
        .map(String::as_str)
        .collect();
    if !nodes.contains(start) {
        return Err("Unknown local feature".into());
    }
    let mut found = BTreeSet::new();
    let mut pending = vec![start];
    while let Some(n) = pending.pop() {
        if !found.insert(n) {
            continue;
        }
        pending.extend(
            g.edges
                .iter()
                .filter(|e| e.from == n && e.kind == "local-feature")
                .map(|e| e.target.as_str()),
        );
    }
    Ok(found.into_iter().map(str::to_owned).collect())
}
