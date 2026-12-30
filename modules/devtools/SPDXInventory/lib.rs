use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{Read, Write},
    path::Path,
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Deserialize)]
struct Document {
    #[serde(rename = "spdxVersion")]
    version: String,
    #[serde(rename = "SPDXID")]
    id: String,
    #[serde(default)]
    packages: Vec<Package>,
    #[serde(default)]
    files: Vec<Element>,
    #[serde(default)]
    relationships: Vec<Relationship>,
    #[serde(default, rename = "hasExtractedLicensingInfos")]
    extracted: Vec<serde_json::Value>,
    #[serde(default, rename = "externalDocumentRefs")]
    external: Vec<serde_json::Value>,
}
#[derive(Deserialize)]
struct Element {
    #[serde(rename = "SPDXID")]
    id: String,
}
#[derive(Deserialize)]
struct Package {
    #[serde(rename = "SPDXID")]
    id: String,
    name: String,
    #[serde(rename = "versionInfo")]
    version: Option<String>,
    #[serde(rename = "licenseDeclared")]
    declared: Option<String>,
    #[serde(rename = "licenseConcluded")]
    concluded: Option<String>,
}
#[derive(Deserialize)]
struct Relationship {
    #[serde(rename = "spdxElementId")]
    from: String,
    #[serde(rename = "relatedSpdxElement")]
    to: String,
    #[serde(rename = "relationshipType")]
    kind: String,
}
#[derive(Serialize, Clone, Debug)]
pub struct PackageView {
    pub id: String,
    pub name: String,
    pub version: Option<String>,
    pub declared: String,
    pub concluded: String,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub version: String,
    pub package_count: usize,
    pub file_count: usize,
    pub relationship_count: usize,
    pub extracted_license_count: usize,
    pub external_document_count: usize,
    pub duplicate_ids: usize,
    pub invalid_ids: usize,
    pub unresolved_local_reference_count: usize,
    pub external_or_special_reference_count: usize,
    pub declared_status: BTreeMap<String, usize>,
    pub concluded_status: BTreeMap<String, usize>,
    pub relationship_types: BTreeMap<String, usize>,
    pub packages: Option<Vec<PackageView>>,
    pub note: &'static str,
}
fn id(s: &str) -> bool {
    s.strip_prefix("SPDXRef-").is_some_and(|s| {
        !s.is_empty()
            && s.len() <= 256
            && s.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'.')
    })
}
fn clean(s: &str) -> String {
    s.chars()
        .take(512)
        .map(|c| if c.is_control() { '�' } else { c })
        .collect()
}
fn status(v: &Option<String>) -> &'static str {
    match v.as_deref() {
        None | Some("") => "missing",
        Some("NOASSERTION") => "NOASSERTION",
        Some("NONE") => "NONE",
        _ => "expression-present",
    }
}
fn bump(m: &mut BTreeMap<String, usize>, s: impl Into<String>) {
    *m.entry(s.into()).or_insert(0) += 1;
}
pub fn read(p: &Path) -> Result<String> {
    let m = fs::symlink_metadata(p)?;
    if m.file_type().is_symlink() || !m.is_file() || m.len() > 16 * 1024 * 1024 {
        return Err("Select a regular local JSON file up to 16 MiB".into());
    }
    let mut b = vec![];
    fs::File::open(p)?
        .take(16 * 1024 * 1024 + 1)
        .read_to_end(&mut b)?;
    if b.len() > 16 * 1024 * 1024 {
        return Err("File size limit".into());
    }
    Ok(String::from_utf8(b)?)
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
pub fn summarize(s: &str, include: bool) -> Result<Report> {
    if s.len() > 16 * 1024 * 1024 {
        return Err("Input limit".into());
    }
    serde_json::from_str::<Strict>(s)
        .map_err(|e| format!("Invalid or duplicate JSON near {}:{}", e.line(), e.column()))?;
    let d: Document = serde_json::from_str(s).map_err(|e| {
        format!(
            "Unsupported SPDX JSON structure near {}:{}",
            e.line(),
            e.column()
        )
    })?;
    if !matches!(d.version.as_str(), "SPDX-2.2" | "SPDX-2.3") {
        return Err("Only SPDX 2.2/2.3 JSON documents supported".into());
    }
    if d.packages.len() > 10000 || d.files.len() > 100000 || d.relationships.len() > 100000 {
        return Err("Manifest element limit".into());
    }
    let mut ids = BTreeSet::new();
    let (mut duplicate_ids, mut invalid_ids) = (0, 0);
    for s in std::iter::once(&d.id)
        .chain(d.packages.iter().map(|p| &p.id))
        .chain(d.files.iter().map(|p| &p.id))
    {
        if !id(s) {
            invalid_ids += 1
        }
        if !ids.insert(s) {
            duplicate_ids += 1
        }
    }
    let (mut unresolved, mut external) = (0, 0);
    let (mut declared_status, mut concluded_status, mut relationship_types) =
        (BTreeMap::new(), BTreeMap::new(), BTreeMap::new());
    for p in &d.packages {
        bump(&mut declared_status, status(&p.declared));
        bump(&mut concluded_status, status(&p.concluded))
    }
    for rel in &d.relationships {
        bump(
            &mut relationship_types,
            if rel.kind.len() <= 64
                && rel
                    .kind
                    .bytes()
                    .all(|b| b.is_ascii_uppercase() || b == b'_')
            {
                rel.kind.clone()
            } else {
                "invalid-type".into()
            },
        );
        for target in [&rel.from, &rel.to] {
            if target.starts_with("DocumentRef-")
                || matches!(target.as_str(), "NONE" | "NOASSERTION")
            {
                external += 1
            } else if !ids.contains(target) {
                unresolved += 1
            }
        }
    }
    let packages = if include {
        Some(
            d.packages
                .iter()
                .map(|p| PackageView {
                    id: clean(&p.id),
                    name: clean(&p.name),
                    version: p.version.as_ref().map(|s| clean(s)),
                    declared: clean(p.declared.as_deref().unwrap_or("<missing>")),
                    concluded: clean(p.concluded.as_deref().unwrap_or("<missing>")),
                })
                .collect(),
        )
    } else {
        None
    };
    Ok(Report{version:d.version,package_count:d.packages.len(),file_count:d.files.len(),relationship_count:d.relationships.len(),extracted_license_count:d.extracted.len(),external_document_count:d.external.len(),duplicate_ids,invalid_ids,unresolved_local_reference_count:unresolved,external_or_special_reference_count:external,declared_status,concluded_status,relationship_types,packages,note:"Inventory only: no license expression validation, legal advice, vulnerability scan, remote lookup or full SPDX schema validation."})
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
