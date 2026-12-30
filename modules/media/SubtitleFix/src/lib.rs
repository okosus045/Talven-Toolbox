use num_bigint::BigInt;
use num_rational::BigRational as Q;
use num_traits::{Signed, ToPrimitive};
use regex::Regex;
use std::{
    collections::HashSet,
    fs::{File, OpenOptions},
    io::{Read, Write},
    path::Path,
    sync::OnceLock,
};
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Issue {
    pub level: &'static str,
    pub block: usize,
    pub code: &'static str,
    pub message: String,
}
#[derive(Clone, Debug)]
pub struct Cue {
    pub block: usize,
    pub identifier: Option<String>,
    pub start: i64,
    pub end: i64,
    pub settings: String,
    pub text: Vec<String>,
}
#[derive(Clone, Debug)]
pub enum Element {
    Cue(Cue),
    Raw(Vec<String>),
}
#[derive(Clone, Debug)]
pub struct Document {
    pub kind: String,
    pub elements: Vec<Element>,
    pub parse_issues: Vec<Issue>,
}
impl Document {
    pub fn cues(&self) -> Vec<&Cue> {
        self.elements
            .iter()
            .filter_map(|x| {
                if let Element::Cue(c) = x {
                    Some(c)
                } else {
                    None
                }
            })
            .collect()
    }
}
fn issue(
    v: &mut Vec<Issue>,
    level: &'static str,
    block: usize,
    code: &'static str,
    msg: impl Into<String>,
) {
    v.push(Issue {
        level,
        block,
        code,
        message: msg.into(),
    })
}
pub fn parse_time(s: &str, kind: &str) -> Result<i64, String> {
    static SRT: OnceLock<Regex> = OnceLock::new();
    static VTT: OnceLock<Regex> = OnceLock::new();
    let re = match kind {
        "srt" => SRT.get_or_init(|| {
            Regex::new(r"^(-?)([0-9]{2,6}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})\z").unwrap()
        }),
        "vtt" => VTT.get_or_init(|| {
            Regex::new(r"^(-?)(?:([0-9]{2,6}):)?([0-5][0-9]):([0-5][0-9])\.([0-9]{3})\z").unwrap()
        }),
        _ => return Err("unknown subtitle format".into()),
    };
    let c = re.captures(s).ok_or(if kind == "srt" {
        "invalid SRT timecode"
    } else {
        "invalid WebVTT timecode"
    })?;
    let n = |i| {
        c.get(i)
            .map_or(0, |x: regex::Match| x.as_str().parse::<i64>().unwrap())
    };
    let total = ((n(2) * 60 + n(3)) * 60 + n(4)) * 1000 + n(5);
    Ok(if &c[1] == "-" { -total } else { total })
}
pub fn format_time(ms: i64, kind: &str) -> String {
    let a = ms.unsigned_abs();
    format!(
        "{}{:02}:{:02}:{:02}{}{:03}",
        if ms < 0 { "-" } else { "" },
        a / 3600000,
        a / 60000 % 60,
        a / 1000 % 60,
        if kind == "srt" { "," } else { "." },
        a % 1000
    )
}
pub fn parse_text(text: &str, kind: &str) -> Result<Document, String> {
    if kind != "srt" && kind != "vtt" {
        return Err("unknown subtitle format".into());
    }
    static SEP: OnceLock<Regex> = OnceLock::new();
    static HEADER: OnceLock<Regex> = OnceLock::new();
    static TIMING: OnceLock<Regex> = OnceLock::new();
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    let mut raw = SEP
        .get_or_init(|| Regex::new(r"\n[ \t]*\n+").unwrap())
        .split(text.trim_start_matches('\u{feff}').trim_matches('\n'))
        .filter(|v| !v.trim().is_empty())
        .map(|b| b.split('\n').map(str::to_string).collect::<Vec<_>>())
        .collect::<Vec<_>>();
    let mut elements = vec![];
    let mut issues = vec![];
    if kind == "vtt" {
        if raw.first().is_none_or(|x| {
            !HEADER
                .get_or_init(|| Regex::new(r"^WEBVTT(?:[ \t].*)?\z").unwrap())
                .is_match(&x[0])
                || x[0].contains("-->")
        }) {
            issue(
                &mut issues,
                "error",
                0,
                "header",
                "Missing valid WEBVTT header",
            )
        } else if raw[0][1..].iter().any(|x| x.contains("-->")) {
            issue(
                &mut issues,
                "error",
                0,
                "header",
                "Missing blank line after WEBVTT header",
            )
        } else {
            elements.push(Element::Raw(raw.remove(0)));
        }
    }
    let mut seen = HashSet::new();
    for (i, lines) in raw.into_iter().enumerate() {
        let block = i + 1;
        let first = &lines[0];
        if kind == "vtt"
            && (first == "NOTE"
                || first.starts_with("NOTE ")
                || first.starts_with("NOTE\t")
                || first == "STYLE"
                || first == "REGION")
        {
            elements.push(Element::Raw(lines));
            continue;
        }
        let (id, at) = if kind == "srt" {
            let s = first.trim();
            if s.is_empty()
                || s.len() > 10
                || !s.bytes().all(|b| b.is_ascii_digit())
                || s.parse::<u64>().unwrap() == 0
            {
                issue(
                    &mut issues,
                    "error",
                    block,
                    "index",
                    "SRT cue index missing or invalid",
                );
                elements.push(Element::Raw(lines));
                continue;
            }
            if !seen.insert(s.parse::<u64>().unwrap()) {
                issue(
                    &mut issues,
                    "warning",
                    block,
                    "duplicate_index",
                    "Duplicate SRT index",
                )
            }
            (Some(s.to_string()), 1)
        } else if first.contains("-->") {
            (None, 0)
        } else {
            (Some(first.clone()), 1)
        };
        if at >= lines.len() {
            issue(
                &mut issues,
                "error",
                block,
                "timecode",
                "Cue timing line missing",
            );
            elements.push(Element::Raw(lines));
            continue;
        }
        let Some(c) = TIMING
            .get_or_init(|| Regex::new(r"^[ \t]*(\S+)[ \t]+-->[ \t]+(\S+)([ \t]+.*)?\z").unwrap())
            .captures(&lines[at])
        else {
            issue(
                &mut issues,
                "error",
                block,
                "timecode",
                "Malformed cue timing line",
            );
            elements.push(Element::Raw(lines));
            continue;
        };
        match parse_time(&c[1], kind).and_then(|a| Ok((a, parse_time(&c[2], kind)?))) {
            Err(e) => {
                issue(&mut issues, "error", block, "timecode", e);
                elements.push(Element::Raw(lines))
            }
            Ok((a, b)) => elements.push(Element::Cue(Cue {
                block,
                identifier: id,
                start: a,
                end: b,
                settings: c.get(3).map_or("", |x| x.as_str()).into(),
                text: lines[at + 1..].to_vec(),
            })),
        }
    }
    if !elements.iter().any(|x| matches!(x, Element::Cue(_))) {
        issue(&mut issues, "error", 0, "empty", "No valid cues")
    }
    Ok(Document {
        kind: kind.into(),
        elements,
        parse_issues: issues,
    })
}
pub fn load_document(p: &Path) -> Result<Document, String> {
    let kind = p
        .extension()
        .and_then(|x| x.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    if kind != "srt" && kind != "vtt" {
        return Err("select an .srt or .vtt file".into());
    }
    let f = File::open(p).map_err(|e| e.to_string())?;
    if !f.metadata().map_err(|e| e.to_string())?.is_file() {
        return Err("select a regular subtitle file".into());
    }
    let mut b = vec![];
    f.take(16 * 1024 * 1024 + 1)
        .read_to_end(&mut b)
        .map_err(|e| e.to_string())?;
    if b.len() > 16 * 1024 * 1024 {
        return Err("subtitle exceeds 16 MiB".into());
    }
    let text = if b.starts_with(&[0xff, 0xfe]) || b.starts_with(&[0xfe, 0xff]) {
        let little = b[0] == 0xff;
        if b.len() % 2 != 0 {
            return Err("unsupported encoding; save as UTF-8 or UTF-16 BOM first".into());
        }
        let units = b[2..]
            .chunks_exact(2)
            .map(|p| {
                if little {
                    u16::from_le_bytes([p[0], p[1]])
                } else {
                    u16::from_be_bytes([p[0], p[1]])
                }
            })
            .collect::<Vec<_>>();
        String::from_utf16(&units)
            .map_err(|_| "unsupported encoding; save as UTF-8 or UTF-16 BOM first")?
    } else {
        String::from_utf8(b)
            .map_err(|_| "unsupported encoding; save as UTF-8 or UTF-16 BOM first")?
    };
    parse_text(&text, &kind)
}
fn inline() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"<(-?(?:[0-9]{2,6}:)?[0-5][0-9]:[0-5][0-9]\.[0-9]{3})>").unwrap())
}
pub fn visible_chars(lines: &[String]) -> usize {
    static TAG: OnceLock<Regex> = OnceLock::new();
    let joined = lines.join(" ");
    let plain = TAG
        .get_or_init(|| Regex::new(r"<[^>]*>").unwrap())
        .replace_all(&joined, "");
    let decoded = html_escape::decode_html_entities(&plain);
    decoded
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .count()
}
pub fn inspect(doc: &Document, reading: f64) -> Result<Vec<Issue>, String> {
    if !reading.is_finite() || !(1.0..=100.0).contains(&reading) {
        return Err("reading threshold must be 1..100 chars/sec".into());
    }
    let mut issues = doc.parse_issues.clone();
    let mut previous = None;
    for c in doc.cues() {
        if c.start < 0 || c.end < 0 {
            issue(
                &mut issues,
                "error",
                c.block,
                "negative",
                "Negative timestamp",
            )
        }
        if c.end <= c.start {
            issue(
                &mut issues,
                "error",
                c.block,
                "duration",
                "Cue length must be positive",
            )
        }
        if previous.is_some_and(|p| c.start < p) {
            issue(
                &mut issues,
                "warning",
                c.block,
                "order",
                "Cue starts before preceding cue",
            )
        }
        previous = Some(c.start);
        let n = visible_chars(&c.text);
        if n == 0 {
            issue(
                &mut issues,
                "warning",
                c.block,
                "empty_text",
                "Cue has no visible text",
            )
        } else if c.end > c.start {
            let speed = n as f64 * 1000.0 / (c.end - c.start) as f64;
            if speed > reading {
                issue(
                    &mut issues,
                    "warning",
                    c.block,
                    "reading_speed",
                    format!("Approx. {speed:.1} chars/sec exceeds {reading}"),
                )
            }
        }
        if doc.kind == "vtt" {
            let mut prev = None;
            for line in &c.text {
                for m in inline().captures_iter(line) {
                    let v = parse_time(&m[1], "vtt")?;
                    if v <= c.start || v >= c.end || prev.is_some_and(|p| v <= p) {
                        issue(
                            &mut issues,
                            "error",
                            c.block,
                            "inline_timestamp",
                            "Inline timestamp must increase strictly within cue",
                        )
                    }
                    prev = Some(v)
                }
            }
        }
    }
    let mut ordered = doc.cues();
    ordered.sort_by_key(|c| (c.start, c.end, c.block));
    let mut end = None;
    let mut block = 0;
    for c in ordered {
        if c.end <= c.start {
            continue;
        }
        if end.is_some_and(|e| c.start < e) {
            issue(
                &mut issues,
                "warning",
                c.block,
                "overlap",
                format!("Overlaps cue in block {block}"),
            )
        }
        if end.is_none_or(|e| c.end > e) {
            end = Some(c.end);
            block = c.block
        }
    }
    issues.sort_by_key(|i| (i.block, i.level, i.code));
    Ok(issues)
}
pub fn factor_value(s: &str) -> Result<Q, String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    if s.len() > 100 {
        return Err("invalid stretch factor".into());
    }
    let c = RE
        .get_or_init(|| {
            Regex::new(r"^([+-]?)([0-9]*)(?:\.([0-9]*))?(?:[eE]([+-]?[0-9]+))?\z").unwrap()
        })
        .captures(s.trim())
        .ok_or("invalid stretch factor")?;
    let frac = c.get(3).map_or("", |x| x.as_str());
    let digits = format!("{}{}", &c[2], frac);
    if digits.is_empty() {
        return Err("invalid stretch factor".into());
    }
    let mut numerator = digits
        .parse::<BigInt>()
        .map_err(|_| "invalid stretch factor")?;
    if &c[1] == "-" {
        numerator = -numerator
    }
    let exp = c
        .get(4)
        .map_or(Ok(0), |x| x.as_str().parse::<i32>())
        .map_err(|_| "invalid stretch factor")?;
    if !(-1000..=1000).contains(&exp) {
        return Err("stretch factor must be 0.1..10".into());
    }
    let scale = frac.len() as i32 - exp;
    let q = if scale >= 0 {
        Q::new(numerator, BigInt::from(10).pow(scale as u32))
    } else {
        Q::from_integer(numerator * BigInt::from(10).pow((-scale) as u32))
    };
    if q < Q::new(1.into(), 10.into()) || q > Q::from_integer(10.into()) {
        return Err("stretch factor must be 0.1..10".into());
    }
    Ok(q)
}
pub fn transformed_time(ms: i64, shift: i64, factor: &Q) -> Result<i64, String> {
    let q = Q::from_integer(ms.into()) * factor + Q::from_integer(shift.into());
    let n = q.numer().abs();
    let d = q.denom();
    let mut x = &n / d;
    if (&n % d) * 2 >= *d {
        x += 1
    }
    if q.is_negative() {
        x = -x
    }
    let r = x
        .to_i64()
        .ok_or("adjusted timestamp exceeds supported six-digit hours")?;
    if r.unsigned_abs() > 3_599_999_999_999 {
        return Err("adjusted timestamp exceeds supported six-digit hours".into());
    }
    Ok(r)
}
pub fn retime(doc: &Document, shift: i64, stretch: &str) -> Result<Document, String> {
    if shift.unsigned_abs() > 86_400_000 {
        return Err("shift must be integer milliseconds within ±24 hours".into());
    }
    let f = factor_value(stretch)?;
    let mut out = doc.clone();
    for el in &mut out.elements {
        if let Element::Cue(c) = el {
            c.start = transformed_time(c.start, shift, &f)?;
            c.end = transformed_time(c.end, shift, &f)?;
            if doc.kind == "vtt" {
                for line in &mut c.text {
                    let mut result = String::new();
                    let mut pos = 0;
                    for m in inline().captures_iter(line) {
                        let whole = m.get(0).unwrap();
                        result += &line[pos..whole.start()];
                        result += &format!(
                            "<{}>",
                            format_time(
                                transformed_time(parse_time(&m[1], "vtt")?, shift, &f)?,
                                "vtt"
                            )
                        );
                        pos = whole.end();
                    }
                    result += &line[pos..];
                    *line = result;
                }
            }
        }
    }
    Ok(out)
}
pub fn render(doc: &Document) -> Result<String, String> {
    let errors = inspect(doc, 20.0)?
        .iter()
        .filter(|i| i.level == "error")
        .count();
    if errors > 0 {
        return Err(format!(
            "{errors} blocking issue(s); preview and correct before exporting"
        ));
    }
    let mut blocks = vec![];
    for el in &doc.elements {
        match el {
            Element::Raw(lines) => blocks.push(lines.join("\n")),
            Element::Cue(c) => {
                let mut lines = vec![];
                if let Some(id) = &c.identifier {
                    lines.push(id.clone())
                }
                lines.push(format!(
                    "{} --> {}{}",
                    format_time(c.start, &doc.kind),
                    format_time(c.end, &doc.kind),
                    c.settings
                ));
                lines.extend(c.text.clone());
                blocks.push(lines.join("\n"));
            }
        }
    }
    Ok(blocks.join("\n\n") + "\n")
}
pub fn export(doc: &Document, p: &Path) -> Result<(), String> {
    if p.extension()
        .and_then(|x| x.to_str())
        .unwrap_or("")
        .to_ascii_lowercase()
        != doc.kind
    {
        return Err("output extension must match input format".into());
    }
    let s = render(doc)?;
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)
        .map_err(|e| e.to_string())?
        .write_all(s.as_bytes())
        .map_err(|e| e.to_string())
}
pub fn describe(
    before: &Document,
    after: &Document,
    reading: f64,
    limit: usize,
) -> Result<String, String> {
    let issues = inspect(after, reading)?;
    let n = after.cues().len();
    let errors = issues.iter().filter(|i| i.level == "error").count();
    let mut lines = vec![
        format!(
            "{} • {n} valid cues • {errors} blocking and {} warning(s)",
            after.kind.to_uppercase(),
            issues.len() - errors
        ),
        "Preview (timings only):".into(),
    ];
    for (a, b) in before.cues().into_iter().zip(after.cues()).take(limit) {
        lines.push(format!(
            "#{}: {} → {}  |  {} → {}",
            a.block,
            format_time(a.start, &before.kind),
            format_time(a.end, &before.kind),
            format_time(b.start, &after.kind),
            format_time(b.end, &after.kind)
        ))
    }
    if n > limit {
        lines.push(format!("... {} more cues", n - limit));
    }
    for i in issues.iter().take(limit) {
        lines.push(format!(
            "{} block {}: {}",
            i.level.to_uppercase(),
            i.block,
            i.message
        ))
    }
    if issues.len() > limit {
        lines.push(format!("... {} more issues", issues.len() - limit))
    }
    Ok(lines.join("\n"))
}
