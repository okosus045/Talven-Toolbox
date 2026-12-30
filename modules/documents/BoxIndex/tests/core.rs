use boxindex::*;
use std::fs;
fn sample() -> Inventory {
    add_box(&Inventory::default(), "BOX_1".into()).unwrap()
}
fn item() -> Item {
    Item {
        id: "i1".into(),
        name: "Синий шар".into(),
        qty: 2,
        category: "Toys".into(),
        box_id: "BOX_1".into(),
    }
}
#[test]
fn empty() {
    assert!(validate(&Inventory::default()).is_ok());
}
#[test]
fn add() {
    let d = set_item(&sample(), item()).unwrap();
    assert_eq!(d.items, [item()]);
}
#[test]
fn update() {
    let d = set_item(&sample(), item()).unwrap();
    let mut i = item();
    i.qty = 9;
    let n = set_item(&d, i).unwrap();
    assert_eq!(n.items[0].qty, 9);
    assert_eq!(d.items[0].qty, 2);
}
#[test]
fn duplicate_box() {
    assert!(add_box(&sample(), "box_1".into()).is_err());
}
#[test]
fn bad_box() {
    assert!(add_box(&sample(), "../bad".into()).is_err());
}
#[test]
fn unknown_box() {
    let mut i = item();
    i.box_id = "x".into();
    assert!(set_item(&sample(), i).is_err());
}
#[test]
fn bad_id() {
    let mut i = item();
    i.id = "ID 2".into();
    assert!(set_item(&sample(), i).is_err());
}
#[test]
fn duplicate_case() {
    let d = set_item(&sample(), item()).unwrap();
    let mut i = item();
    i.id = "I1".into();
    assert!(set_item(&d, i).is_err());
}
#[test]
fn qty() {
    for q in [0, 1_000_001] {
        let mut i = item();
        i.qty = q;
        assert!(set_item(&sample(), i).is_err());
    }
}
#[test]
fn control() {
    let mut i = item();
    i.name = "A\nB".into();
    assert!(set_item(&sample(), i).is_err());
}
#[test]
fn empty_name() {
    let mut i = item();
    i.name = " ".into();
    assert!(set_item(&sample(), i).is_err());
}
#[test]
fn extra() {
    assert!(serde_json::from_str::<Inventory>(
        r#"{"schema":1,"boxes":[],"items":[],"extra":true}"#
    )
    .is_err());
}
#[test]
fn bool_schema() {
    assert!(serde_json::from_str::<Inventory>(r#"{"schema":true,"boxes":[],"items":[]}"#).is_err());
}
#[test]
fn roundtrip() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.json");
    let i = set_item(&sample(), item()).unwrap();
    save(&p, &i).unwrap();
    assert_eq!(read(&p).unwrap(), i);
    assert!(fs::read_to_string(p)
        .unwrap()
        .contains("\"box\": \"BOX_1\""));
}
#[test]
fn no_overwrite() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("a.json");
    fs::write(&p, b"sentinel").unwrap();
    assert!(save(&p, &sample()).is_err());
    assert_eq!(fs::read(p).unwrap(), b"sentinel");
}
#[test]
fn labels_private() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("b.svg");
    let inv = set_item(&sample(), item()).unwrap();
    labels(&p, &inv).unwrap();
    let text = fs::read_to_string(&p).unwrap();
    assert!(text.contains("BOX_1"));
    assert!(!text.contains("Toys"));
    assert!(!text.contains("i1"));
    assert!(labels(&p, &inv).is_err());
}
#[test]
fn search_unicode() {
    let d = set_item(&sample(), item()).unwrap();
    assert_eq!(search(&d, "СИНИЙ").len(), 1);
    assert!(search(&d, "missing").is_empty());
}
#[test]
fn duplicate_json() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("x");
    fs::write(&p, r#"{"schema":1,"schema":1,"boxes":[],"items":[]}"#).unwrap();
    assert!(read(&p).is_err());
}
#[test]
fn size() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("x");
    fs::File::create(&p)
        .unwrap()
        .set_len(4 * 1024 * 1024 + 1)
        .unwrap();
    assert!(read(&p).is_err());
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let a = d.path().join("a.json");
    let b = d.path().join("b.json");
    let c = d.path().join("c.json");
    let bin = env!("CARGO_BIN_EXE_boxindex");
    for args in [
        vec!["new", a.to_str().unwrap()],
        vec!["add-box", a.to_str().unwrap(), b.to_str().unwrap(), "A"],
        vec![
            "item",
            b.to_str().unwrap(),
            c.to_str().unwrap(),
            "x",
            "hat",
            "2",
            "Clothes",
            "A",
        ],
    ] {
        assert!(std::process::Command::new(bin)
            .args(args)
            .status()
            .unwrap()
            .success());
    }
    let out = std::process::Command::new(bin)
        .args(["search", c.to_str().unwrap(), "hat"])
        .output()
        .unwrap();
    assert!(out.status.success());
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v[0]["qty"], 2);
    assert_eq!(read(&a).unwrap(), Inventory::default());
}
#[test]
fn item_json_invalid_types() {
    for qty in ["false", "-1", "1.3"] {
        let text = format!(r#"{{"id":"a","name":"n","qty":{qty},"category":"","box":"A"}}"#);
        assert!(serde_json::from_str::<Item>(&text).is_err());
    }
}
