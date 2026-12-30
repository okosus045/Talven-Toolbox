use markdowncodefenceaudit::*;
#[test]
fn boundaries() {
    let r = check("````rust\nprivate code\n```\n~~~\n````\n~~~python\nabc\n").unwrap();
    assert_eq!((r.fences, r.closed, r.unclosed), (2, 1, 1));
    assert_eq!(r.blocks[0].close_line, Some(5));
    assert_eq!(r.blocks[0].code_lines, 3);
    assert_eq!(r.language_counts["rust"], 1);
    assert!(!serde_json::to_string(&r).unwrap().contains("private code"))
}
#[test]
fn subset() {
    assert_eq!(check("    ```\nplain").unwrap().fences, 0);
    assert_eq!(check("```bad`info\n").unwrap().fences, 0);
    assert_eq!(
        check("~~~\n~~~ extra\n~~~\n").unwrap().blocks[0].code_lines,
        1
    )
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.md");
    let o = d.path().join("r.json");
    std::fs::write(&p, "```js\nprivate-code\n```\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_markdowncodefenceaudit"))
            .arg(&p)
            .arg("--output")
            .arg(&o)
            .output()
            .unwrap()
    };
    assert!(run().status.success());
    assert!(!run().status.success());
    assert!(!std::fs::read_to_string(o).unwrap().contains("private-code"));
}
