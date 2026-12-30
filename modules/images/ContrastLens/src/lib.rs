use serde_json::{json, Value};
pub const THRESHOLDS: [(&str, f64); 4] = [
    ("AA normal", 4.5),
    ("AA large", 3.0),
    ("AAA normal", 7.0),
    ("AAA large", 4.5),
];
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Color(pub u8, pub u8, pub u8);
impl Color {
    pub fn hex(self) -> String {
        format!("#{:02X}{:02X}{:02X}", self.0, self.1, self.2)
    }
    fn rgb(self) -> [f64; 3] {
        [self.0, self.1, self.2].map(|x| f64::from(x) / 255.)
    }
}
pub fn parse(s: &str) -> Result<Color, String> {
    let x = s.trim();
    let x = x.strip_prefix('#').unwrap_or(x);
    if !(x.len() == 3 || x.len() == 6) || !x.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("Use opaque RGB hex (#345 or #336699). Alpha is unsupported.".into());
    }
    let get = |i: usize| {
        if x.len() == 3 {
            u8::from_str_radix(&x[i..i + 1], 16).unwrap() * 17
        } else {
            u8::from_str_radix(&x[2 * i..2 * i + 2], 16).unwrap()
        }
    };
    Ok(Color(get(0), get(1), get(2)))
}
pub fn luminance(c: Color) -> f64 {
    let [r, g, b] = c.rgb().map(|x| {
        if x <= 0.04045 {
            x / 12.92
        } else {
            ((x + 0.055) / 1.055).powf(2.4)
        }
    });
    0.2126 * r + 0.7152 * g + 0.0722 * b
}
pub fn ratio(a: Color, b: Color) -> f64 {
    let x = luminance(a);
    let y = luminance(b);
    (x.max(y) + 0.05) / (x.min(y) + 0.05)
}
pub fn assess(a: Color, b: Color) -> Value {
    let r = ratio(a, b);
    let passes: serde_json::Map<String, Value> = THRESHOLDS
        .iter()
        .map(|(n, t)| (n.to_string(), json!(r >= *t)))
        .collect();
    json!({"foreground":a.hex(),"background":b.hex(),"ratio":r,"foreground_luminance":luminance(a),"background_luminance":luminance(b),"passes":passes})
}
fn rgb_hls(c: Color) -> (f64, f64, f64) {
    let [r, g, b] = c.rgb();
    let max = r.max(g).max(b);
    let min = r.min(g).min(b);
    let l = (max + min) / 2.;
    if min == max {
        return (0., l, 0.);
    }
    let d = max - min;
    let s = if l <= 0.5 {
        d / (max + min)
    } else {
        d / (2. - max - min)
    };
    let rc = (max - r) / d;
    let gc = (max - g) / d;
    let bc = (max - b) / d;
    let h = if r == max {
        bc - gc
    } else if g == max {
        2. + rc - bc
    } else {
        4. + gc - rc
    };
    ((h / 6.).rem_euclid(1.), l, s)
}
fn hls_rgb(h: f64, l: f64, s: f64) -> Color {
    let rgb = if s == 0. {
        [l; 3]
    } else {
        let m2 = if l <= 0.5 {
            l * (1. + s)
        } else {
            l + s - l * s
        };
        let m1 = 2. * l - m2;
        let v = |h: f64| {
            let h = h.rem_euclid(1.);
            if h < 1. / 6. {
                m1 + (m2 - m1) * h * 6.
            } else if h < 0.5 {
                m2
            } else if h < 2. / 3. {
                m1 + (m2 - m1) * (2. / 3. - h) * 6.
            } else {
                m1
            }
        };
        [v(h + 1. / 3.), v(h), v(h - 1. / 3.)]
    };
    let [r, g, b] = rgb.map(|x| (x * 255. + 0.5).clamp(0., 255.) as u8);
    Color(r, g, b)
}
fn hue_close(a: Color, b: Color) -> bool {
    let (h1, _, s1) = rgb_hls(a);
    let (h2, _, s2) = rgb_hls(b);
    if s1 == 0. {
        return s2 == 0.;
    }
    if s2 == 0. {
        return false;
    }
    let d = (h1 - h2).abs();
    d.min(1. - d) * 360. <= 3.
}
#[derive(Clone, Debug)]
pub struct Alternative {
    pub color: Color,
    pub direction: &'static str,
    pub ratio: f64,
    pub distance: f64,
    pub hue_preserved: bool,
}
impl Alternative {
    pub fn json(&self) -> Value {
        json!({"color":self.color.hex(),"direction":self.direction,"ratio":self.ratio,"lightness_distance":self.distance,"hue_preserved":self.hue_preserved})
    }
}
#[derive(Debug)]
pub struct Suggestions {
    pub adjustable: String,
    pub target: f64,
    pub original_ratio: f64,
    pub alternatives: Vec<Alternative>,
    pub attainable: bool,
    pub best: Color,
    pub best_ratio: f64,
}
impl Suggestions {
    pub fn json(&self) -> Value {
        json!({"adjustable":self.adjustable,"target":self.target,"original_ratio":self.original_ratio,"alternatives":self.alternatives.iter().map(Alternative::json).collect::<Vec<_>>(),"attainable":self.attainable,"best_possible_color":self.best.hex(),"best_possible_ratio":self.best_ratio})
    }
}
fn target(t: f64) -> Result<(), String> {
    if !t.is_finite() || !(1. ..=21.).contains(&t) {
        Err("Target contrast must be between 1 and 21".into())
    } else {
        Ok(())
    }
}
fn preference(x: &Alternative, y: &Alternative) -> std::cmp::Ordering {
    (!x.hue_preserved)
        .cmp(&!y.hue_preserved)
        .then_with(|| x.distance.total_cmp(&y.distance))
        .then_with(|| x.color.hex().cmp(&y.color.hex()))
}
pub fn suggest(fg: Color, bg: Color, t: f64, adjust: &str) -> Result<Suggestions, String> {
    target(t)?;
    let (source, fixed) = match adjust {
        "foreground" => (fg, bg),
        "background" => (bg, fg),
        _ => return Err("Adjust foreground or background".into()),
    };
    let orig = ratio(source, fixed);
    let black = Color(0, 0, 0);
    let white = Color(255, 255, 255);
    let best = if ratio(black, fixed) >= ratio(white, fixed) {
        black
    } else {
        white
    };
    let br = ratio(best, fixed);
    let mut out = Suggestions {
        adjustable: adjust.into(),
        target: t,
        original_ratio: orig,
        alternatives: vec![],
        attainable: br >= t,
        best,
        best_ratio: br,
    };
    if orig >= t {
        out.alternatives.push(Alternative {
            color: source,
            direction: "unchanged",
            ratio: orig,
            distance: 0.,
            hue_preserved: true,
        });
        out.attainable = true;
        return Ok(out);
    }
    if !out.attainable {
        return Ok(out);
    }
    let (h, l, s) = rgb_hls(source);
    let mut choices: [Option<Alternative>; 2] = [None, None];
    for i in 0..=2048 {
        let nl = f64::from(i) / 2048.;
        let color = hls_rgb(h, nl, s);
        let r = ratio(color, fixed);
        if r < t || color == source {
            continue;
        }
        let k = usize::from(nl >= l);
        let c = Alternative {
            color,
            direction: if k == 0 { "darker" } else { "lighter" },
            ratio: r,
            distance: (nl - l).abs(),
            hue_preserved: hue_close(source, color),
        };
        if choices[k]
            .as_ref()
            .is_none_or(|old| preference(&c, old).is_lt())
        {
            choices[k] = Some(c)
        }
    }
    out.alternatives = choices.into_iter().flatten().collect();
    out.alternatives.sort_by(preference);
    out.attainable = !out.alternatives.is_empty();
    Ok(out)
}
pub fn palette(s: &str) -> Result<Vec<Color>, String> {
    let vals = s
        .split(|c: char| c == ',' || c == ';' || c.is_whitespace())
        .filter(|x| !x.is_empty())
        .take(25)
        .map(parse)
        .collect::<Result<Vec<_>, _>>()?;
    if !(2..=24).contains(&vals.len()) {
        Err("Enter 2–24 palette colors".into())
    } else {
        Ok(vals)
    }
}
pub fn matrix(colors: &[Color], t: f64) -> Result<Value, String> {
    target(t)?;
    if !(2..=24).contains(&colors.len()) {
        return Err("Palette must contain 2–24 colors".into());
    }
    let matrix: Vec<Vec<_>> = colors
        .iter()
        .map(|a| {
            colors
                .iter()
                .map(|b| {
                    let r = ratio(*a, *b);
                    json!({"ratio":r,"passes":r>=t})
                })
                .collect()
        })
        .collect();
    Ok(
        json!({"colors":colors.iter().map(|c|c.hex()).collect::<Vec<_>>(),"target":t,"matrix":matrix}),
    )
}
#[cfg(test)]
mod tests {
    use super::*;
    fn c(s: &str) -> Color {
        parse(s).unwrap()
    }
    #[test]
    fn valid() {
        assert_eq!(c("#AbC").hex(), "#AABBCC");
        assert_eq!(c("123456").hex(), "#123456");
    }
    #[test]
    fn invalid() {
        for s in ["red", "#12", "#abcd", "#12345678", "##000", "#abcdefg", ""] {
            assert!(parse(s).is_err());
        }
    }
    #[test]
    fn known() {
        for (x, v) in [
            ("#000", 0.),
            ("#fff", 1.),
            ("#f00", 0.2126),
            ("#0f0", 0.7152),
            ("#00f", 0.0722),
        ] {
            assert!((luminance(c(x)) - v).abs() < 1e-12);
        }
    }
    #[test]
    fn low() {
        assert!((luminance(Color(10, 0, 0)) - 0.2126 * (10. / 255.) / 12.92).abs() < 1e-12);
    }
    #[test]
    fn contrast() {
        assert_eq!(ratio(c("#000"), c("#fff")), 21.);
        assert_eq!(ratio(c("#abc"), c("#abc")), 1.);
        assert_eq!(assess(c("#777"), c("#fff"))["passes"]["AA normal"], false);
        assert_eq!(assess(c("#767676"), c("#fff"))["passes"]["AA normal"], true);
    }
    #[test]
    fn red_blue() {
        assert!((ratio(c("#f00"), c("#fff")) - 3.9984767707539985).abs() < 1e-12);
        assert!((ratio(c("#00f"), c("#fff")) - 8.592471358428805).abs() < 1e-12);
    }
    #[test]
    fn gray() {
        assert_eq!(
            suggest(c("#777"), c("#fff"), 4.5, "foreground")
                .unwrap()
                .alternatives[0]
                .color,
            c("#767676")
        );
    }
    #[test]
    fn hue() {
        assert!(
            suggest(c("#77AAEE"), c("#fff"), 4.5, "foreground")
                .unwrap()
                .alternatives[0]
                .hue_preserved
        );
    }
    #[test]
    fn bg() {
        let f = c("#555");
        let s = suggest(f, c("#666"), 4.5, "background").unwrap();
        assert!(s.attainable);
        for a in s.alternatives {
            assert!(ratio(f, a.color) >= 4.5);
        }
    }
    #[test]
    fn impossible() {
        assert!(
            !suggest(c("#888"), c("#777"), 7., "foreground")
                .unwrap()
                .attainable
        );
    }
    #[test]
    fn unchanged() {
        assert_eq!(
            suggest(c("#000"), c("#fff"), 7., "foreground")
                .unwrap()
                .alternatives[0]
                .direction,
            "unchanged"
        );
    }
    #[test]
    fn endpoint() {
        assert_eq!(
            suggest(c("#555"), c("#fff"), 21., "foreground")
                .unwrap()
                .alternatives[0]
                .color,
            c("#000")
        );
    }
    #[test]
    fn bad_target() {
        for t in [f64::NAN, f64::INFINITY, 0.9, 21.1] {
            assert!(suggest(c("#000"), c("#fff"), t, "foreground").is_err());
        }
    }
    #[test]
    fn matrix_bounds() {
        assert!(palette("#fff").is_err());
        assert!(palette(&"#fff ".repeat(25)).is_err());
        let m = matrix(&palette("#000; #fff, #777").unwrap(), 4.5).unwrap();
        assert_eq!(m["matrix"][0][1]["ratio"], 21.);
        assert_eq!(m["matrix"][1][2], m["matrix"][2][1]);
    }
    #[test]
    fn actual_results() {
        let mut n = 37u32;
        for _ in 0..80 {
            let mut ch = || {
                n = n.wrapping_mul(1664525).wrapping_add(1013904223);
                (n >> 24) as u8
            };
            let a = Color(ch(), ch(), ch());
            let b = Color(ch(), ch(), ch());
            let s = suggest(a, b, 4.5, "foreground").unwrap();
            assert_eq!(s.attainable, s.best_ratio >= 4.5);
            for v in s.alternatives {
                assert!(ratio(v.color, b) >= 4.5);
            }
        }
    }
}
