pub mod common;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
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
fn reserved_number_key(s: &str) -> bool {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i] != b'"' {
            i += 1;
            continue;
        }
        let start = i;
        i += 1;
        while i < b.len() {
            if b[i] == b'\\' {
                i = i.saturating_add(2)
            } else if b[i] == b'"' {
                i += 1;
                break;
            } else {
                i += 1
            }
        }
        if i > b.len() {
            break;
        }
        let mut j = i;
        while j < b.len() && b[j].is_ascii_whitespace() {
            j += 1
        }
        if b.get(j) == Some(&b':')
            && i - start <= 200
            && serde_json::from_str::<String>(&s[start..i])
                .is_ok_and(|v| v == "$serde_json::private::Number")
        {
            return true;
        }
    }
    false
}
pub fn parse(s: &str) -> Result<Value> {
    if reserved_number_key(s) {
        return Err("Reserved numeric parser key unsupported".into());
    }
    if s.len() > 8 * 1024 * 1024 {
        return Err("JSON limit 8 MiB".into());
    }
    serde_json::from_str::<Strict>(s).map_err(|e| {
        format!(
            "Invalid JSON or duplicate keys near {}:{}",
            e.line(),
            e.column()
        )
    })?;
    Ok(serde_json::from_str(s).map_err(|_| "Invalid JSON")?)
}
fn typ(v: &Value) -> &'static str {
    match v {
        Value::Null => "null",
        Value::Bool(_) => "boolean",
        Value::Number(_) => "number",
        Value::String(_) => "string",
        Value::Array(_) => "array",
        Value::Object(_) => "object",
    }
}
fn bump(m: &mut BTreeMap<String, usize>, v: &str) {
    *m.entry(v.into()).or_insert(0) += 1;
}
#[derive(Serialize, Debug)]
pub struct Field {
    pub name: String,
    pub present_in_objects: usize,
    pub missing_in_objects: usize,
    pub types: BTreeMap<String, usize>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub element_types: BTreeMap<String, usize>,
    pub object_rows: usize,
    pub distinct_fields: usize,
    pub mixed_type_fields: usize,
    pub fields_missing_in_some_objects: usize,
    pub total_missing_field_occurrences: u64,
    pub fields: Option<Vec<Field>>,
    pub note: &'static str,
}
pub fn profile(v: &Value, details: bool) -> Result<Report> {
    let rows = v.as_array().ok_or("Root must be a JSON array")?;
    if rows.len() > 100000 {
        return Err("Array row limit".into());
    }
    let mut types = BTreeMap::new();
    let mut fields: BTreeMap<&str, (usize, BTreeMap<String, usize>)> = BTreeMap::new();
    let (mut objects, mut count) = (0, 0usize);
    for row in rows {
        bump(&mut types, typ(row));
        if let Some(obj) = row.as_object() {
            objects += 1;
            for (k, v) in obj {
                if k.len() > 1024 {
                    return Err("Field name length limit".into());
                }
                count += 1;
                if count > 1_000_000 {
                    return Err("Field occurrence limit".into());
                }
                let r = fields.entry(k).or_default();
                r.0 += 1;
                bump(&mut r.1, typ(v));
                if fields.len() > 10000 {
                    return Err("Field count limit".into());
                }
            }
        }
    }
    let mixed = fields.values().filter(|(_, t)| t.len() > 1).count();
    let missing = fields.values().filter(|(p, _)| *p < objects).count();
    let total_missing = fields.values().map(|(p, _)| (objects - *p) as u64).sum();
    let distinct_fields = fields.len();
    let fields = if details {
        Some(
            fields
                .into_iter()
                .map(|(k, (p, t))| Field {
                    name: k.into(),
                    present_in_objects: p,
                    missing_in_objects: objects - p,
                    types: t,
                })
                .collect(),
        )
    } else {
        None
    };
    Ok(Report{rows:rows.len(),element_types:types,object_rows:objects,distinct_fields,mixed_type_fields:mixed,fields_missing_in_some_objects:missing,total_missing_field_occurrences:total_missing,fields,note:"Shallow top-level array profile; object-field presence relative to object rows only. Null is present, nested values only classified by type. No JSON schema inference guarantee, no raw values."})
}
