use xmlnamespaceindex::*;
const S: &str = r#"<r xmlns="urn:one" xmlns:x="urn:two"><x:item a="secret" x:b="value">private body</x:item><item/></r>"#;
#[test]
fn inventory() {
    let r = index(S, true).unwrap();
    assert_eq!(
        (
            r.elements,
            r.attributes,
            r.max_element_depth,
            r.used_namespace_uris
        ),
        (3, 2, 2, 2)
    );
    assert_eq!(r.unnamespaced_attributes, 1);
    assert_eq!(r.distinct_element_names, 3);
    let s = serde_json::to_string(&r).unwrap();
    assert!(!s.contains("private body"));
    assert!(!s.contains("secret"));
    assert!(index(S, false).unwrap().element_names.is_none())
}
#[test]
fn no_dtd() {
    assert!(index(
        r#"<!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>"#,
        true
    )
    .is_err());
    assert!(index("<r><x::a/></r>", false).is_err())
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.xml");
    let o = d.path().join("r.json");
    std::fs::write(&p, S).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_xmlnamespaceindex"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("urn:one"))
}
