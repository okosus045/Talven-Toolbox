use spdxinventory::*;
const DOC: &str = r#"{"spdxVersion":"SPDX-2.3","SPDXID":"SPDXRef-DOCUMENT","creationInfo":{"creators":["Person: private-name"]},"packages":[{"SPDXID":"SPDXRef-abc","name":"private-package","versionInfo":"1","licenseDeclared":"MIT","licenseConcluded":"NOASSERTION"}],"files":[{"SPDXID":"SPDXRef-file"}],"relationships":[{"spdxElementId":"SPDXRef-abc","relatedSpdxElement":"SPDXRef-missing","relationshipType":"DEPENDS_ON"}]}"#;
#[test]
fn aggregate() {
    let r = summarize(DOC, false).unwrap();
    assert_eq!(r.package_count, 1);
    assert_eq!(r.file_count, 1);
    assert_eq!(r.unresolved_local_reference_count, 1);
    assert_eq!(r.declared_status["expression-present"], 1);
    let j = serde_json::to_string(&r).unwrap();
    assert!(!j.contains("private-package"));
    assert!(!j.contains("private-name"));
    assert!(summarize(DOC, true).unwrap().packages.unwrap()[0]
        .name
        .contains("private-package"))
}
#[test]
fn bad() {
    assert!(summarize(
        r#"{"spdxVersion":"SPDX-3.0","SPDXID":"SPDXRef-DOCUMENT"}"#,
        false
    )
    .is_err());
    assert!(summarize(
        r#"{"spdxVersion":"SPDX-2.3","spdxVersion":"SPDX-2.2","SPDXID":"SPDXRef-DOCUMENT"}"#,
        false
    )
    .is_err());
}
#[test]
fn duplicate() {
    let r=summarize(r#"{"spdxVersion":"SPDX-2.3","SPDXID":"SPDXRef-DOCUMENT","files":[{"SPDXID":"SPDXRef-DOCUMENT"},{"SPDXID":"bad"}]}"#,false).unwrap();
    assert_eq!(r.duplicate_ids, 1);
    assert_eq!(r.invalid_ids, 1)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("manifest.json");
    let o = d.path().join("report.json");
    std::fs::write(&p, DOC).unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_spdxinventory"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o)
        .unwrap()
        .contains("private-package"));
}
