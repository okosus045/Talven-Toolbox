use sheetdiff::*;
use std::fs;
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
fn keys(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}
#[test]
fn counts() {
    let p = Pair::new(
        "id,name,x\n1,A,0\n2,B,2\n3,C,3\n",
        "name,id,x\nA,1,0\nChanged,2,9\nD,4,4\n",
    );
    let (l, r) = p.tables();
    let (d, details) = compare(&l, &r, &keys(&["id"]), false).unwrap();
    assert_eq!(
        (
            d.missing_rows,
            d.new_rows,
            d.changed_rows,
            d.unchanged_rows,
            d.changed_shared_cells
        ),
        (1, 1, 1, 1, 2)
    );
    assert!(details.is_empty());
}
#[test]
fn composite() {
    let p = Pair::new(
        "id,grp,v\n1,a,hello\n1,b,world\n",
        "grp,id,v\nb,1,new\na,1,hello\n",
    );
    let (l, r) = p.tables();
    assert_eq!(
        compare(&l, &r, &keys(&["id", "grp"]), false)
            .unwrap()
            .0
            .changed_rows,
        1
    );
}
#[test]
fn duplicate() {
    let p = Pair::new("id,v\nPRIVATE,a\nPRIVATE,b\n", "id,v\nPRIVATE,a\n");
    let (l, r) = p.tables();
    let e = compare(&l, &r, &keys(&["id"]), false).unwrap_err();
    assert!(e.contains("duplicate key at logical record 3"));
    assert!(!e.contains("PRIVATE"));
}
#[test]
fn blank() {
    let p = Pair::new("id,v\n1,a\n", "id,v\n ,a\n");
    let (l, r) = p.tables();
    assert!(compare(&l, &r, &keys(&["id"]), false)
        .unwrap_err()
        .contains("blank key"));
}
#[test]
fn duplicate_header() {
    let p = Pair::new("id,id\n1,2\n", "");
    assert!(load(&p.l, "comma", "auto")
        .unwrap_err()
        .contains("duplicate header"));
}
#[test]
fn multiline() {
    let p = Pair::new("id,v\n1,\"first\nsecond\"\n", "id,v\n1,\"first\nsecond\"\n");
    let (l, r) = p.tables();
    assert_eq!(
        compare(&l, &r, &keys(&["id"]), false)
            .unwrap()
            .0
            .unchanged_rows,
        1
    );
}
#[test]
fn ambiguity() {
    let p=Pair::new("name;label,secret\nalice,\"PRIVATE_ONE;part1\nPRIVATE_TWO;part2\"\nbob,\"PRIVATE_THREE;part3\nPRIVATE_FOUR;part4\"\n","");
    assert!(load(&p.l, "auto", "auto")
        .unwrap_err()
        .contains("Ambiguous"));
    assert_eq!(load(&p.l, "comma", "auto").unwrap().rows.len(), 2);
}
#[test]
fn duplicate_candidate() {
    let p = Pair::new("id;label,id;label\na;c,b;d\n", "");
    assert!(load(&p.l, "auto", "auto")
        .unwrap_err()
        .contains("Ambiguous"));
    assert!(load(&p.l, "comma", "auto")
        .unwrap_err()
        .contains("duplicate"));
}
#[test]
fn one_column() {
    let p = Pair::new("id\n1\n", "");
    assert!(load(&p.l, "auto", "auto").is_err());
    assert_eq!(load(&p.l, "comma", "auto").unwrap().rows.len(), 1);
}
#[test]
fn tsv() {
    let p = Pair::new("id\tv\n1\t2\n", "");
    assert_eq!(load(&p.l, "auto", "auto").unwrap().delimiter, "tab");
}
#[test]
fn malformed() {
    let p = Pair::new("id,v\n1,\"broken\n", "");
    assert!(load(&p.l, "comma", "auto").is_err());
}
#[test]
fn ragged() {
    let p = Pair::new("id,v\n1\n", "");
    assert!(load(&p.l, "comma", "auto")
        .unwrap_err()
        .contains("record 2"));
}
#[test]
fn schema() {
    let p = Pair::new("id,old\n1,X\n", "id,new\n1,Y\n");
    let (l, r) = p.tables();
    let d = compare(&l, &r, &keys(&["id"]), false).unwrap().0;
    assert_eq!(
        (d.columns_only_left, d.columns_only_right, d.changed_rows),
        (1, 1, 0)
    );
}
#[test]
fn private_report() {
    let p = Pair::new(
        "PRIVATE_HEADER,SECRET_COLUMN\nPRIVATE_KEY,secret\n",
        "PRIVATE_HEADER,SECRET_COLUMN\nPRIVATE_KEY,other\n",
    );
    let (l, r) = p.tables();
    let (d, details) = compare(&l, &r, &keys(&["PRIVATE_HEADER"]), true).unwrap();
    assert!(!serde_json::to_string(&d).unwrap().contains("PRIVATE"));
    assert_eq!(details[0].key[0], "PRIVATE_KEY");
    let out = p._d.path().join("report.json");
    save_report(&out, &d).unwrap();
    assert!(save_report(&out, &d).is_err());
}
#[test]
fn utf16() {
    let p = Pair::new("", "");
    let mut raw = vec![0xff, 0xfe];
    for c in "id;v\n1;yes\n".encode_utf16() {
        raw.extend(c.to_le_bytes());
    }
    fs::write(&p.l, raw).unwrap();
    assert_eq!(load(&p.l, "auto", "auto").unwrap().rows[0], ["1", "yes"]);
}
#[test]
fn preview_limit() {
    let mut a = "id,v\n".to_string();
    for i in 0..120 {
        a.push_str(&format!("{i},a\n"));
    }
    let p = Pair::new(&a, "id,v\n");
    let (l, r) = p.tables();
    let (d, details) = compare(&l, &r, &keys(&["id"]), true).unwrap();
    assert_eq!(d.missing_rows, 120);
    assert_eq!(details.len(), 100);
}
#[test]
fn cli() {
    let p = Pair::new("id,v\nPRIVATE,a\n", "id,v\nPRIVATE,b\n");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_sheetdiff"))
        .args([p.l.to_str().unwrap(), p.r.to_str().unwrap(), "--key", "id"])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["changed_rows"], 1);
    assert!(!String::from_utf8_lossy(&out.stdout).contains("PRIVATE"));
}
#[test]
fn quotes() {
    let p = Pair::new("id,v\r\n1,\"a\"\"b\r\nc\"\r\n", "");
    let t = load(&p.l, "comma", "auto").unwrap();
    assert_eq!(t.rows[0][1], "a\"b\r\nc");
}
