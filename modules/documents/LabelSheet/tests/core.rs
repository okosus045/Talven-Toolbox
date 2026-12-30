use labelsheet::*;
use std::{fs, io::Cursor};
fn ls(a: &[&str]) -> Vec<String> {
    a.iter().map(|x| x.to_string()).collect()
}
#[test]
fn a4() {
    let (w, h, _, _) = Layout::default().geometry().unwrap();
    assert_eq!((w, h), (210., 297.));
}
#[test]
fn letter() {
    let l = Layout {
        paper: "Letter".into(),
        ..Layout::default()
    };
    let (w, h, _, _) = l.geometry().unwrap();
    assert_eq!((w, h), (215.9, 279.4));
}
#[test]
fn cell() {
    let l = Layout {
        rows: 2,
        columns: 2,
        ..Layout::default()
    };
    let (_, _, cw, ch) = l.geometry().unwrap();
    assert_eq!((cw, ch), (94., 137.5));
}
#[test]
fn bounds() {
    let (x, y, cw, ch) = Layout::default().cell(23).unwrap();
    assert!((x + cw - 200.).abs() < 1e-8);
    assert!((y + ch - 287.).abs() < 1e-8);
}
#[test]
fn bad_rows() {
    assert!(Layout {
        rows: 0,
        ..Layout::default()
    }
    .geometry()
    .is_err());
}
#[test]
fn too_many() {
    assert!(Layout {
        rows: 100,
        columns: 100,
        ..Layout::default()
    }
    .geometry()
    .is_err());
}
#[test]
fn bad_float() {
    assert!(Layout {
        gap_mm: f64::NAN,
        ..Layout::default()
    }
    .geometry()
    .is_err());
}
#[test]
fn no_space() {
    assert!(Layout {
        margin_mm: 110.,
        ..Layout::default()
    }
    .geometry()
    .is_err());
}
#[test]
fn bad_dpi() {
    assert!(Layout {
        dpi: 301,
        ..Layout::default()
    }
    .geometry()
    .is_err());
}
#[test]
fn extra() {
    let l = Layout {
        rows: 1,
        columns: 1,
        ..Layout::default()
    };
    assert_eq!(assess(&l, &ls(&["A", "B"])).unwrap().extra_labels, 1);
}
#[test]
fn extra_blocks() {
    let l = Layout {
        rows: 1,
        columns: 1,
        ..Layout::default()
    };
    assert!(svg(&l, &ls(&["A", "B"]), true).is_err());
}
#[test]
fn overflow() {
    let l = Layout {
        rows: 8,
        columns: 10,
        font_pt: 72.,
        ..Layout::default()
    };
    assert_eq!(
        assess(&l, &ls(&["EXCESSIVE LABEL"]))
            .unwrap()
            .overflow_labels,
        [1]
    );
    assert!(svg(&l, &ls(&["EXCESSIVE LABEL"]), false).is_err());
    assert!(
        String::from_utf8(svg(&l, &ls(&["EXCESSIVE LABEL"]), true).unwrap())
            .unwrap()
            .contains("clipPath")
    );
}
#[test]
fn svg_mm() {
    let s = String::from_utf8(svg(&Layout::default(), &ls(&["test"]), false).unwrap()).unwrap();
    assert!(s.contains("width=\"210mm\" height=\"297mm\""));
}
#[test]
fn escape() {
    let s = String::from_utf8(svg(&Layout::default(), &ls(&["<script>&test"]), false).unwrap())
        .unwrap();
    assert!(!s.contains("<script>"));
    assert!(s.contains("&lt;script&gt;&amp;test"));
}
#[test]
fn cyrillic() {
    let s = String::from_utf8(svg(&Layout::default(), &ls(&["Привет"]), false).unwrap()).unwrap();
    assert!(s.contains("Привет"));
}
#[test]
fn control() {
    assert!(validate_labels(&ls(&["\0"])).is_err());
}
#[test]
fn too_long() {
    assert!(validate_labels(&["x".repeat(1001)]).is_err());
}
#[test]
fn multiline_normalize() {
    assert_eq!(validate_labels(&ls(&["a\tb\r\nc"])).unwrap(), ["a    b  c"]);
}
#[test]
fn new_only() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("sheet.svg");
    save_new(&p, b"first").unwrap();
    assert!(save_new(&p, b"second").is_err());
    assert_eq!(fs::read(p).unwrap(), b"first");
}
#[test]
fn cli() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("sheet.svg");
    let r = std::process::Command::new(env!("CARGO_BIN_EXE_labelsheet"))
        .args(["--label", "synthetic", "--output", p.to_str().unwrap()])
        .output()
        .unwrap();
    assert!(r.status.success());
    let v: serde_json::Value = serde_json::from_slice(&r.stdout).unwrap();
    assert_eq!(v["label_count"], 1);
    assert!(p.exists());
    assert!(!String::from_utf8_lossy(&r.stdout).contains("synthetic"));
}
#[test]
fn png_dimensions_dpi() {
    let l = Layout {
        dpi: 100,
        ..Layout::default()
    };
    let bytes = png(&l, &ls(&["fixture"]), false).expect("system font required for fixture");
    let reader = ::png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
    let info = reader.info();
    assert_eq!(
        (info.width, info.height),
        (
            (210f64 / 25.4 * 100.).round() as u32,
            (297f64 / 25.4 * 100.).round() as u32
        )
    );
    let p = info.pixel_dims.as_ref().unwrap();
    assert!((p.xppu as f64 * 0.0254 - 100.).abs() < 0.1);
}
#[test]
fn png_letter() {
    let l = Layout {
        paper: "Letter".into(),
        dpi: 72,
        ..Layout::default()
    };
    let bytes = png(&l, &ls(&["Привет"]), false).unwrap();
    let reader = ::png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
    assert_eq!((reader.info().width, reader.info().height), (612, 792));
}

#[test]
fn png_renders_text_ink() {
    let l = Layout {
        dpi: 100,
        ..Layout::default()
    };
    let bytes = png(&l, &ls(&["Привет"]), false).unwrap();
    let mut reader = ::png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
    let mut pixels = vec![0; reader.output_buffer_size().unwrap()];
    let info = reader.next_frame(&mut pixels).unwrap();
    let (x, y, cw, ch) = l.cell(0).unwrap();
    let scale = l.dpi as f64 / 25.4;
    let (left, top, right, bottom) = (
        ((x + l.padding_mm) * scale).ceil() as usize,
        ((y + l.padding_mm) * scale).ceil() as usize,
        ((x + cw - l.padding_mm) * scale).floor() as usize,
        ((y + ch - l.padding_mm) * scale).floor() as usize,
    );
    let mut ink = 0;
    for y in top..bottom {
        for x in left..right {
            let i = (y * info.width as usize + x) * 3;
            if pixels[i] < 100 && pixels[i + 1] < 100 && pixels[i + 2] < 100 {
                ink += 1;
            }
        }
    }
    assert!(ink > 10, "rendered Cyrillic label has no text ink");
}
