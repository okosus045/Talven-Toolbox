mod decode;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File, Metadata, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};
pub type Result<T> = std::result::Result<T, String>;
pub const DELIMITERS: [(&str, u8); 4] = [
    ("comma", b','),
    ("tab", b'\t'),
    ("semicolon", b';'),
    ("pipe", b'|'),
];
pub const ENCODINGS: [&str; 10] = [
    "auto",
    "utf-8",
    "utf-8-sig",
    "utf-16",
    "utf-16-le",
    "utf-16-be",
    "utf-32",
    "cp1251",
    "cp1252",
    "latin-1",
];
const MAX_INPUT: u64 = 128 * 1024 * 1024;
const MAX_TOTAL: u64 = 512 * 1024 * 1024;
const MAX_RECORD: usize = 16 * 1024 * 1024;
const MAX_FIELD: usize = 1024 * 1024;
const MAX_COLUMNS: usize = 1024;
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Options {
    pub rows_per_part: Option<usize>,
    pub byte_budget: Option<u64>,
    pub encoding: String,
    pub delimiter: String,
    pub output_delimiter: String,
    pub header: bool,
    pub bom: bool,
    pub escape_formulas: bool,
    pub max_rows: usize,
    pub max_parts: usize,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            rows_per_part: Some(1000),
            byte_budget: None,
            encoding: "auto".into(),
            delimiter: "auto".into(),
            output_delimiter: "same".into(),
            header: true,
            bom: true,
            escape_formulas: false,
            max_rows: 200_000,
            max_parts: 4096,
        }
    }
}
#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct Part {
    pub part: usize,
    pub filename: String,
    pub data_rows: usize,
    pub bytes: u64,
}
#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct Report {
    pub version: String,
    pub source_bytes: u64,
    pub input_encoding: String,
    pub input_delimiter: String,
    pub output_encoding: String,
    pub output_delimiter: String,
    pub header_repeated: bool,
    pub records: usize,
    pub data_rows: usize,
    pub expected_columns: usize,
    pub ragged_data_rows: usize,
    pub formula_like_source_cells: usize,
    pub formula_like_header_cells: usize,
    pub formula_cells_escaped_in_output: usize,
    pub formula_policy: String,
    pub split_mode: String,
    pub rows_per_part: Option<usize>,
    pub byte_budget: Option<u64>,
    pub part_count: usize,
    pub total_bytes: u64,
    pub parts: Vec<Part>,
    pub notes: Vec<String>,
}
#[derive(Clone, Debug, PartialEq, Eq)]
struct Signature(Vec<u64>);
#[derive(Clone, Debug)]
pub struct Plan {
    pub report: Report,
    signature: Signature,
    digests: Vec<String>,
    pub options: Options,
}
fn check(c: Option<&AtomicBool>) -> Result<()> {
    if c.is_some_and(|x| x.load(Ordering::Relaxed)) {
        return Err("Operation cancelled".into());
    }
    Ok(())
}
fn sig(m: &Metadata) -> Signature {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        Signature(vec![
            m.dev(),
            m.ino(),
            m.len(),
            m.mtime() as u64,
            m.mtime_nsec() as u64,
            m.ctime() as u64,
            m.ctime_nsec() as u64,
        ])
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        Signature(vec![
            m.file_size(),
            m.last_write_time(),
            m.creation_time(),
            m.file_attributes() as u64,
        ])
    }
    #[cfg(not(any(unix, windows)))]
    {
        Signature(vec![
            m.len(),
            m.modified()
                .ok()
                .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                .map(|x| x.as_nanos() as u64)
                .unwrap_or(0),
        ])
    }
}
fn metadata(p: &Path) -> Result<Metadata> {
    fs::metadata(p).map_err(|_| "Path unavailable".into())
}
fn delim(s: &str) -> Result<u8> {
    DELIMITERS
        .iter()
        .find(|(n, _)| *n == s)
        .map(|x| x.1)
        .ok_or("Unsupported delimiter".into())
}
fn validate(o: &Options) -> Result<()> {
    if o.rows_per_part.is_some() == o.byte_budget.is_some()
        || o.rows_per_part
            .is_some_and(|x| !(1..=1_000_000).contains(&x))
        || o.byte_budget.is_some_and(|x| !(1..=MAX_INPUT).contains(&x))
        || !(1..=1_000_000).contains(&o.max_rows)
        || !(1..=10_000).contains(&o.max_parts)
    {
        return Err("Invalid split criterion or limits".into());
    }
    if !ENCODINGS.contains(&o.encoding.as_str())
        || (o.delimiter != "auto" && delim(&o.delimiter).is_err())
        || (o.output_delimiter != "same" && delim(&o.output_delimiter).is_err())
    {
        return Err("Unsupported input/output format".into());
    }
    Ok(())
}
fn read_source(
    path: &Path,
    o: &Options,
    c: Option<&AtomicBool>,
) -> Result<(String, String, Signature, u64)> {
    check(c)?;
    let initial = metadata(path)?;
    if !initial.is_file() || initial.len() > MAX_INPUT {
        return Err("Choose regular local table up to 128 MiB".into());
    }
    let mut file = File::open(path).map_err(|_| "Unable to read source")?;
    let before = file.metadata().map_err(|_| "Unable to read source")?;
    if sig(&initial) != sig(&before) {
        return Err("Source changed before reading".into());
    }
    let mut raw = Vec::new();
    let mut buf = vec![0; 1024 * 1024];
    loop {
        check(c)?;
        let n = file.read(&mut buf).map_err(|_| "Cannot read source")?;
        if n == 0 {
            break;
        }
        if raw.len() as u64 + n as u64 > MAX_INPUT {
            return Err("Source exceeds 128 MiB".into());
        }
        raw.extend_from_slice(&buf[..n]);
    }
    let after = file.metadata().map_err(|_| "Unable to read source")?;
    if sig(&before) != sig(&after)
        || sig(&after) != sig(&metadata(path)?)
        || raw.len() as u64 != before.len()
    {
        return Err("Source file changed during processing; retry".into());
    }
    let (text, encoding) = decode::decode(&raw, &o.encoding)?;
    Ok((text, encoding, sig(&before), before.len()))
}
#[derive(Clone, Copy, PartialEq)]
enum State {
    Start,
    Plain,
    Quoted,
    Closed,
}
fn records<F>(
    text: &str,
    delim: u8,
    limit: Option<usize>,
    c: Option<&AtomicBool>,
    mut emit: F,
) -> Result<usize>
where
    F: FnMut(Vec<String>) -> Result<()>,
{
    let bytes = text.as_bytes();
    let mut i = 0;
    let mut state = State::Start;
    let mut field = Vec::new();
    let mut row = Vec::new();
    let mut active = false;
    let mut count = 0usize;
    fn push(field: &mut Vec<u8>, row: &mut Vec<String>) -> Result<()> {
        if row.len() >= MAX_COLUMNS {
            return Err("Record exceeds 1,024 columns".into());
        }
        let s = String::from_utf8(std::mem::take(field)).map_err(|_| "Invalid UTF-8 field")?;
        if s.chars().count() > MAX_FIELD {
            return Err("Parsed field exceeds 1 MiB characters".into());
        }
        row.push(s);
        Ok(())
    }
    while i < bytes.len() {
        if i % 65536 == 0 {
            check(c)?;
        }
        let b = bytes[i];
        i += 1;
        match state {
            State::Quoted => {
                if b == b'"' {
                    if bytes.get(i) == Some(&b'"') {
                        field.push(b'"');
                        i += 1;
                    } else {
                        state = State::Closed;
                    }
                } else {
                    field.push(b)
                }
            }
            _ => {
                if b == delim {
                    push(&mut field, &mut row)?;
                    state = State::Start;
                    active = true;
                } else if b == b'\r' || b == b'\n' {
                    if b == b'\r' && bytes.get(i) == Some(&b'\n') {
                        i += 1;
                    }
                    if active || !row.is_empty() {
                        push(&mut field, &mut row)?;
                    }
                    count += 1;
                    emit(std::mem::take(&mut row))?;
                    if limit.is_some_and(|n| count >= n) {
                        return Ok(count);
                    }
                    state = State::Start;
                    active = false;
                } else if state == State::Closed {
                    return Err("Malformed CSV: text after closing quote".into());
                } else if state == State::Start && b == b'"' {
                    state = State::Quoted;
                    active = true;
                } else {
                    field.push(b);
                    state = State::Plain;
                    active = true;
                }
            }
        }
        if field.len() > 4 * MAX_FIELD {
            return Err("Parsed field exceeds 1 MiB characters".into());
        }
    }
    if state == State::Quoted {
        return Err("Unterminated quoted CSV field".into());
    }
    if active || !row.is_empty() {
        push(&mut field, &mut row)?;
        count += 1;
        emit(row)?;
    }
    Ok(count)
}
fn detect(
    text: &str,
    path: &Path,
    o: &Options,
    c: Option<&AtomicBool>,
) -> Result<(String, String, Vec<String>)> {
    let mut notes = vec![];
    let mut chosen = o.delimiter.clone();
    if chosen == "auto" {
        let mut scores = vec![];
        for (name, b) in DELIMITERS {
            let mut widths = BTreeMap::<usize, usize>::new();
            let mut total = 0;
            let _ = records(text, b, Some(40), c, |r| {
                if !r.is_empty() {
                    *widths.entry(r.len()).or_default() += 1;
                    total += 1;
                }
                Ok(())
            });
            if let Some((_, support)) = widths
                .iter()
                .filter(|(w, _)| **w > 1)
                .max_by_key(|(w, n)| (**n, **w))
            {
                scores.push((*support, *support as f64 / total.max(1) as f64, name));
            }
        }
        check(c)?;
        scores.sort_by(|a, b| {
            b.0.cmp(&a.0)
                .then_with(|| b.1.total_cmp(&a.1))
                .then_with(|| b.2.cmp(a.2))
        });
        if scores.iter().filter(|x| x.1 >= 0.9).count() > 1 {
            return Err("Multiple plausible delimiters in sample. Select the known source delimiter explicitly and preview again.".into());
        }
        if scores.is_empty() {
            chosen = if path
                .extension()
                .is_some_and(|e| e.eq_ignore_ascii_case("tsv"))
            {
                "tab"
            } else {
                "comma"
            }
            .into();
            notes.push("No multi-column delimiter identified; using extension convention for single-column data.".into());
        } else if scores.len() > 1 && scores[0].0 == scores[1].0 && scores[0].1 == scores[1].1 {
            return Err(
                "Ambiguous delimiter sample. Select the known delimiter explicitly.".into(),
            );
        } else {
            chosen = scores[0].2.into();
            if scores[0].0 < 2 {
                notes.push(
                    "Only one multi-column sample record; confirm delimiter manually if uncertain."
                        .into(),
                );
            }
        }
    }
    let out = if o.output_delimiter == "same" {
        chosen.clone()
    } else {
        o.output_delimiter.clone()
    };
    Ok((chosen, out, notes))
}
pub fn formula_risky(value: &str) -> bool {
    for ch in value.chars() {
        let cat = unicode_general_category::get_general_category(ch);
        if ch.is_whitespace()
            || matches!(
                cat,
                unicode_general_category::GeneralCategory::Control
                    | unicode_general_category::GeneralCategory::Format
            )
        {
            if matches!(ch, '\t' | '\r' | '\n') {
                return true;
            }
            continue;
        }
        return "=+-@＝＋－＠".contains(ch);
    }
    false
}
fn serialize(row: &[String], delimiter: u8, escape: bool) -> Result<(Vec<u8>, usize)> {
    let mut data = Vec::new();
    let mut risky = 0;
    for (i, s) in row.iter().enumerate() {
        if i > 0 {
            data.push(delimiter);
        }
        data.push(b'"');
        if formula_risky(s) {
            risky += 1;
            if escape {
                data.push(b'\'');
            }
        }
        for b in s.bytes() {
            if b == b'"' {
                data.push(b'"');
            }
            data.push(b);
        }
        data.push(b'"');
        if data.len() > MAX_RECORD {
            return Err("Encoded logical record exceeds 16 MiB".into());
        }
    }
    data.extend_from_slice(b"\r\n");
    if data.len() > MAX_RECORD {
        return Err("Encoded logical record exceeds 16 MiB".into());
    }
    Ok((data, risky))
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Identity(u64, u64);
fn identity(f: &File) -> Result<Identity> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let m = f.metadata().map_err(|_| "Identity unavailable")?;
        if m.ino() == 0 {
            return Err("Identity unavailable".into());
        }
        Ok(Identity(m.dev(), m.ino()))
    }
    #[cfg(windows)]
    {
        use std::os::windows::io::AsRawHandle;
        #[repr(C)]
        struct Info {
            attributes: u32,
            creation: [u32; 2],
            access: [u32; 2],
            write: [u32; 2],
            volume: u32,
            size_hi: u32,
            size_lo: u32,
            links: u32,
            index_hi: u32,
            index_lo: u32,
        }
        #[link(name = "kernel32")]
        extern "system" {
            fn GetFileInformationByHandle(h: *mut std::ffi::c_void, info: *mut Info) -> i32;
        }
        let mut i = std::mem::MaybeUninit::<Info>::uninit();
        if unsafe { GetFileInformationByHandle(f.as_raw_handle(), i.as_mut_ptr()) } == 0 {
            return Err("Identity unavailable".into());
        }
        let i = unsafe { i.assume_init() };
        let ino = ((i.index_hi as u64) << 32) | i.index_lo as u64;
        if ino == 0 {
            return Err("Identity unavailable".into());
        }
        Ok(Identity(i.volume as u64, ino))
    }
    #[cfg(not(any(unix, windows)))]
    {
        let _ = f;
        Err("Identity unavailable".into())
    }
}
fn link(m: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        m.file_type().is_symlink() || m.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        m.file_type().is_symlink()
    }
}
fn open_handle(path: &Path, directory: bool) -> Result<File> {
    let m = fs::symlink_metadata(path).map_err(|_| "Path unavailable")?;
    if link(&m) || if directory { !m.is_dir() } else { !m.is_file() } {
        return Err("Unexpected link or file type".into());
    }
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.custom_flags(
            libc::O_NOFOLLOW | libc::O_NONBLOCK | if directory { libc::O_DIRECTORY } else { 0 },
        );
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        o.custom_flags(0x00200000 | if directory { 0x02000000 } else { 0 });
    }
    let f = o.open(path).map_err(|_| "Cannot open identity handle")?;
    let m2 = f.metadata().map_err(|_| "Cannot inspect handle")?;
    if sig(&m) != sig(&m2) || link(&m2) {
        return Err("Path changed while opening".into());
    }
    Ok(f)
}
struct OwnedDir {
    path: PathBuf,
    handle: File,
    files: Vec<(String, File)>,
    keep: bool,
}
impl OwnedDir {
    fn attach(path: PathBuf) -> Result<Self> {
        let handle = open_handle(&path, true)?;
        identity(&handle)?;
        Ok(Self {
            path,
            handle,
            files: vec![],
            keep: false,
        })
    }
    fn stable(&self) -> Result<()> {
        if identity(&open_handle(&self.path, true)?)? != identity(&self.handle)? {
            return Err("New output directory changed".into());
        }
        Ok(())
    }
    fn create(&mut self, name: &str) -> Result<()> {
        self.stable()?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600).custom_flags(libc::O_NOFOLLOW);
        }
        let f = opts
            .open(self.path.join(name))
            .map_err(|_| "Cannot exclusively create part")?;
        self.files.push((name.into(), f));
        Ok(())
    }
    fn write_last(&mut self, data: &[u8]) -> Result<()> {
        let f = &mut self.files.last_mut().ok_or("Missing staged output")?.1;
        f.write_all(data).map_err(|_| "Output write failed".into())
    }
    fn flush_last(&mut self) -> Result<()> {
        self.files
            .last_mut()
            .ok_or("Missing staged output")?
            .1
            .sync_all()
            .map_err(|_| "Output flush failed".into())
    }
    fn cleanup(&mut self) -> bool {
        if self.keep {
            return true;
        }
        if self.stable().is_err() {
            return false;
        }
        let mut ok = true;
        for (name, own) in self.files.iter().rev() {
            let p = self.path.join(name);
            match fs::symlink_metadata(&p) {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
                Ok(m) if m.is_file() && !link(&m) => {
                    if open_handle(&p, false)
                        .and_then(|f| Ok(identity(&f)? == identity(own)?))
                        .unwrap_or(false)
                    {
                        if fs::remove_file(&p).is_err() {
                            ok = false;
                        }
                    } else {
                        ok = false;
                    }
                }
                _ => ok = false,
            }
        }
        self.files.clear();
        if self.stable().is_ok() {
            if fs::remove_dir(&self.path).is_err() {
                ok = false;
            }
        } else {
            ok = false;
        }
        self.keep = true;
        ok
    }
}
impl Drop for OwnedDir {
    fn drop(&mut self) {
        let _ = self.cleanup();
    }
}
struct Collector<'a> {
    stage: Option<&'a mut OwnedDir>,
    o: &'a Options,
    header: Vec<u8>,
    header_risky: usize,
    parts: Vec<Part>,
    digests: Vec<String>,
    total: u64,
    size: u64,
    count: usize,
    hash: Sha256,
    name: String,
    escaped: usize,
    ext: &'static str,
}
impl<'a> Collector<'a> {
    fn start(&mut self, c: Option<&AtomicBool>) -> Result<()> {
        check(c)?;
        if self.parts.len() >= self.o.max_parts {
            return Err("Part count limit reached; no output published".into());
        }
        self.name = format!("part-{:06}.{}", self.parts.len() + 1, self.ext);
        self.size = 0;
        self.count = 0;
        self.hash = Sha256::new();
        if let Some(stage) = self.stage.as_mut() {
            stage.create(&self.name)?;
        }
        if self.o.bom {
            self.add(&[0xef, 0xbb, 0xbf])?;
        }
        let header = self.header.clone();
        self.add(&header)?;
        if self.o.escape_formulas {
            self.escaped += self.header_risky;
        }
        Ok(())
    }
    fn add(&mut self, data: &[u8]) -> Result<()> {
        if self.total + data.len() as u64 > MAX_TOTAL {
            return Err("Total serialized output exceeds 512 MiB".into());
        }
        if self
            .o
            .byte_budget
            .is_some_and(|b| self.size + data.len() as u64 > b)
        {
            return Err(
                "One logical record plus repeated header/BOM exceeds the target byte budget".into(),
            );
        }
        self.hash.update(data);
        self.size += data.len() as u64;
        self.total += data.len() as u64;
        if let Some(stage) = self.stage.as_mut() {
            stage.write_last(data)?;
        }
        Ok(())
    }
    fn finish(&mut self) -> Result<()> {
        if let Some(stage) = self.stage.as_mut() {
            stage.flush_last()?;
            let f = &stage.files.last().unwrap().1;
            if f.metadata().map_err(|_| "Staged file unavailable")?.len() != self.size {
                return Err("Staged output length does not match preview count".into());
            }
        }
        self.parts.push(Part {
            part: self.parts.len() + 1,
            filename: self.name.clone(),
            data_rows: self.count,
            bytes: self.size,
        });
        self.digests
            .push(format!("{:x}", self.hash.clone().finalize()));
        Ok(())
    }
}
fn process(
    source: &Path,
    o: &Options,
    stage: Option<&mut OwnedDir>,
    c: Option<&AtomicBool>,
) -> Result<Plan> {
    validate(o)?;
    let (text, encoding, signature, source_bytes) = read_source(source, o, c)?;
    let (input, output, mut notes) = detect(&text, source, o, c)?;
    let in_delim = delim(&input)?;
    let out_delim = delim(&output)?;
    let mut col = Collector {
        stage,
        o,
        header: vec![],
        header_risky: 0,
        parts: vec![],
        digests: vec![],
        total: 0,
        size: 0,
        count: 0,
        hash: Sha256::new(),
        name: String::new(),
        escaped: 0,
        ext: if output == "tab" { "tsv" } else { "csv" },
    };
    let mut n = 0usize;
    let mut data_rows = 0;
    let mut expected = 0;
    let mut ragged = 0;
    let mut formula = 0;
    records(&text, in_delim, None, c, |row| {
        check(c)?;
        n += 1;
        if n > o.max_rows {
            return Err("Record limit reached; no complete preview/export".into());
        }
        let (data, risky) = serialize(&row, out_delim, o.escape_formulas)?;
        formula += risky;
        if n == 1 {
            expected = row.len();
            if o.header {
                col.header = data;
                col.header_risky = risky;
                if row.is_empty() {
                    notes.push(
                        "First logical record is an empty header; it will be repeated as selected."
                            .into(),
                    );
                }
                col.start(c)?;
                return Ok(());
            }
            col.start(c)?;
        }
        if row.len() != expected {
            ragged += 1;
        }
        if o.rows_per_part.is_some_and(|r| col.count >= r)
            || o.byte_budget
                .is_some_and(|b| col.count > 0 && col.size + data.len() as u64 > b)
        {
            col.finish()?;
            col.start(c)?;
        }
        col.add(&data)?;
        col.count += 1;
        data_rows += 1;
        if o.escape_formulas {
            col.escaped += risky;
        }
        Ok(())
    })?;
    if n == 0 {
        return Err("Input contains no logical records".into());
    }
    col.finish()?;
    if sig(&metadata(source)?) != signature {
        return Err("Source changed during processing; retry".into());
    }
    if ragged > 0 {
        notes.push("Uneven row lengths detected; every logical field/row is kept. No cells are silently padded or truncated.".into());
    }
    if formula > 0 {
        notes.push(if o.escape_formulas{"Formula-like cells detected. Apostrophes will be added to flagged values."}else{"Formula-like cells detected and preserved by default. Treat untrusted spreadsheet data cautiously."}.into());
    }
    notes.push("Output uses UTF-8, standard double-quote escaping and CRLF record separators; logical fields are preserved except explicit formula escaping.".into());
    let report = Report {
        version: "0.2.0".into(),
        source_bytes,
        input_encoding: encoding,
        input_delimiter: input,
        output_encoding: if o.bom { "utf-8-sig" } else { "utf-8" }.into(),
        output_delimiter: output,
        header_repeated: o.header,
        records: n,
        data_rows,
        expected_columns: expected,
        ragged_data_rows: ragged,
        formula_like_source_cells: formula,
        formula_like_header_cells: col.header_risky,
        formula_cells_escaped_in_output: col.escaped,
        formula_policy: if o.escape_formulas {
            "escape"
        } else {
            "preserve"
        }
        .into(),
        split_mode: if o.rows_per_part.is_some() {
            "rows"
        } else {
            "bytes"
        }
        .into(),
        rows_per_part: o.rows_per_part,
        byte_budget: o.byte_budget,
        part_count: col.parts.len(),
        total_bytes: col.total,
        parts: col.parts,
        notes,
    };
    Ok(Plan {
        report,
        signature,
        digests: col.digests,
        options: o.clone(),
    })
}
pub fn preview(source: &Path, o: &Options, c: Option<&AtomicBool>) -> Result<Plan> {
    process(source, o, None, c)
}
fn verify(
    path: &Path,
    bytes: u64,
    digest: &str,
    owned: &File,
    c: Option<&AtomicBool>,
) -> Result<()> {
    let mut f = open_handle(path, false)?;
    if identity(&f)? != identity(owned)? {
        return Err("Output path identity changed".into());
    }
    let m = f.metadata().map_err(|_| "Unable to verify output")?;
    if m.len() != bytes {
        return Err("Output length mismatch".into());
    }
    let mut h = Sha256::new();
    let mut total = 0;
    let mut buf = vec![0; 1024 * 1024];
    loop {
        check(c)?;
        let n = f.read(&mut buf).map_err(|_| "Unable to verify output")?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > bytes {
            return Err("Output length mismatch".into());
        }
        h.update(&buf[..n]);
    }
    if total != bytes
        || format!("{:x}", h.finalize()) != digest
        || sig(&m) != sig(&f.metadata().map_err(|_| "Cannot inspect output")?)
        || identity(&open_handle(path, false)?)? != identity(owned)?
    {
        return Err("Output verification failed".into());
    }
    Ok(())
}
pub fn split(
    source: &Path,
    dest: &Path,
    o: &Options,
    expected: Option<&Plan>,
    c: Option<&AtomicBool>,
) -> Result<Report> {
    validate(o)?;
    check(c)?;
    if fs::symlink_metadata(dest).is_ok() {
        return Err(
            "Choose a new output directory; existing directories are never overwritten".into(),
        );
    }
    let parent = dest
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    if !parent.is_dir() {
        return Err("Destination parent folder must already exist".into());
    }
    let owned_expected;
    let expected = if let Some(p) = expected {
        p
    } else {
        owned_expected = preview(source, o, c)?;
        &owned_expected
    };
    if expected.options != *o || expected.signature != sig(&metadata(source)?) {
        return Err("Source or options changed since preview. Generate a new preview".into());
    }
    let stage_path = tempfile::Builder::new()
        .prefix(".dataslice-")
        .tempdir_in(parent)
        .map_err(|_| "Cannot create staging directory")?
        .keep();
    let mut stage = OwnedDir::attach(stage_path)?;
    let actual = match process(source, o, Some(&mut stage), c) {
        Ok(p) => p,
        Err(e) => {
            if !stage.cleanup() {
                return Err(format!("{e}; uncertain staging files retained"));
            }
            return Err(e);
        }
    };
    if actual.signature != expected.signature
        || actual.report != expected.report
        || actual.digests != expected.digests
    {
        let ok = stage.cleanup();
        return Err(if ok {
            "Encoded parts differ from verified preview; no output published"
        } else {
            "Preview differs; uncertain staging files retained"
        }
        .into());
    }
    check(c)?;
    fs::create_dir(dest).map_err(|_| "Cannot exclusively create destination")?;
    let mut output = OwnedDir::attach(dest.to_path_buf())?;
    let result = (|| -> Result<()> {
        for (i, p) in actual.report.parts.iter().enumerate() {
            check(c)?;
            stage.stable()?;
            let from = stage.path.join(&p.filename);
            verify(&from, p.bytes, &actual.digests[i], &stage.files[i].1, c)?;
            output.create(&p.filename)?;
            let mut f = open_handle(&from, false)?;
            if identity(&f)? != identity(&stage.files[i].1)? {
                return Err("Staged part changed".into());
            }
            let mut buffer = vec![0; 1024 * 1024];
            let mut bytes = 0;
            loop {
                check(c)?;
                let n = f.read(&mut buffer).map_err(|_| "Cannot read staged file")?;
                if n == 0 {
                    break;
                }
                bytes += n as u64;
                if bytes > p.bytes {
                    return Err("Staged part grew".into());
                }
                output.write_last(&buffer[..n])?;
            }
            output.flush_last()?;
            verify(
                &output.path.join(&p.filename),
                p.bytes,
                &actual.digests[i],
                &output.files[i].1,
                c,
            )?;
        }
        check(c)?;
        output.stable()?;
        for (i, p) in actual.report.parts.iter().enumerate() {
            verify(
                &output.path.join(&p.filename),
                p.bytes,
                &actual.digests[i],
                &output.files[i].1,
                c,
            )?;
        }
        let marker = (serde_json::to_string_pretty(&actual.report)
            .map_err(|_| "Cannot serialize report")?
            + "\n")
            .into_bytes();
        output.create("COMPLETE.json")?;
        output.write_last(&marker)?;
        output.flush_last()?;
        verify(
            &output.path.join("COMPLETE.json"),
            marker.len() as u64,
            &format!("{:x}", Sha256::digest(&marker)),
            &output.files.last().unwrap().1,
            c,
        )?;
        Ok(())
    })();
    match result {
        Ok(()) => {
            output.keep = true;
            if !stage.cleanup() {
                return Err(
                    "Output completed, but uncertain staging files retained; inspect manually"
                        .into(),
                );
            }
            Ok(actual.report)
        }
        Err(e) => {
            let a = output.cleanup();
            let b = stage.cleanup();
            if !a || !b {
                Err(format!(
                    "{e}; cleanup could not be fully verified. Incomplete folder may remain."
                ))
            } else {
                Err(e)
            }
        }
    }
}
#[cfg(test)]
mod internal_tests {
    use super::*;
    #[test]
    fn total_bound() {
        let o = Options::default();
        let mut x = Collector {
            stage: None,
            o: &o,
            header: vec![],
            header_risky: 0,
            parts: vec![],
            digests: vec![],
            total: MAX_TOTAL,
            size: 0,
            count: 0,
            hash: Sha256::new(),
            name: String::new(),
            escaped: 0,
            ext: "csv",
        };
        assert!(x.add(b"x").is_err());
    }
    #[test]
    fn verified_owned_cleanup() {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("owned");
        fs::create_dir(&p).unwrap();
        let mut owner = OwnedDir::attach(p.clone()).unwrap();
        owner.create("part").unwrap();
        owner.write_last(b"fixture").unwrap();
        owner.flush_last().unwrap();
        let ok = owner.cleanup();
        if cfg!(unix) {
            assert!(ok);
            assert!(!p.exists());
        }
    }
    #[cfg(unix)]
    #[test]
    fn foreign_replacement_retained() {
        let d = tempfile::tempdir().unwrap();
        let p = d.path().join("owned");
        fs::create_dir(&p).unwrap();
        let mut owner = OwnedDir::attach(p.clone()).unwrap();
        owner.create("part").unwrap();
        owner.write_last(b"fixture").unwrap();
        owner.flush_last().unwrap();
        fs::remove_file(p.join("part")).unwrap();
        fs::write(p.join("part"), b"FOREIGN").unwrap();
        assert!(!owner.cleanup());
        assert_eq!(fs::read(p.join("part")).unwrap(), b"FOREIGN");
    }
    #[test]
    fn digest_detects_metadata_override() {
        let d = tempfile::tempdir().unwrap();
        let src = d.path().join("source.csv");
        let dest = d.path().join("out");
        let o = Options {
            delimiter: "comma".into(),
            ..Options::default()
        };
        fs::write(&src, b"a,b\nx,y\n").unwrap();
        let mut p = preview(&src, &o, None).unwrap();
        fs::write(&src, b"a,b\nz,y\n").unwrap();
        p.signature = sig(&metadata(&src).unwrap());
        assert!(split(&src, &dest, &o, Some(&p), None)
            .unwrap_err()
            .contains("differ"));
        assert!(!dest.exists());
    }
}
