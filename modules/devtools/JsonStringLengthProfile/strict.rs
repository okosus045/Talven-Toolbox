use serde::Serialize;
use std::collections::BTreeMap;
#[derive(Serialize, Debug)]
pub struct Location {
    pub line: usize,
    pub byte_column: usize,
}
#[derive(Serialize, Debug)]
pub struct Duplicate {
    pub first: Location,
    pub repeated: Location,
    pub object_path: Option<Vec<String>>,
    pub key: Option<String>,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub nodes: usize,
    pub objects: usize,
    pub duplicate_count: usize,
    pub duplicates: Vec<Duplicate>,
    pub details_truncated: bool,
    pub notice: &'static str,
}
struct Parser<'a> {
    s: &'a str,
    i: usize,
    lines: Vec<usize>,
    path: Vec<String>,
    include: bool,
    r: Report,
}
impl<'a> Parser<'a> {
    fn ws(&mut self) {
        while self
            .s
            .as_bytes()
            .get(self.i)
            .is_some_and(|x| matches!(x, b' ' | b'\t' | b'\r' | b'\n'))
        {
            self.i += 1
        }
    }
    fn pop(&mut self, b: u8) -> Result<(), String> {
        self.ws();
        if self.s.as_bytes().get(self.i) == Some(&b) {
            self.i += 1;
            Ok(())
        } else {
            Err("Invalid JSON syntax".into())
        }
    }
    fn string(&mut self) -> Result<(usize, String), String> {
        self.ws();
        let start = self.i;
        self.pop(b'"')?;
        while let Some(&b) = self.s.as_bytes().get(self.i) {
            self.i += 1;
            if b == b'\\' {
                self.i += 1
            } else if b == b'"' {
                let s: String = serde_json::from_str(&self.s[start..self.i])
                    .map_err(|_| "Invalid JSON string")?;
                return Ok((start, s));
            }
        }
        Err("Truncated JSON string".into())
    }
    fn loc(&self, p: usize) -> Location {
        let i = self.lines.partition_point(|&x| x <= p).saturating_sub(1);
        Location {
            line: i + 1,
            byte_column: p - self.lines[i] + 1,
        }
    }
    fn value(&mut self, depth: usize) -> Result<(), String> {
        self.ws();
        if depth > 64 || self.r.nodes >= 100_000 {
            return Err("JSON depth/node limit exceeded".into());
        }
        self.r.nodes += 1;
        match self.s.as_bytes().get(self.i) {
            Some(b'{') => {
                self.i += 1;
                self.r.objects += 1;
                let mut keys = BTreeMap::<String, usize>::new();
                self.ws();
                if self.s.as_bytes().get(self.i) == Some(&b'}') {
                    self.i += 1;
                    return Ok(());
                }
                loop {
                    let (pos, key) = self.string()?;
                    if key == "$serde_json::private::Number"
                        || key == "$serde_json::private::RawValue"
                    {
                        return Err("Reserved parser key; refusing lossless sort".into());
                    }
                    if key.len() > 4096 {
                        return Err("Key size limit exceeded".into());
                    }
                    if let Some(&first) = keys.get(&key) {
                        self.r.duplicate_count += 1;
                        if self.r.duplicates.len() < 20_000 {
                            self.r.duplicates.push(Duplicate {
                                first: self.loc(first),
                                repeated: self.loc(pos),
                                object_path: self.include.then(|| {
                                    if self.path.iter().map(|x| x.len() + 1).sum::<usize>() > 1024 {
                                        vec!["(path too long; omitted)".into()]
                                    } else {
                                        self.path.iter().map(|k| clean(k, 256)).collect()
                                    }
                                }),
                                key: self.include.then(|| clean(&key, 256)),
                            })
                        } else {
                            self.r.details_truncated = true
                        }
                    } else {
                        keys.insert(key.clone(), pos);
                    }
                    self.pop(b':')?;
                    self.path.push(key);
                    self.value(depth + 1)?;
                    self.path.pop();
                    self.ws();
                    if self.s.as_bytes().get(self.i) == Some(&b'}') {
                        self.i += 1;
                        break;
                    }
                    self.pop(b',')?;
                }
            }
            Some(b'[') => {
                self.i += 1;
                self.ws();
                if self.s.as_bytes().get(self.i) == Some(&b']') {
                    self.i += 1;
                    return Ok(());
                }
                let mut n = 0;
                loop {
                    self.path.push(format!("[{n}]"));
                    self.value(depth + 1)?;
                    self.path.pop();
                    n += 1;
                    self.ws();
                    if self.s.as_bytes().get(self.i) == Some(&b']') {
                        self.i += 1;
                        break;
                    }
                    self.pop(b',')?;
                }
            }
            Some(b'"') => {
                self.string()?;
            }
            Some(_) => {
                let start = self.i;
                while self.s.as_bytes().get(self.i).is_some_and(|b| {
                    !matches!(b, b' ' | b'\t' | b'\r' | b'\n' | b',' | b']' | b'}')
                }) {
                    self.i += 1
                }
                if start == self.i {
                    return Err("Invalid scalar".into());
                }
            }
            None => return Err("Truncated JSON".into()),
        }
        Ok(())
    }
}
pub fn scan_text(text: &str) -> Result<Report, String> {
    let include = false;
    let mut lines = vec![0];
    lines.extend(
        text.bytes()
            .enumerate()
            .filter(|(_, b)| *b == b'\n')
            .map(|(i, _)| i + 1),
    );
    let mut parser=Parser{s:&text,i:0,lines,path:vec![],include,r:Report{nodes:0,objects:0,duplicate_count:0,duplicates:vec![],details_truncated:false,notice:"Strict JSON syntax; duplicate decoded keys within each object, line and byte column of first/repeated occurrence. No scalar values output; key/path detail opt-in."}};
    // Validate syntax while walking bounded nesting first, then strict standard parser confirms scalar grammar.
    parser.value(0)?;
    parser.ws();
    if parser.i != text.len() {
        return Err("Trailing JSON data".into());
    }
    let _: serde_json::Value = serde_json::from_str(text).map_err(|_| "Invalid JSON syntax")?;
    Ok(parser.r)
}
fn clean(s: &str, n: usize) -> String {
    s.chars()
        .take(n)
        .map(|c| {
            if c.is_control() || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}') {
                '�'
            } else {
                c
            }
        })
        .collect()
}
