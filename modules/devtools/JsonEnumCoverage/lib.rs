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
use std::collections::BTreeMap;
#[derive(Clone, Debug, Eq, PartialEq, Ord, PartialOrd)]
enum Scalar {
    Null,
    Bool(bool),
    String(String),
    Number(bool, String, i64),
}
fn number(s: &str) -> Result<Scalar> {
    if s.len() > 4096 {
        return Err("Numeric literal limit".into());
    }
    let (negative, s) = if let Some(s) = s.strip_prefix('-') {
        (true, s)
    } else {
        (false, s)
    };
    let (m, e) = if let Some((m, e)) = s.split_once(['e', 'E']) {
        (m, e.parse::<i64>().map_err(|_| "Exponent limit")?)
    } else {
        (s, 0)
    };
    if e.unsigned_abs() > 1_000_000 {
        return Err("Exponent limit".into());
    }
    let frac = m.split_once('.').map(|(_, f)| f.len()).unwrap_or(0);
    let digits: String = m.chars().filter(|c| *c != '.').collect();
    let lead = digits.trim_start_matches('0');
    if lead.is_empty() {
        return Ok(Scalar::Number(false, "0".into(), 0));
    }
    let tail = lead.trim_end_matches('0');
    let exp = e - frac as i64 + (lead.len() - tail.len()) as i64;
    Ok(Scalar::Number(negative, tail.into(), exp))
}
fn scalar(v: &Value) -> Result<Option<Scalar>> {
    Ok(match v {
        Value::Null => Some(Scalar::Null),
        Value::Bool(b) => Some(Scalar::Bool(*b)),
        Value::String(s) => {
            if s.len() > 64 * 1024 {
                return Err("Scalar string limit".into());
            }
            Some(Scalar::String(s.clone()))
        }
        Value::Number(n) => Some(number(&n.to_string())?),
        _ => None,
    })
}
#[derive(Serialize, Debug)]
pub struct Entry {
    pub enum_index: usize,
    pub count: usize,
    pub value: Option<Value>,
    pub value_included: bool,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub rows: usize,
    pub enum_count: usize,
    pub used_enum_count: usize,
    pub unused_enum_count: usize,
    pub matching_rows: usize,
    pub nonmatching_scalar_rows: usize,
    pub nonscalar_rows: usize,
    pub entries: Vec<Entry>,
    pub note: &'static str,
}
pub fn cover(enum_doc: &Value, data: &Value, include: bool) -> Result<Report> {
    let v = if let Some(o) = enum_doc.as_object() {
        if o.len() != 1 || !o.contains_key("enum") {
            return Err("Use a scalar enum array or object with only enum keyword".into());
        }
        o["enum"].as_array().ok_or("enum array required")?
    } else {
        enum_doc.as_array().ok_or("Enum array required")?
    };
    if v.is_empty() || v.len() > 10000 {
        return Err("Enum count 1–10000".into());
    }
    let rows = data.as_array().ok_or("Data root must be array")?;
    if rows.len() > 100000 {
        return Err("Data row limit".into());
    }
    let mut map = BTreeMap::new();
    for (i, x) in v.iter().enumerate() {
        let key = scalar(x)?.ok_or("Only scalar enum members supported")?;
        if map.insert(key, i).is_some() {
            return Err("Duplicate equivalent enum member".into());
        }
    }
    let mut counts = vec![0usize; v.len()];
    let (mut matching_rows, mut nonmatching_scalar_rows, mut nonscalar_rows) = (0, 0, 0);
    for x in rows {
        if let Some(k) = scalar(x)? {
            if let Some(i) = map.get(&k) {
                counts[*i] += 1;
                matching_rows += 1
            } else {
                nonmatching_scalar_rows += 1
            }
        } else {
            nonscalar_rows += 1
        }
    }
    let used = counts.iter().filter(|&&n| n > 0).count();
    Ok(Report{rows:rows.len(),enum_count:v.len(),used_enum_count:used,unused_enum_count:v.len()-used,matching_rows,nonmatching_scalar_rows,nonscalar_rows,entries:counts.into_iter().enumerate().map(|(i,count)|Entry{enum_index:i,count,value:if include{Some(v[i].clone())}else{None},value_included:include}).collect(),note:"Scalar enum occurrence evidence only, not full JSON Schema validation or coverage guarantee. Numeric literals normalized mathematically within limits; nested values count separately. Values opt-in only."})
}
