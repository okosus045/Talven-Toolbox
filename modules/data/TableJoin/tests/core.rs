use std::fs;
use tablejoin::*;
struct Pair {
    _d: tempfile::TempDir,
    l: std::path::PathBuf,
    r: std::path::PathBuf,
}
impl Pair {
    fn new(a: &str, b: &str) -> Self {
        let d = tempfile::tempdir().unwrap();
        let l = d.path().join("l.csv");
        let r = d.path().join("r.csv");
        fs::write(&l, a).unwrap();
        fs::write(&r, b).unwrap();
        Self { _d: d, l, r }
    }
    fn tables(&self) -> (Table, Table) {
        (
            load(&self.l, "comma", "auto").unwrap(),
            load(&self.r, "comma", "auto").unwrap(),
        )
    }
}
fn k(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}
fn join(p: &Pair, mode: &str) -> Plan {
    let (l, r) = p.tables();
    plan(l, r, &k(&["id"]), None, mode).unwrap()
}
#[test]
fn inner() {
    let p = Pair::new("id,name\n1,A\n2,B\n", "id,value\n2,22\n3,33\n");
    let j = join(&p, "inner");
    assert_eq!(
        (
            j.report.matched_rows,
            j.report.left_unmatched,
            j.report.right_unmatched,
            j.report.output_rows
        ),
        (1, 1, 1, 1)
    );
    assert_eq!(rows(&j).collect::<Vec<_>>(), [["2", "B", "22"]]);
}
#[test]
fn left() {
    let p = Pair::new("id,name\n1,A\n2,B\n", "id,value\n2,22\n3,33\n");
    assert_eq!(
        rows(&join(&p, "left")).collect::<Vec<_>>(),
        [["1", "A", ""], ["2", "B", "22"]]
    );
}
#[test]
fn composite() {
    let p = Pair::new("id,grp,v\n1,a,A\n1,b,B\n", "group,key,w\na,1,X\nb,1,Y\n");
    let (l, r) = p.tables();
    let j = plan(
        l,
        r,
        &k(&["id", "grp"]),
        Some(&k(&["key", "group"])),
        "inner",
    )
    .unwrap();
    assert_eq!(
        rows(&j).collect::<Vec<_>>(),
        [["1", "a", "A", "X"], ["1", "b", "B", "Y"]]
    );
}
#[test]
fn duplicate_left() {
    let p = Pair::new("id,v\nSECRET,a\nSECRET,b\n", "id,w\nSECRET,x\n");
    let (l, r) = p.tables();
    let e = plan(l, r, &k(&["id"]), None, "inner").unwrap_err();
    assert!(e.contains("duplicate key at logical record 3"));
    assert!(!e.contains("SECRET"));
}
#[test]
fn duplicate_right() {
    let p = Pair::new("id,v\n1,a\n", "id,w\n1,x\n1,y\n");
    let (l, r) = p.tables();
    assert!(plan(l, r, &k(&["id"]), None, "inner")
        .unwrap_err()
        .contains("Right: duplicate"));
}
#[test]
fn blank() {
    let p = Pair::new("id,v\n ,a\n", "id,w\n1,x\n");
    let (l, r) = p.tables();
    assert!(plan(l, r, &k(&["id"]), None, "inner")
        .unwrap_err()
        .contains("blank key"));
}
#[test]
fn collision() {
    let p = Pair::new("id,v,right.v\n1,a,b\n", "id,v,right.v\n1,x,y\n");
    let j = join(&p, "inner");
    assert_eq!(j.report.header_collisions_renamed, 2);
    assert_eq!(
        j.headers
            .iter()
            .collect::<std::collections::HashSet<_>>()
            .len(),
        5
    );
}
#[test]
fn escaped_collision() {
    let p = Pair::new("id,=x,'=x\n1,a,b\n", "id,w\n1,x\n");
    let j = join(&p, "inner");
    assert_eq!(j.report.header_collisions_renamed, 1);
    assert_eq!(
        j.headers
            .iter()
            .collect::<std::collections::HashSet<_>>()
            .len(),
        4
    );
}
#[test]
fn formula() {
    let p = Pair::new("id,v\n1,=SUM(A1)\n", "id,w\n1,\"  @x\"\n");
    assert_eq!(
        rows(&join(&p, "inner")).collect::<Vec<_>>(),
        [["1", "'=SUM(A1)", "'  @x"]]
    );
}
#[test]
fn multiline() {
    let p = Pair::new("id,v\n1,\"a\nb\"\n", "id,w\n1,x\n");
    let j = join(&p, "inner");
    let out = p._d.path().join("out.csv");
    export(&j, &out).unwrap();
    assert_eq!(
        load(&out, "comma", "auto").unwrap().rows[0],
        ["1", "a\nb", "x"]
    );
    assert!(export(&j, &out).is_err());
}
#[test]
fn ambiguity() {
    let p=Pair::new("name;label,secret\nalice,\"PRIVATE_ONE;part1\nPRIVATE_TWO;part2\"\nbob,\"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4\"\n","");
    assert!(load(&p.l, "auto", "auto")
        .unwrap_err()
        .contains("Ambiguous"));
}
#[test]
fn bad_header() {
    let p = Pair::new("id,id\n1,2\n", "");
    assert!(load(&p.l, "comma", "auto").is_err());
}
#[test]
fn invalid_header_candidate() {
    let p = Pair::new("id;label,id;label\na;c,b;d\n", "");
    assert!(load(&p.l, "auto", "auto")
        .unwrap_err()
        .contains("Ambiguous"));
    assert!(load(&p.l, "comma", "auto")
        .unwrap_err()
        .contains("duplicate"));
}
#[test]
fn privacy() {
    let p = Pair::new(
        "SECRET_HEADER,v\nPRIVATE_KEY,secret\n",
        "SECRET_HEADER,w\nPRIVATE_KEY,other\n",
    );
    let (l, r) = p.tables();
    let j = plan(l, r, &k(&["SECRET_HEADER"]), None, "inner").unwrap();
    let s = serde_json::to_string(&j.report).unwrap();
    assert!(!s.contains("PRIVATE"));
    assert!(!s.contains("SECRET"));
    assert!(!s.contains("secret"));
}
#[test]
fn cli() {
    let p = Pair::new("id,v\nPRIVATE,123\n", "id,w\nPRIVATE,456\n");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_tablejoin"))
        .args([p.l.to_str().unwrap(), p.r.to_str().unwrap(), "--key", "id"])
        .output()
        .unwrap();
    assert!(out.status.success());
    assert!(!String::from_utf8_lossy(&out.stdout).contains("PRIVATE"));
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["matched_rows"], 1);
}
