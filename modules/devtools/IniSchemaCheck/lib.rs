use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{Read, Write},
    path::Path,
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Schema {
    pub sections: BTreeMap<String, BTreeMap<String, Rule>>,
    #[serde(default)]
    pub allow_unknown: bool,
}
#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Rule {
    #[serde(rename = "type")]
    pub kind: Kind,
    #[serde(default)]
    pub required: bool,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub choices: Option<Vec<String>>,
}
#[derive(Deserialize, Debug)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    String,
    Integer,
    Number,
    Boolean,
}
#[derive(Serialize, Clone, Debug)]
pub struct Issue {
    pub line: Option<usize>,
    pub section: String,
    pub key: String,
    pub code: &'static str,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub sections: usize,
    pub keys: usize,
    pub valid: bool,
    pub issues: Vec<Issue>,
}
pub fn read(path: &Path) -> Result<String> {
    let m = fs::symlink_metadata(path)?;
    if m.file_type().is_symlink() || !m.is_file() || m.len() > 4 * 1024 * 1024 {
        return Err("Select regular file ≤4 MiB".into());
    }
    let mut b = vec![];
    fs::File::open(path)?
        .take(4 * 1024 * 1024 + 1)
        .read_to_end(&mut b)?;
    if b.len() > 4 * 1024 * 1024 {
        return Err("Input limit".into());
    }
    Ok(String::from_utf8(b)?)
}
fn ident(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 256
        && s.chars()
            .all(|c| !c.is_control() && !matches!(c, '[' | ']' | '=' | ':' | ';' | '#'))
}
#[derive(Debug)]
struct Strict;
impl<'de> Deserialize<'de> for Strict {
    fn deserialize<D: serde::Deserializer<'de>>(d: D) -> std::result::Result<Self, D::Error> {
        struct V;
        impl<'de> serde::de::Visitor<'de> for V {
            type Value = Strict;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("valid JSON without duplicate keys")
            }
            fn visit_bool<E: serde::de::Error>(self, _: bool) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_i64<E: serde::de::Error>(self, _: i64) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_u64<E: serde::de::Error>(self, _: u64) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_f64<E: serde::de::Error>(self, _: f64) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_str<E: serde::de::Error>(self, _: &str) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_unit<E: serde::de::Error>(self) -> std::result::Result<Strict, E> {
                Ok(Strict)
            }
            fn visit_seq<A: serde::de::SeqAccess<'de>>(
                self,
                mut a: A,
            ) -> std::result::Result<Strict, A::Error> {
                while a.next_element::<Strict>()?.is_some() {}
                Ok(Strict)
            }
            fn visit_map<A: serde::de::MapAccess<'de>>(
                self,
                mut a: A,
            ) -> std::result::Result<Strict, A::Error> {
                let mut keys = BTreeSet::new();
                while let Some(k) = a.next_key::<String>()? {
                    if !keys.insert(k) {
                        return Err(serde::de::Error::custom("Duplicate schema key"));
                    }
                    a.next_value::<Strict>()?;
                }
                Ok(Strict)
            }
        }
        d.deserialize_any(V)
    }
}
pub fn parse_schema(s: &str) -> Result<Schema> {
    if s.len() > 4 * 1024 * 1024 {
        return Err("Schema size limit".into());
    }
    serde_json::from_str::<Strict>(s).map_err(|e| {
        format!(
            "Schema structure invalid near line {}, column {}",
            e.line(),
            e.column()
        )
    })?;
    let sc: Schema = serde_json::from_str(s).map_err(|e| {
        format!(
            "Invalid schema near line {}, column {}",
            e.line(),
            e.column()
        )
    })?;
    if sc.sections.len() > 1000 || sc.sections.values().map(|x| x.len()).sum::<usize>() > 10000 {
        return Err("Schema limit".into());
    }
    for (sec, keys) in &sc.sections {
        if !sec.is_empty() && !ident(sec) {
            return Err("Invalid schema section".into());
        }
        for (k, r) in keys {
            if !ident(k) {
                return Err("Invalid schema key".into());
            }
            if r.min.is_some_and(|x| !x.is_finite())
                || r.max.is_some_and(|x| !x.is_finite())
                || matches!((r.min,r.max),(Some(a),Some(b)) if a>b)
            {
                return Err("Invalid schema numeric range".into());
            }
            if (r.min.is_some() || r.max.is_some())
                && !matches!(r.kind, Kind::Integer | Kind::Number)
            {
                return Err("Numeric bounds require number/integer".into());
            }
            if r.choices.as_ref().is_some_and(|x| x.len() > 1000) {
                return Err("Choice limit".into());
            }
        }
    }
    Ok(sc)
}
fn issue(line: Option<usize>, section: &str, key: &str, code: &'static str) -> Issue {
    Issue {
        line,
        section: section.to_owned(),
        key: key.to_owned(),
        code,
    }
}
pub fn check(input: &str, sc: &Schema) -> Result<Report> {
    if input.len() > 4 * 1024 * 1024 {
        return Err("Input limit".into());
    }
    let input = input.trim_start_matches('\u{feff}');
    let mut sections = BTreeSet::new();
    let mut names = BTreeSet::new();
    let mut issues = vec![];
    let mut section = String::new();
    for (i, line) in input.lines().enumerate() {
        if i >= 100000 {
            return Err("Line limit".into());
        }
        let n = Some(i + 1);
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') || t.starts_with(';') {
            continue;
        }
        if let Some(sec) = t.strip_prefix('[').and_then(|v| v.strip_suffix(']')) {
            let sec = sec.trim();
            if !ident(sec) {
                issues.push(issue(n, "", "", "invalid-section"));
                continue;
            }
            section = sec.into();
            if !sections.insert(section.clone()) {
                issues.push(issue(n, &section, "", "duplicate-section"));
            }
            if !sc.allow_unknown && !sc.sections.contains_key(&section) {
                issues.push(issue(n, &section, "", "unknown-section"))
            }
            continue;
        }
        let Some((k, v)) = t.split_once('=') else {
            issues.push(issue(n, &section, "", "expected-key-value"));
            continue;
        };
        let (k, v) = (k.trim(), v.trim());
        if !ident(k) {
            issues.push(issue(n, &section, "", "invalid-key"));
            continue;
        }
        if !names.insert((section.clone(), k.to_owned())) {
            issues.push(issue(n, &section, k, "duplicate-key"));
            continue;
        }
        let Some(rule) = sc.sections.get(&section).and_then(|s| s.get(k)) else {
            if !sc.allow_unknown {
                issues.push(issue(n, &section, k, "unknown-key"))
            }
            continue;
        };
        let mut numeric = None;
        let valid = match rule.kind {
            Kind::String => true,
            Kind::Boolean => matches!(v, "true" | "false"),
            Kind::Integer => v.parse::<i64>().map(|n| numeric = Some(n as f64)).is_ok(),
            Kind::Number => v
                .parse::<f64>()
                .ok()
                .filter(|n| n.is_finite())
                .map(|n| numeric = Some(n))
                .is_some(),
        };
        if !valid {
            issues.push(issue(n, &section, k, "invalid-type"));
            continue;
        }
        if let Some(numeric) = numeric {
            if rule.min.is_some_and(|m| numeric < m) || rule.max.is_some_and(|m| numeric > m) {
                issues.push(issue(n, &section, k, "out-of-range"))
            }
        }
        if rule
            .choices
            .as_ref()
            .is_some_and(|c| !c.iter().any(|x| x == v))
        {
            issues.push(issue(n, &section, k, "not-in-choices"))
        }
    }
    for (sec, rules) in &sc.sections {
        for (key, rule) in rules {
            if rule.required && !names.contains(&(sec.clone(), key.clone())) {
                issues.push(issue(None, sec, key, "required-key-missing"))
            }
        }
    }
    Ok(Report {
        sections: sections.len(),
        keys: names.len(),
        valid: issues.is_empty(),
        issues,
    })
}
pub fn save(r: &Report, p: &Path) -> Result<()> {
    let bytes = serde_json::to_vec_pretty(r)?;
    let mut f = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)?;
    f.write_all(&bytes)?;
    f.sync_all()?;
    Ok(())
}
