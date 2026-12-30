pub mod common;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeSet;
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
pub fn tokens(pointer: &str) -> Result<Vec<String>> {
    if pointer.len() > 4096 {
        return Err("Pointer length limit".into());
    }
    if pointer.is_empty() {
        return Ok(vec![]);
    }
    let s = pointer
        .strip_prefix('/')
        .ok_or("Pointer must be empty or begin with /")?;
    let mut v = vec![];
    for part in s.split('/') {
        let mut out = String::new();
        let mut chars = part.chars();
        while let Some(c) = chars.next() {
            if c == '~' {
                match chars.next() {
                    Some('0') => out.push('~'),
                    Some('1') => out.push('/'),
                    _ => return Err("Invalid ~ escape".into()),
                }
            } else {
                out.push(c)
            }
        }
        v.push(out);
        if v.len() > 128 {
            return Err("Pointer depth limit".into());
        }
    }
    Ok(v)
}
pub fn select<'a>(v: &'a Value, p: &str) -> Result<Option<&'a Value>> {
    let mut curr = v;
    for t in tokens(p)? {
        match curr {
            Value::Object(m) => {
                let Some(v) = m.get(&t) else { return Ok(None) };
                curr = v
            }
            Value::Array(a) => {
                if t.is_empty()
                    || !t.bytes().all(|b| b.is_ascii_digit())
                    || (t.len() > 1 && t.starts_with('0'))
                {
                    return Err("Array index must be decimal, no leading zero".into());
                }
                let i = t.parse::<usize>().map_err(|_| "Array index out of range")?;
                let Some(v) = a.get(i) else { return Ok(None) };
                curr = v
            }
            _ => return Ok(None),
        }
    }
    Ok(Some(curr))
}
#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Expected {
    pub pointer: String,
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default = "required_default")]
    pub required: bool,
}
fn required_default() -> bool {
    true
}
#[derive(Serialize, Debug)]
pub struct Check {
    pub pointer: String,
    pub expected: String,
    pub actual: Option<&'static str>,
    pub status: &'static str,
}
#[derive(Serialize, Debug)]
pub struct ShapeReport {
    pub checks: Vec<Check>,
    pub matched: usize,
    pub optional_missing: usize,
    pub required_missing: usize,
    pub mismatched: usize,
    pub invalid_pointer_against_document: usize,
    pub valid: bool,
    pub note: &'static str,
}
fn typeof_value(v: &Value) -> &'static str {
    match v {
        Value::Null => "null",
        Value::Bool(_) => "boolean",
        Value::String(_) => "string",
        Value::Number(_) => "number",
        Value::Array(_) => "array",
        Value::Object(_) => "object",
    }
}
pub fn parse_expect(s: &str) -> Result<Vec<Expected>> {
    if s.len() > 1024 * 1024 {
        return Err("Expectation limit".into());
    }
    let v: Vec<Expected> = serde_json::from_value(parse(s)?)
        .map_err(|_| "Expected JSON array of pointer/type/required objects")?;
    if v.is_empty() || v.len() > 1000 {
        return Err("Choose 1–1000 expected fields".into());
    }
    let mut seen = BTreeSet::new();
    for e in &v {
        tokens(&e.pointer)?;
        if !seen.insert(e.pointer.clone()) {
            return Err("Duplicate expected pointer".into());
        }
        if !matches!(
            e.kind.as_str(),
            "object" | "array" | "string" | "number" | "boolean" | "null"
        ) {
            return Err("Unsupported expected type".into());
        }
    }
    Ok(v)
}
pub fn check(v: &Value, ex: &[Expected]) -> Result<ShapeReport> {
    if ex.is_empty() || ex.len() > 1000 {
        return Err("Expectation count limit".into());
    }
    let (
        mut matched,
        mut optional_missing,
        mut required_missing,
        mut mismatched,
        mut invalid_pointer_against_document,
    ) = (0, 0, 0, 0, 0);
    let mut checks = vec![];
    for e in ex {
        let (actual, status) = match select(v, &e.pointer) {
            Ok(Some(v)) => {
                let t = typeof_value(v);
                if t == e.kind {
                    matched += 1;
                    (Some(t), "match")
                } else {
                    mismatched += 1;
                    (Some(t), "type-mismatch")
                }
            }
            Ok(None) if e.required => {
                required_missing += 1;
                (None, "required-missing")
            }
            Ok(None) => {
                optional_missing += 1;
                (None, "optional-missing")
            }
            Err(_) => {
                invalid_pointer_against_document += 1;
                (None, "array-index-invalid")
            }
        };
        checks.push(Check {
            pointer: e.pointer.clone(),
            expected: e.kind.clone(),
            actual,
            status,
        });
    }
    Ok(ShapeReport{checks,matched,optional_missing,required_missing,mismatched,invalid_pointer_against_document,valid:required_missing+mismatched+invalid_pointer_against_document==0,note:"Offline pre-entered JSON shape checks only. No HTTP requests, response status/headers, full schema validation or raw values."})
}
