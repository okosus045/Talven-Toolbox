use maketargetindex::*;
#[test]
fn literal() {
    let r=index(".PHONY: all\nall: build test\n\t@echo secret command\nbuild: main.o\ntest: build\nCFLAGS=-O2\n${DYNAMIC}: x\n").unwrap();
    assert_eq!(r.targets.len(), 3);
    assert_eq!(r.skipped_recipe_lines, 1);
    assert!(r.targets[0].declared_phony);
    assert_eq!(r.unresolved_target_names, vec!["main.o"]);
    assert!(!serde_json::to_string(&r)
        .unwrap()
        .contains("secret command"));
}
#[test]
fn unsupported() {
    let r = index("define x\nfoo: bar\nendef\na: b \\\n c\n%.o: %.c\n").unwrap();
    assert!(r.targets.is_empty());
    assert!(r.unsupported_lines >= 5)
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("Makefile");
    let o = d.path().join("r.json");
    std::fs::write(&p, "all: x\n\tprivate-command\n").unwrap();
    let run = || {
        std::process::Command::new(env!("CARGO_BIN_EXE_maketargetindex"))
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
        .contains("private-command"))
}
#[test]
fn recipe_continuation_skip() {
    let r = index("all:\n\techo \\\nprivate: token\nreal: dep\n").unwrap();
    assert_eq!(r.targets.len(), 2);
    assert!(!serde_json::to_string(&r).unwrap().contains("private"));
    assert!(index(".RECIPEPREFIX = >\n").is_err())
}
