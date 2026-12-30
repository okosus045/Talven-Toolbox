use serde::Serialize;
use std::{
    collections::HashSet,
    fs::{File, OpenOptions},
    io::{Read, Write},
    path::Path,
};

pub const MAX_BYTES: usize = 128 * 1024;
pub const MAX_CHARS: usize = 100_000;
pub const MAX_LINES: usize = 2500;
pub const MAX_CHAPTERS: usize = 500;
pub const MAX_TITLE: usize = 300;
pub const MAX_SECONDS: u32 = 999 * 3600 + 3599;
#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct Chapter {
    pub line: usize,
    pub seconds: u32,
    pub title: String,
}
#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct Problem {
    pub line: usize,
    pub code: &'static str,
    pub message: String,
}
#[derive(Clone, Debug)]
pub struct Review {
    pub chapters: Vec<Chapter>,
    pub problems: Vec<Problem>,
    pub duration: Option<u32>,
    pub require_zero: bool,
}
#[derive(Serialize)]
pub struct Record<'a> {
    pub timestamp: String,
    pub start_seconds: u32,
    pub end_seconds: Option<u32>,
    pub title: &'a str,
}
impl Review {
    pub fn valid(&self) -> bool {
        self.problems.is_empty()
    }
    pub fn records(&self) -> Result<Vec<Record<'_>>, String> {
        if !self.valid() {
            return Err("Fix validation problems before exporting.".into());
        }
        Ok(self
            .chapters
            .iter()
            .enumerate()
            .map(|(i, c)| Record {
                timestamp: format_time(c.seconds),
                start_seconds: c.seconds,
                end_seconds: self
                    .chapters
                    .get(i + 1)
                    .map(|x| x.seconds)
                    .or(self.duration),
                title: &c.title,
            })
            .collect())
    }
}
fn digits(s: &str, min: usize, max: usize) -> bool {
    s.len() >= min && s.len() <= max && s.bytes().all(|b| b.is_ascii_digit())
}
pub fn parse_time(raw: &str) -> Result<u32, String> {
    let p: Vec<_> = raw.trim().split(':').collect();
    let (h, m, s) = match p.as_slice() {
        [m, s] if digits(m, 1, 5) && digits(s, 2, 2) => {
            (0, m.parse::<u32>().unwrap(), s.parse::<u32>().unwrap())
        }
        [h, m, s] if digits(h, 1, 3) && digits(m, 2, 2) && digits(s, 2, 2) => {
            (h.parse().unwrap(), m.parse().unwrap(), s.parse().unwrap())
        }
        _ => return Err("Use mm:ss or hh:mm:ss.".into()),
    };
    if s >= 60 || (p.len() == 3 && m >= 60) {
        return Err("Seconds and hh:mm:ss minutes must be 00–59.".into());
    }
    let n = h * 3600 + m * 60 + s;
    if n > MAX_SECONDS {
        return Err("Timestamp exceeds 999:59:59.".into());
    }
    Ok(n)
}
pub fn format_time(n: u32) -> String {
    let h = n / 3600;
    let m = n / 60 % 60;
    let s = n % 60;
    if h > 0 {
        format!("{h:02}:{m:02}:{s:02}")
    } else {
        format!("{m:02}:{s:02}")
    }
}
pub fn read_text(path: &Path) -> Result<String, String> {
    let f = File::open(path).map_err(|e| e.to_string())?;
    if !f.metadata().map_err(|e| e.to_string())?.is_file() {
        return Err("Choose a regular UTF-8 text file.".into());
    }
    let mut bytes = Vec::new();
    f.take((MAX_BYTES + 1) as u64)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    if bytes.len() > MAX_BYTES {
        return Err("File exceeds 128 KiB.".into());
    }
    let t = String::from_utf8(bytes).map_err(|_| "Input must be UTF-8")?;
    let t = t.strip_prefix('\u{feff}').unwrap_or(&t).to_string();
    limit(&t)?;
    Ok(t)
}
fn limit(t: &str) -> Result<(), String> {
    if t.chars().count() > MAX_CHARS {
        Err("Chapter text exceeds 100,000 characters.".into())
    } else {
        Ok(())
    }
}
fn issue(problems: &mut Vec<Problem>, line: usize, code: &'static str, msg: impl Into<String>) {
    problems.push(Problem {
        line,
        code,
        message: msg.into(),
    })
}
pub fn normalize(t: &str) -> String {
    t.replace("\r\n", "\n").replace('\r', "\n")
}
pub fn review(text: &str, duration: Option<u32>, require_zero: bool) -> Result<Review, String> {
    limit(text)?;
    if duration.is_some_and(|n| n == 0 || n > MAX_SECONDS) {
        return Err("Duration must be positive and within 999:59:59.".into());
    }
    let normalized = normalize(text);
    if normalized.split('\n').count() > MAX_LINES {
        return Err("Input exceeds 2,500 lines.".into());
    }
    let mut chapters: Vec<Chapter> = vec![];
    let mut problems = vec![];
    let mut seen = HashSet::new();
    for (i, line) in normalized.split('\n').enumerate() {
        let n = i + 1;
        if line.trim().is_empty() {
            continue;
        }
        if line
            .chars()
            .any(|c| c.is_control() && c != '\t' || c == '\u{2028}' || c == '\u{2029}')
        {
            issue(
                &mut problems,
                n,
                "control",
                "Unsupported control characters.",
            );
            continue;
        }
        let Some((raw, title)) = line.trim().split_once(char::is_whitespace) else {
            issue(
                &mut problems,
                n,
                "syntax",
                "Expected timestamp followed by a title.",
            );
            continue;
        };
        let title = title.trim();
        let seconds = match parse_time(raw) {
            Ok(n) => n,
            Err(e) => {
                issue(&mut problems, n, "timestamp", e);
                continue;
            }
        };
        if title.is_empty() || title.chars().count() > MAX_TITLE {
            issue(
                &mut problems,
                n,
                "title",
                "Title must contain 1–300 characters.",
            );
            continue;
        }
        if chapters.len() >= MAX_CHAPTERS {
            return Err("Input exceeds 500 chapters.".into());
        }
        if seen.contains(&seconds) {
            issue(
                &mut problems,
                n,
                "duplicate",
                "Timestamp duplicates an earlier chapter.",
            );
        } else if chapters.last().is_some_and(|p| seconds < p.seconds) {
            issue(&mut problems, n, "order", "Timestamp must increase.")
        }
        if duration.is_some_and(|d| seconds >= d) {
            issue(
                &mut problems,
                n,
                "duration",
                "Chapter must start before duration end.",
            )
        }
        seen.insert(seconds);
        chapters.push(Chapter {
            line: n,
            seconds,
            title: title.into(),
        });
    }
    if chapters.is_empty() {
        issue(
            &mut problems,
            0,
            "empty",
            "At least one valid chapter is required.",
        );
    } else if require_zero && chapters[0].seconds != 0 {
        issue(
            &mut problems,
            chapters[0].line,
            "zero",
            "First chapter must start at zero.",
        )
    }
    Ok(Review {
        chapters,
        problems,
        duration,
        require_zero,
    })
}
pub fn summary(result: &Review) -> serde_json::Value {
    serde_json::json!({"valid":result.valid(),"chapter_count":result.chapters.len(),"problems":result.problems})
}
pub fn export(result: &Review, path: &Path, kind: &str) -> Result<(), String> {
    if !result.valid() {
        return Err("Fix validation problems before exporting.".into());
    }
    let ext = path
        .extension()
        .and_then(|v| v.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let data = match (kind, ext.as_str()) {
        ("text", "txt") => result
            .chapters
            .iter()
            .map(|c| format!("{} {}\n", format_time(c.seconds), c.title))
            .collect::<String>(),
        ("json", "json") => serde_json::to_string_pretty(
            &serde_json::json!({"duration_seconds":result.duration,"chapters":result.records()?}),
        )
        .map_err(|e| e.to_string())?
            + "\n",
        _ => return Err("Choose .txt or .json matching the export format.".into()),
    };
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|e| e.to_string())?;
    file.write_all(data.as_bytes()).map_err(|e| e.to_string())
}
