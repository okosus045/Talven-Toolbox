pub mod common;
use serde::Deserialize;
use serde_json::{json, Value};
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
pub fn analyze(s: &str, option: &str) -> Result<Value> {
    let threshold: usize = if option.is_empty() {
        8
    } else {
        option.parse()?
    };
    if threshold > 100 {
        return Err("Threshold must be 0..100".into());
    }
    let v = parse(s)?;
    let mut stack = vec![(&v, 0usize, String::from("$"))];
    let (mut nodes, mut deepest, mut over) = (0usize, 0usize, 0usize);
    let mut paths = Vec::new();
    while let Some((v, d, p)) = stack.pop() {
        nodes += 1;
        if nodes > 200000 {
            return Err("Node count limit".into());
        }
        deepest = deepest.max(d);
        if d > threshold {
            over += 1;
            if d == threshold + 1 && paths.len() < 1000 {
                paths.push(p.clone())
            }
        }
        match v {
            Value::Array(a) => {
                for (i, x) in a.iter().enumerate().rev() {
                    stack.push((x, d + 1, format!("{p}/a{i}")))
                }
            }
            Value::Object(o) => {
                for (i, (_, x)) in o.iter().enumerate().rev() {
                    stack.push((x, d + 1, format!("{p}/o{i}")))
                }
            }
            _ => {}
        }
        if stack.len() > 200000 {
            return Err("Node count limit".into());
        }
    }
    Ok(
        json!({"nodes":nodes,"max_depth":deepest,"threshold":threshold,"nodes_above_threshold":over,"first_crossing_paths":paths,"paths_shown_limit":1000,"note":"Root depth 0; aN array index, oN zero-based object member sorted by key; no keys or values. Parser nesting limit applies."}),
    )
}
