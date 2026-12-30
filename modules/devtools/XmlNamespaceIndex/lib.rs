pub mod common;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
#[derive(Serialize, Debug)]
pub struct NameCount {
    pub namespace: Option<String>,
    pub local_name: String,
    pub count: usize,
}
#[derive(Serialize, Debug)]
pub struct NamespaceCount {
    pub uri: Option<String>,
    pub elements: usize,
    pub attributes: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub elements: usize,
    pub attributes: usize,
    pub max_element_depth: usize,
    pub used_namespace_uris: usize,
    pub in_scope_namespace_uris: usize,
    pub unnamespaced_elements: usize,
    pub unnamespaced_attributes: usize,
    pub distinct_element_names: usize,
    pub distinct_attribute_names: usize,
    pub namespace_counts: Option<Vec<NamespaceCount>>,
    pub element_names: Option<Vec<NameCount>>,
    pub attribute_names: Option<Vec<NameCount>>,
    pub note: &'static str,
}
pub fn index(s: &str, details: bool) -> Result<Report> {
    if s.len() > 8 * 1024 * 1024 {
        return Err("XML limit 8 MiB".into());
    }
    if s.contains("<!DOCTYPE") || s.contains("<!ENTITY") {
        return Err("DTD/entities not supported".into());
    }
    let doc = roxmltree::Document::parse_with_options(
        s,
        roxmltree::ParsingOptions {
            allow_dtd: false,
            nodes_limit: 200000,
        },
    )
    .map_err(|_| "Invalid/unsupported XML")?;
    let mut els = BTreeMap::<(Option<&str>, &str), usize>::new();
    let mut attrs = BTreeMap::<(Option<&str>, &str), usize>::new();
    let mut namespaces = BTreeMap::<Option<&str>, (usize, usize)>::new();
    let mut scoped = BTreeSet::new();
    let (mut elements, mut attributes, mut max_element_depth) = (0, 0, 0);
    let mut stack = vec![(doc.root_element(), 1usize)];
    let mut visits = 0usize;
    while let Some((n, depth)) = stack.pop() {
        if depth > 256 {
            return Err("XML element depth limit".into());
        }
        max_element_depth = max_element_depth.max(depth);
        elements += 1;
        let name = n.tag_name();
        *els.entry((name.namespace(), name.name())).or_insert(0) += 1;
        namespaces.entry(name.namespace()).or_default().0 += 1;
        for ns in n.namespaces() {
            visits += 1;
            if visits > 2_000_000 {
                return Err("Namespace visit limit".into());
            }
            scoped.insert(ns.uri());
        }
        for a in n.attributes() {
            attributes += 1;
            *attrs.entry((a.namespace(), a.name())).or_insert(0) += 1;
            namespaces.entry(a.namespace()).or_default().1 += 1;
        }
        if els.len() + attrs.len() > 20000 || scoped.len() > 10000 {
            return Err("Distinct names/namespace limit".into());
        }
        stack.extend(
            n.children()
                .filter(|n| n.is_element())
                .map(|n| (n, depth + 1)),
        );
    }
    fn list(m: &BTreeMap<(Option<&str>, &str), usize>) -> Vec<NameCount> {
        m.iter()
            .map(|((uri, name), count)| NameCount {
                namespace: uri.map(str::to_owned),
                local_name: (*name).into(),
                count: *count,
            })
            .collect()
    }
    let non = namespaces.get(&None).copied().unwrap_or_default();
    Ok(Report{elements,attributes,max_element_depth,used_namespace_uris:namespaces.keys().filter(|x|x.is_some()).count(),in_scope_namespace_uris:scoped.len(),unnamespaced_elements:non.0,unnamespaced_attributes:non.1,distinct_element_names:els.len(),distinct_attribute_names:attrs.len(),namespace_counts:if details{Some(namespaces.iter().map(|(uri,(e,a))|NamespaceCount{uri:uri.map(str::to_owned),elements:*e,attributes:*a}).collect())}else{None},element_names:if details{Some(list(&els))}else{None},attribute_names:if details{Some(list(&attrs))}else{None},note:"Namespace-aware expanded names of parsed elements/attributes, in-scope URI union includes built-in XML namespace. No validation, entity resolution, URI fetch, element text or attribute values."})
}
