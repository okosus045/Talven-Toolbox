use serde_json::{json, Value};
use std::{
    fs::{File, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    path::Path,
};
const MAX_FILE: u64 = 512 * 1024 * 1024;
const MAX_BINS: u64 = 120;
const CHUNK_FRAMES: u64 = 8192;
#[derive(Clone, Copy, Debug, Default)]
pub struct Stats {
    pub count: u64,
    pub peak: u64,
    pub square_sum: u128,
    pub negative_rail: u64,
    pub positive_rail: u64,
}
impl Stats {
    pub fn add(&mut self, v: i64, scale: i64) {
        self.count += 1;
        let abs = v.unsigned_abs();
        self.peak = self.peak.max(abs);
        self.square_sum += u128::from(abs) * u128::from(abs);
        self.negative_rail += u64::from(v == -scale);
        self.positive_rail += u64::from(v == scale - 1);
    }
    fn merge(&mut self, o: &Self) {
        self.count += o.count;
        self.peak = self.peak.max(o.peak);
        self.square_sum += o.square_sum;
        self.negative_rail += o.negative_rail;
        self.positive_rail += o.positive_rail;
    }
    pub fn report(&self, scale: i64) -> Value {
        let peak = (self.count > 0 && self.peak > 0)
            .then(|| 20. * (self.peak as f64 / scale as f64).log10());
        let rms = (self.count > 0 && self.square_sum > 0).then(|| {
            10. * (self.square_sum as f64 / self.count as f64 / (scale as f64 * scale as f64))
                .log10()
        });
        let rails = self.positive_rail + self.negative_rail;
        json!({"samples":self.count,"peak_dbfs":peak,"rms_dbfs":rms,"rail_samples":rails,"negative_rail_samples":self.negative_rail,"positive_rail_samples":self.positive_rail,"rail_fraction":(self.count>0).then(||rails as f64/self.count as f64)})
    }
}
fn aggregate(xs: &[Stats]) -> Stats {
    let mut all = Stats::default();
    for x in xs {
        all.merge(x)
    }
    all
}
fn u16l(x: &[u8]) -> u16 {
    u16::from_le_bytes(x[..2].try_into().unwrap())
}
fn u32l(x: &[u8]) -> u32 {
    u32::from_le_bytes(x[..4].try_into().unwrap())
}
#[derive(Clone, Copy, Debug)]
struct Header {
    channels: usize,
    width: usize,
    rate: u64,
    align: u64,
    offset: u64,
    declared: u64,
    partial: bool,
}
fn header(f: &mut File, size: u64) -> Result<Header, String> {
    let mut h = [0; 12];
    f.read_exact(&mut h).map_err(|_| "Invalid RIFF/WAVE")?;
    if &h[..4] != b"RIFF" || &h[8..] != b"WAVE" {
        return Err("Expected canonical little-endian RIFF/WAVE".into());
    }
    let limit = 8 + u64::from(u32l(&h[4..8]));
    let mut pos = 12u64;
    let mut fmt = None;
    for _ in 0..4096 {
        if pos + 8 > size || pos + 8 > limit {
            break;
        }
        f.seek(SeekFrom::Start(pos))
            .map_err(|_| "Unable to read WAV")?;
        let mut ch = [0; 8];
        f.read_exact(&mut ch).map_err(|_| "Invalid chunk")?;
        let len = u64::from(u32l(&ch[4..]));
        let start = pos + 8;
        if &ch[..4] == b"fmt " {
            if fmt.is_some() || len < 16 || start + 16 > size || start + 16 > limit {
                return Err("Invalid PCM format chunk".into());
            }
            let mut b = [0; 16];
            f.read_exact(&mut b).map_err(|_| "Invalid PCM header")?;
            let tag = u16l(&b);
            let channels = u16l(&b[2..]) as usize;
            let rate = u64::from(u32l(&b[4..]));
            let br = u64::from(u32l(&b[8..]));
            let align = u64::from(u16l(&b[12..]));
            let bits = u16l(&b[14..]) as usize;
            if tag != 1 || ![8, 16, 24, 32].contains(&bits) {
                return Err("Only canonical integer PCM 8/16/24/32-bit supported".into());
            }
            let width = bits / 8;
            if !(1..=8).contains(&channels)
                || !(1..=384000).contains(&rate)
                || align != (channels * width) as u64
                || br != rate * align
            {
                return Err("Invalid PCM rate/channels/block alignment".into());
            }
            fmt = Some((channels, width, rate, align));
        } else if &ch[..4] == b"data" {
            let (channels, width, rate, align) = fmt.ok_or("PCM format chunk must precede data")?;
            return Ok(Header {
                channels,
                width,
                rate,
                align,
                offset: start,
                declared: len,
                partial: start + len > size
                    || start + len > limit
                    || len % align != 0
                    || limit > size,
            });
        }
        pos = start + len + (len & 1);
    }
    Err("Missing PCM format/data chunk or chunk limit exceeded".into())
}
pub fn decode(b: &[u8], width: usize) -> i64 {
    match width {
        1 => i64::from(b[0]) - 128,
        2 => i64::from(i16::from_le_bytes(b.try_into().unwrap())),
        3 => i64::from(i32::from_le_bytes([
            b[0],
            b[1],
            b[2],
            if b[2] & 0x80 != 0 { 255 } else { 0 },
        ])),
        4 => i64::from(i32::from_le_bytes(b.try_into().unwrap())),
        _ => 0,
    }
}
pub fn analyze(
    path: &Path,
    min: f64,
    cancel: impl Fn() -> bool,
    progress: impl Fn(u64, u64),
) -> Result<Value, String> {
    if !min.is_finite() || !(1. ..=3600.).contains(&min) {
        return Err("Minimum bin duration must be 1..3600 seconds".into());
    }
    if cancel() {
        return Err("cancelled".into());
    }
    if !path
        .extension()
        .and_then(|x| x.to_str())
        .is_some_and(|x| x.eq_ignore_ascii_case("wav") || x.eq_ignore_ascii_case("wave"))
    {
        return Err("Select a PCM WAV file".into());
    }
    let s = path.to_string_lossy();
    if s.starts_with("\\\\") || s.starts_with("//") {
        return Err("Remote paths unsupported".into());
    }
    let before = std::fs::symlink_metadata(path).map_err(|_| "Unable to access selected file")?;
    if !before.is_file()
        || before.file_type().is_symlink()
        || !(44..=MAX_FILE).contains(&before.len())
    {
        return Err("Select a regular WAV file, 44 bytes..512 MiB".into());
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if before.file_attributes() & 0x400 != 0 {
            return Err("Reparse points unsupported".into());
        }
    }
    let mut op = OpenOptions::new();
    op.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        op.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        op.custom_flags(0x00200000);
    }
    let mut f = op.open(path).map_err(|_| "Unable to open selected file")?;
    let opened = f.metadata().map_err(|_| "Unable to check selected file")?;
    if !opened.is_file()
        || opened.len() != before.len()
        || opened.modified().ok() != before.modified().ok()
    {
        return Err("File changed while opening".into());
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if (before.dev(), before.ino()) != (opened.dev(), opened.ino()) {
            return Err("File changed while opening".into());
        }
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if opened.file_attributes() & 0x400 != 0 {
            return Err("Reparse points unsupported".into());
        }
    }
    let h = header(&mut f, opened.len())?;
    let frames = h.declared / h.align;
    if frames > h.rate * 14400 {
        return Err("Duration exceeds 4 hours".into());
    }
    let bin_frames = 1u64
        .max((min * h.rate as f64).ceil() as u64)
        .max(frames.div_ceil(MAX_BINS));
    let scale = 1i64 << (h.width * 8 - 1);
    let mut total = vec![Stats::default(); h.channels];
    let mut bucket = total.clone();
    let mut bins = Vec::new();
    let mut done = 0;
    let mut bin_start = 0;
    let mut partial = h.partial;
    f.seek(SeekFrom::Start(h.offset))
        .map_err(|_| "Unable to seek PCM data")?;
    let mut buff = vec![0u8; CHUNK_FRAMES as usize * h.align as usize];
    let close_bin = |bs: u64, de: u64, b: &[Stats]| json!({"start_seconds":bs as f64/h.rate as f64,"end_seconds":de as f64/h.rate as f64,"overall":aggregate(b).report(scale),"channels":b.iter().map(|x|x.report(scale)).collect::<Vec<_>>()});
    while done < frames {
        if cancel() {
            return Err("cancelled".into());
        }
        let want = CHUNK_FRAMES
            .min(frames - done)
            .min(bin_frames - (done - bin_start));
        let limit = (want * h.align) as usize;
        let mut read = 0;
        while read < limit {
            match f.read(&mut buff[read..limit]) {
                Ok(0) => break,
                Ok(n) => read += n,
                Err(ref e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                Err(_) => return Err("Unable to read PCM data".into()),
            }
        }
        let n = read as u64 / h.align;
        if n < want || read as u64 % h.align != 0 {
            partial = true
        }
        if n == 0 {
            break;
        }
        for (i, sample) in buff[..(n * h.align) as usize]
            .chunks_exact(h.width)
            .enumerate()
        {
            let v = decode(sample, h.width);
            let ch = i % h.channels;
            total[ch].add(v, scale);
            bucket[ch].add(v, scale);
        }
        done += n;
        progress(done, frames);
        if done - bin_start == bin_frames {
            bins.push(close_bin(bin_start, done, &bucket));
            bucket.fill(Stats::default());
            bin_start = done;
        }
        if n < want {
            break;
        }
    }
    if done > bin_start {
        bins.push(close_bin(bin_start, done, &bucket))
    }
    let after = f.metadata().map_err(|_| "File changed during analysis")?;
    if after.len() != opened.len() || after.modified().ok() != opened.modified().ok() {
        return Err("File changed during analysis".into());
    }
    if cancel() {
        return Err("cancelled".into());
    }
    let channels: Vec<_> = total
        .iter()
        .enumerate()
        .map(|(i, x)| {
            let mut v = x.report(scale);
            v["channel"] = json!(i + 1);
            v
        })
        .collect();
    Ok(
        json!({"schema":1,"kind":"pcm_wav_level_summary","format":{"channels":h.channels,"sample_rate_hz":h.rate,"sample_bits":h.width*8,"declared_frames":frames,"analyzed_frames":done,"declared_duration_seconds":frames as f64/h.rate as f64,"analyzed_duration_seconds":done as f64/h.rate as f64,"file_bytes":opened.len()},"complete":!partial&&done==frames,"bin_seconds":bin_frames as f64/h.rate as f64,"overall":aggregate(&total).report(scale),"channels":channels,"bins":bins,"notes":["Integer PCM sample peak and RMS in dBFS, normalized by 2^(bits−1). Null means silence/no sample (never invented zero dBFS).","Rail samples are values at digital minimum/maximum; they can suggest clipping but do not prove distortion.","Sample peak only, not true intersample peak, LUFS, perceived loudness, noise or frequency analysis.","Time bins are aggregate level statistics (normally at least 1 second, max 120), not waveform, phase, pitch, playback or reconstructable audio.","Incomplete/truncated input statistics cover analyzed frames only. No audio sample data, filenames, paths, recordings or network output."]}),
    )
}
pub fn fmt(v: &Value) -> String {
    v.as_f64()
        .map(|x| format!("{x:.2} dBFS"))
        .unwrap_or("−∞ / n/a".into())
}
pub fn describe(r: &Value) -> String {
    let f = &r["format"];
    let a = &r["overall"];
    let mut lines = vec![
        format!(
            "{}ch • {} Hz • {}-bit PCM • {:.3}s measured",
            f["channels"],
            f["sample_rate_hz"],
            f["sample_bits"],
            f["analyzed_duration_seconds"].as_f64().unwrap()
        ),
        if r["complete"] == true {
            "COMPLETE".into()
        } else {
            "INCOMPLETE — partial analyzed frames only".into()
        },
        format!(
            "Overall: peak {} | RMS {} | rail samples {}/{}",
            fmt(&a["peak_dbfs"]),
            fmt(&a["rms_dbfs"]),
            a["rail_samples"],
            a["samples"]
        ),
    ];
    for ch in r["channels"].as_array().unwrap() {
        lines.push(format!(
            "Channel {}: peak {} | RMS {} | rails {}/{}",
            ch["channel"],
            fmt(&ch["peak_dbfs"]),
            fmt(&ch["rms_dbfs"]),
            ch["rail_samples"],
            ch["samples"]
        ))
    }
    lines.push(format!(
        "{} aggregate time bins; no audio samples exported.",
        r["bins"].as_array().unwrap().len()
    ));
    lines.join("\n")
}
pub fn save(path: &Path, r: &Value) -> Result<(), String> {
    let s = path.to_string_lossy();
    if s.starts_with("\\\\") || s.starts_with("//") {
        return Err("Remote paths unsupported".into());
    }
    let b = serde_json::to_vec_pretty(r).map_err(|_| "Invalid report")?;
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "Destination exists or cannot be created")?;
    f.write_all(&b)
        .and_then(|_| f.write_all(b"\n"))
        .and_then(|_| f.sync_all())
        .map_err(|_| "Export incomplete; new file may remain".into())
}
