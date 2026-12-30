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
#[derive(Debug)]
struct Operation {
    parameters: Value,
    request: Value,
    responses: Value,
    security: Value,
    other: Value,
}
#[derive(Debug)]
pub struct Spec {
    version: String,
    ops: BTreeMap<(String, String), Operation>,
    path_refs: usize,
    components: Value,
    global_security: Value,
}
fn val(v: &Value, k: &str) -> Value {
    v.get(k).cloned().unwrap_or(Value::Null)
}
pub fn parse(s: &str) -> Result<Spec> {
    if s.len() > 8 * 1024 * 1024 {
        return Err("Spec exceeds 8 MiB".into());
    }
    serde_json::from_str::<Strict>(s)
        .map_err(|e| format!("Invalid/duplicate JSON near {}:{}", e.line(), e.column()))?;
    let v: Value = serde_json::from_str(s).map_err(|_| "Invalid JSON")?;
    let version = v
        .get("openapi")
        .and_then(Value::as_str)
        .ok_or("OpenAPI 3.x JSON required")?;
    if !(version.starts_with("3.0.") || version.starts_with("3.1.")) {
        return Err("Only OpenAPI 3.0/3.1 JSON supported".into());
    }
    let paths = v
        .get("paths")
        .and_then(Value::as_object)
        .ok_or("paths object required")?;
    if paths.len() > 5000 {
        return Err("Path count limit".into());
    }
    let mut ops = BTreeMap::new();
    let mut path_refs = 0;
    for (path, item) in paths {
        if !path.starts_with('/') || path.len() > 1024 || item.as_object().is_none() {
            return Err("Invalid path item".into());
        }
        if item.get("$ref").is_some() {
            path_refs += 1
        }
        for method in [
            "get", "put", "post", "delete", "options", "head", "patch", "trace",
        ] {
            if let Some(op) = item.get(method) {
                let obj = op.as_object().ok_or("Operation object required")?;
                let mut other = obj.clone();
                for n in ["parameters", "requestBody", "responses", "security"] {
                    other.remove(n);
                }
                let parameters = serde_json::json!({"path":val(item,"parameters"),"operation":val(op,"parameters")});
                ops.insert(
                    (path.clone(), method.into()),
                    Operation {
                        parameters,
                        request: val(op, "requestBody"),
                        responses: val(op, "responses"),
                        security: val(op, "security"),
                        other: Value::Object(other),
                    },
                );
                if ops.len() > 10000 {
                    return Err("Operation count limit".into());
                }
            }
        }
    }
    Ok(Spec {
        version: version.into(),
        ops,
        path_refs,
        components: val(&v, "components"),
        global_security: val(&v, "security"),
    })
}
#[derive(Serialize, Debug)]
pub struct Change {
    pub path: String,
    pub method: String,
    pub kind: String,
    pub changed_fields: Vec<&'static str>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub old_version: String,
    pub new_version: String,
    pub old_operations: usize,
    pub new_operations: usize,
    pub added: usize,
    pub removed: usize,
    pub modified: usize,
    pub unchanged: usize,
    pub parameters_changed: usize,
    pub request_changed: usize,
    pub responses_changed: usize,
    pub security_changed: usize,
    pub other_changed: usize,
    pub components_changed: bool,
    pub global_security_changed: bool,
    pub old_path_refs: usize,
    pub new_path_refs: usize,
    pub details: Option<Vec<Change>>,
    pub note: &'static str,
}
pub fn compare(a: &Spec, b: &Spec, detail: bool) -> Report {
    let keys: BTreeSet<_> = a.ops.keys().chain(b.ops.keys()).collect();
    let (mut added, mut removed, mut modified, mut unchanged, mut p, mut q, mut r, mut s, mut o) =
        (0, 0, 0, 0, 0, 0, 0, 0, 0);
    let mut details = vec![];
    for k in keys {
        let mut fields = vec![];
        let kind = match (a.ops.get(k), b.ops.get(k)) {
            (None, Some(_)) => {
                added += 1;
                "added"
            }
            (Some(_), None) => {
                removed += 1;
                "removed"
            }
            (Some(x), Some(y)) => {
                for (name, changed, count) in [
                    ("parameters", x.parameters != y.parameters, &mut p),
                    ("requestBody", x.request != y.request, &mut q),
                    ("responses", x.responses != y.responses, &mut r),
                    ("security", x.security != y.security, &mut s),
                    ("other", x.other != y.other, &mut o),
                ] {
                    if changed {
                        *count += 1;
                        fields.push(name)
                    }
                }
                if fields.is_empty() {
                    unchanged += 1;
                    continue;
                }
                modified += 1;
                "modified"
            }
            _ => unreachable!(),
        };
        if detail {
            details.push(Change {
                path: k.0.clone(),
                method: k.1.clone(),
                kind: kind.into(),
                changed_fields: fields,
            })
        }
    }
    Report{old_version:a.version.clone(),new_version:b.version.clone(),old_operations:a.ops.len(),new_operations:b.ops.len(),added,removed,modified,unchanged,parameters_changed:p,request_changed:q,responses_changed:r,security_changed:s,other_changed:o,components_changed:a.components!=b.components,global_security_changed:a.global_security!=b.global_security,old_path_refs:a.path_refs,new_path_refs:b.path_refs,details:if detail{Some(details)}else{None},note:"Exact JSON subtree differences for literal paths/methods, not full compatibility/schema validation. Descriptions/order can change; refs not resolved, remote refs never fetched; components flagged separately."}
}
