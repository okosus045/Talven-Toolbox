pub mod common;
use serde::Deserialize;
use serde_json::{Map, Number, Value};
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
#[derive(Debug)]
enum Plan {
    Object(Vec<(String, Plan)>),
    Array(usize, Box<Plan>),
    String(usize),
    Integer(i64),
    Number(f64),
    Boolean,
    Null,
}
fn bound(v: Option<&Value>, max: u64) -> Result<Option<u64>> {
    match v {
        None => Ok(None),
        Some(v) => Ok(Some(
            v.as_u64()
                .filter(|n| *n <= max)
                .ok_or("Unsupported or oversized nonnegative bound")?,
        )),
    }
}
fn num(v: Option<&Value>) -> Result<Option<f64>> {
    match v {
        None => Ok(None),
        Some(v) => Ok(Some(
            v.as_i64()
                .filter(|x| (-1_000_000_000..=1_000_000_000).contains(x))
                .ok_or("Only exact integer numeric bounds within ±1e9 supported")?
                as f64,
        )),
    }
}
fn plan(v: &Value, depth: usize, n: &mut usize) -> Result<Plan> {
    *n += 1;
    if depth > 16 || *n > 10000 {
        return Err("Schema complexity limit".into());
    }
    let o = v
        .as_object()
        .ok_or("Schema object required (boolean schemas unsupported)")?;
    let typ = o
        .get("type")
        .and_then(Value::as_str)
        .ok_or("Single explicit type required")?;
    let allowed: &[&str] = match typ {
        "object" => &["properties", "required", "additionalProperties"],
        "array" => &["items", "minItems", "maxItems"],
        "string" => &["minLength", "maxLength"],
        "integer" | "number" => &["minimum", "maximum"],
        "boolean" | "null" => &[],
        _ => return Err("Unsupported type".into()),
    };
    for (k, v) in o {
        if matches!(k.as_str(), "type") {
            continue;
        }
        if matches!(k.as_str(), "title" | "description") {
            if !v.is_string() {
                return Err("Annotation must be string".into());
            }
            continue;
        }
        if k == "$schema" {
            if !matches!(
                v.as_str(),
                Some(
                    "https://json-schema.org/draft/2020-12/schema"
                        | "http://json-schema.org/draft-07/schema#"
                )
            ) {
                return Err("Unsupported schema declaration".into());
            }
            continue;
        }
        if !allowed.contains(&k.as_str()) {
            return Err("Unsupported schema keyword for the selected type".into());
        }
    }
    Ok(match typ {
        "object" => {
            if o.get("additionalProperties")
                .is_some_and(|v| !v.is_boolean())
            {
                return Err("additionalProperties must be boolean".into());
            }
            let empty = Map::new();
            let props = o
                .get("properties")
                .map(|v| v.as_object().ok_or("properties must be object"))
                .transpose()?
                .unwrap_or(&empty);
            let mut planned = BTreeMap::new();
            for (k, v) in props {
                if k.len() > 256 {
                    return Err("Property name limit".into());
                }
                planned.insert(k.clone(), plan(v, depth + 1, n)?);
            }
            let mut req = BTreeSet::new();
            if let Some(r) = o.get("required") {
                for x in r.as_array().ok_or("required must be array")? {
                    let k = x.as_str().ok_or("required names must be strings")?;
                    if !req.insert(k) {
                        return Err("Duplicate required name".into());
                    }
                }
            }
            let mut out = vec![];
            for k in req {
                out.push((
                    k.into(),
                    planned
                        .remove(k)
                        .ok_or("Required property must have a supported schema")?,
                ))
            }
            Plan::Object(out)
        }
        "array" => {
            let min = bound(o.get("minItems"), 100)?.unwrap_or(0);
            let max = bound(o.get("maxItems"), 100)?.unwrap_or(100);
            if min > max {
                return Err("Unsatisfiable array bounds".into());
            }
            let p = match o.get("items") {
                Some(v) => plan(v, depth + 1, n)?,
                None if min == 0 => Plan::Null,
                None => return Err("items schema required for nonempty generated array".into()),
            };
            Plan::Array(min as usize, Box::new(p))
        }
        "string" => {
            let min = bound(o.get("minLength"), 4096)?.unwrap_or(0);
            let max = bound(o.get("maxLength"), 4096)?.unwrap_or(4096);
            if min > max {
                return Err("Unsatisfiable string bounds".into());
            }
            Plan::String(min as usize)
        }
        "integer" | "number" => {
            let low = num(o.get("minimum"))?.unwrap_or(-1e9);
            let high = num(o.get("maximum"))?.unwrap_or(1e9);
            if low > high {
                return Err("Unsatisfiable numeric bounds".into());
            }
            if typ == "integer" {
                let (a, b) = (low.ceil(), high.floor());
                if a > b {
                    return Err("Unsatisfiable integer bounds".into());
                }
                Plan::Integer(0f64.clamp(a, b) as i64)
            } else {
                Plan::Number(0f64.clamp(low, high))
            }
        }
        "boolean" => Plan::Boolean,
        "null" => Plan::Null,
        _ => unreachable!(),
    })
}
fn materialize(p: &Plan, n: &mut usize, bytes: &mut usize) -> Result<Value> {
    *n += 1;
    if *n > 10000 {
        return Err("Generated instance node limit".into());
    }
    let v = match p {
        Plan::Object(v) => {
            let mut o = Map::new();
            for (k, p) in v {
                *bytes = bytes.saturating_add(k.len());
                o.insert(k.clone(), materialize(p, n, bytes)?);
            }
            Value::Object(o)
        }
        Plan::Array(nitems, p) => {
            let mut a = vec![];
            for _ in 0..*nitems {
                a.push(materialize(p, n, bytes)?)
            }
            Value::Array(a)
        }
        Plan::String(n) => {
            *bytes = bytes.saturating_add(*n);
            if *bytes > 1024 * 1024 {
                return Err("Generated instance size limit".into());
            }
            Value::String("x".repeat(*n))
        }
        Plan::Integer(n) => Value::Number(Number::from(*n)),
        Plan::Number(n) => Value::Number(Number::from_f64(*n).ok_or("Invalid number")?),
        Plan::Boolean => Value::Bool(false),
        Plan::Null => Value::Null,
    };
    if *bytes > 1024 * 1024 {
        return Err("Generated instance size limit".into());
    }
    Ok(v)
}
pub fn generate(s: &str) -> Result<Value> {
    if s.len() > 2 * 1024 * 1024 {
        return Err("Schema file limit".into());
    }
    serde_json::from_str::<Strict>(s).map_err(|_| "Invalid JSON or duplicate keys")?;
    let v: Value = serde_json::from_str(s).map_err(|_| "Invalid JSON")?;
    let p = plan(&v, 0, &mut 0)?;
    let v = materialize(&p, &mut 0, &mut 0)?;
    if serde_json::to_vec_pretty(&v)?.len() > 2 * 1024 * 1024 {
        return Err("Generated instance output limit".into());
    }
    Ok(v)
}
pub const EXAMPLE: &str = r#"{"type":"object","properties":{"name":{"type":"string","minLength":3},"quantity":{"type":"integer","minimum":1},"active":{"type":"boolean"}},"required":["name","quantity","active"],"additionalProperties":false}"#;
