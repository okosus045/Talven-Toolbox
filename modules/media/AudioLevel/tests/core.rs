use std::{
    fs,
    path::PathBuf,
    sync::atomic::{AtomicU64, Ordering},
};
static SEQ: AtomicU64 = AtomicU64::new(0);
struct Fixture(PathBuf);
impl Fixture {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "audiolevel-test-{}-{}",
            std::process::id(),
            SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&p).unwrap();
        Self(p)
    }
    fn wav(&self, values: &[i64], w: u16, ch: u16, rate: u32) -> PathBuf {
        let p = self.0.join("fixture.wav");
        let data: Vec<u8> = values
            .iter()
            .flat_map(|x| {
                if w == 1 {
                    vec![(*x + 128) as u8]
                } else {
                    x.to_le_bytes()[..w as usize].to_vec()
                }
            })
            .collect();
        let mut b = Vec::new();
        b.extend(b"RIFF");
        b.extend(((data.len() + 36) as u32).to_le_bytes());
        b.extend(b"WAVEfmt ");
        b.extend(16u32.to_le_bytes());
        b.extend(1u16.to_le_bytes());
        b.extend(ch.to_le_bytes());
        b.extend(rate.to_le_bytes());
        let align = ch * w;
        b.extend((rate * u32::from(align)).to_le_bytes());
        b.extend(align.to_le_bytes());
        b.extend((w * 8).to_le_bytes());
        b.extend(b"data");
        b.extend((data.len() as u32).to_le_bytes());
        b.extend(data);
        fs::write(&p, b).unwrap();
        p
    }
}
impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
fn check(p: &std::path::Path) -> serde_json::Value {
    audiolevel::analyze(p, 1., || false, |_, _| {}).unwrap()
}
#[test]
fn silence() {
    let f = Fixture::new();
    let r = check(&f.wav(&[0; 100], 2, 1, 8000));
    assert_eq!(r["complete"], true);
    assert_eq!(r["overall"]["samples"], 100);
    assert!(r["overall"]["peak_dbfs"].is_null());
    assert!(r["overall"]["rms_dbfs"].is_null());
}
#[test]
fn half_scale() {
    let f = Fixture::new();
    let r = check(&f.wav(&[16384; 50], 2, 1, 8000));
    assert!((r["overall"]["peak_dbfs"].as_f64().unwrap() - 20. * 0.5f64.log10()).abs() < 1e-12);
}
#[test]
fn widths() {
    let f = Fixture::new();
    for w in 1..=4 {
        let scale = 1i64 << (w * 8 - 1);
        let r = check(&f.wav(&[-scale, -1, 0, 1, scale - 1], w, 1, 8000));
        assert_eq!(r["overall"]["rail_samples"], 2);
        assert_eq!(r["overall"]["peak_dbfs"], 0.);
        assert_eq!(r["format"]["sample_bits"], w * 8);
    }
}
#[test]
fn stereo() {
    let f = Fixture::new();
    let r = check(&f.wav(&[-32768, 0, 32767, 0], 2, 2, 8000));
    assert_eq!(r["channels"][0]["rail_samples"], 2);
    assert_eq!(r["channels"][1]["rail_samples"], 0);
    assert!(r["channels"][1]["peak_dbfs"].is_null());
}
#[test]
fn bins() {
    let f = Fixture::new();
    let mut v = vec![0; 1000];
    v.extend([1000; 1000]);
    v.extend([0; 500]);
    let r = check(&f.wav(&v, 2, 1, 1000));
    assert_eq!(r["bins"].as_array().unwrap().len(), 3);
    assert_eq!(r["bins"][2]["overall"]["samples"], 500);
}
#[test]
fn max_bins() {
    let f = Fixture::new();
    let r = check(&f.wav(&[0; 250], 2, 1, 1));
    assert!(r["bins"].as_array().unwrap().len() <= 120);
}
#[test]
fn truncated() {
    let f = Fixture::new();
    let p = f.wav(&[0; 100], 2, 1, 8000);
    let mut b = fs::read(&p).unwrap();
    b.truncate(b.len() - 10);
    fs::write(&p, b).unwrap();
    let r = check(&p);
    assert_eq!(r["complete"], false);
    assert_eq!(r["format"]["analyzed_frames"], 95);
}
#[test]
fn bad_format() {
    let f = Fixture::new();
    let p = f.wav(&[0; 100], 4, 1, 8000);
    let mut b = fs::read(&p).unwrap();
    for tag in [3u16, 0xfffe] {
        b[20..22].copy_from_slice(&tag.to_le_bytes());
        fs::write(&p, &b).unwrap();
        assert!(audiolevel::analyze(&p, 1., || false, |_, _| {}).is_err());
    }
}
#[test]
fn private_unchanged() {
    let f = Fixture::new();
    let p = f.wav(&[0; 20], 2, 1, 8000);
    let before = fs::read(&p).unwrap();
    let r = check(&p);
    assert_eq!(fs::read(&p).unwrap(), before);
    assert!(!r.to_string().contains("fixture.wav"));
    assert!(audiolevel::describe(&r).contains("no audio samples exported"));
}
#[test]
fn cancel() {
    let f = Fixture::new();
    let p = f.wav(&[0; 100], 2, 1, 8000);
    assert!(audiolevel::analyze(&p, 1., || true, |_, _| {}).is_err());
}
#[test]
fn no_overwrite() {
    let f = Fixture::new();
    let p = f.0.join("report.json");
    audiolevel::save(&p, &serde_json::json!({"a":1})).unwrap();
    assert!(audiolevel::save(&p, &serde_json::json!({"a":2})).is_err());
}
#[test]
fn cli() {
    let f = Fixture::new();
    let p = f.wav(&[0; 100], 2, 1, 8000);
    let o = f.0.join("summary.json");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_audiolevel"))
        .arg("inspect")
        .arg(p)
        .arg("--output")
        .arg(&o)
        .output()
        .unwrap();
    assert!(out.status.success());
    let r: serde_json::Value = serde_json::from_slice(&fs::read(o).unwrap()).unwrap();
    assert_eq!(r["overall"]["samples"], 100);
}
#[test]
fn nonaligned() {
    let f = Fixture::new();
    let p = f.wav(&[1, 2], 2, 1, 8000);
    let mut b = fs::read(&p).unwrap();
    b[40..44].copy_from_slice(&3u32.to_le_bytes());
    fs::write(&p, b).unwrap();
    assert_eq!(check(&p)["complete"], false);
}
#[test]
fn bad_bits() {
    let f = Fixture::new();
    let p = f.wav(&[0; 10], 3, 1, 8000);
    let mut b = fs::read(&p).unwrap();
    b[34..36].copy_from_slice(&20u16.to_le_bytes());
    fs::write(&p, b).unwrap();
    assert!(audiolevel::analyze(&p, 1., || false, |_, _| {}).is_err());
}
#[cfg(unix)]
#[test]
fn no_symlink() {
    let f = Fixture::new();
    let p = f.wav(&[0; 10], 2, 1, 8000);
    let l = f.0.join("link.wav");
    std::os::unix::fs::symlink(p, &l).unwrap();
    assert!(audiolevel::analyze(&l, 1., || false, |_, _| {}).is_err());
}
