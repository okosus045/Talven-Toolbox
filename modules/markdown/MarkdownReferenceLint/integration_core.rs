use markdownreferencelint::*;
#[test]
fn refs() {
    let s="[label][A] [b][] [other][missing]\n[a]: https://private-token.example\n[A]: other\n[b]: /b\n[unused]: /u\n```\n[x][ignored]\n```";
    let r = check(s).unwrap();
    assert_eq!(r.definitions, 4);
    assert_eq!(r.explicit_references, 3);
    assert_eq!(r.missing["missing"], vec![1]);
    assert_eq!(r.duplicate_definitions["a"], vec![2, 3]);
    assert!(r.unused.contains_key("unused"));
    assert!(!serde_json::to_string(&r).unwrap().contains("private-token"))
}
#[test]
fn subset() {
    let r = check("[label](https://example.test) `[x][y]` \\[z][a]\n[^n]: footnote\n[n]: /n\n[n]")
        .unwrap();
    assert_eq!(r.explicit_references, 0);
    assert!(r.unused.contains_key("n"));
    assert_eq!(r.definitions, 1)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.md");
    let o = d.path().join("r.json");
    std::fs::write(&p, "[x][id]\n[id]: https://private-url.example").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdownreferencelint"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-url"))
}
