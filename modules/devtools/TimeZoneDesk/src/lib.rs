use chrono::{
    DateTime, Datelike, Days, Duration, LocalResult, NaiveDate, NaiveDateTime, NaiveTime, Offset,
    TimeZone, Utc,
};
use chrono_tz::{Tz, TZ_VARIANTS};
use serde_json::{json, Value};
use std::{collections::HashSet, fs::OpenOptions, io::Write, path::Path};
pub fn zones() -> Vec<&'static str> {
    let mut a = TZ_VARIANTS.iter().map(|z| z.name()).collect::<Vec<_>>();
    a.sort_unstable();
    a
}
pub fn get_zone(s: &str) -> Result<Tz, String> {
    if s.is_empty() || s.len() > 100 {
        return Err("invalid IANA timezone".into());
    }
    s.parse::<Tz>()
        .map_err(|_| format!("IANA zone unavailable: {s}. Check bundled timezone database."))
}
pub fn parse_date(s: &str) -> Result<NaiveDate, String> {
    if s.len() != 10
        || s.as_bytes()[4] != b'-'
        || s.as_bytes()[7] != b'-'
        || s.bytes()
            .enumerate()
            .any(|(i, b)| i != 4 && i != 7 && !b.is_ascii_digit())
    {
        return Err("date must be YYYY-MM-DD".into());
    }
    let d = NaiveDate::parse_from_str(s, "%Y-%m-%d").map_err(|_| "invalid calendar date")?;
    if !(1900..=2100).contains(&d.year()) {
        return Err("date year must be 1900..2100".into());
    }
    Ok(d)
}
pub fn parse_clock(s: &str) -> Result<NaiveTime, String> {
    if s.len() != 5
        || s.as_bytes()[2] != b':'
        || s.bytes()
            .enumerate()
            .any(|(i, b)| i != 2 && !b.is_ascii_digit())
    {
        return Err("time must be HH:MM".into());
    }
    NaiveTime::parse_from_str(s, "%H:%M").map_err(|_| "invalid 24-hour time".into())
}
pub fn resolve_local(local: NaiveDateTime, zone: Tz) -> Vec<DateTime<Utc>> {
    let mut result = match zone.from_local_datetime(&local) {
        LocalResult::None => vec![],
        LocalResult::Single(t) => vec![t.with_timezone(&Utc)],
        LocalResult::Ambiguous(a, b) => vec![a.with_timezone(&Utc), b.with_timezone(&Utc)],
    };
    result.retain(|d| d.with_timezone(&zone).naive_local() == local);
    result.sort_unstable();
    result.dedup();
    result
}
pub fn iso<T: TimeZone>(d: DateTime<T>) -> String
where
    T::Offset: std::fmt::Display,
{
    let offset = d.offset().fix().local_minus_utc();
    let o = offset.unsigned_abs();
    let sign = if offset < 0 { '-' } else { '+' };
    let mut s = format!(
        "{}{sign}{:02}:{:02}",
        d.naive_local().format("%Y-%m-%dT%H:%M:%S"),
        o / 3600,
        o / 60 % 60
    );
    if o % 60 != 0 {
        s += &format!(":{:02}", o % 60)
    }
    s
}
pub fn convert(
    source: &str,
    day: &str,
    clock: &str,
    targets: &[String],
    choice: Option<&str>,
) -> Result<Value, String> {
    if !matches!(choice, None | Some("earlier") | Some("later")) {
        return Err("choice must be earlier or later".into());
    }
    let d = parse_date(day)?;
    let c = parse_clock(clock)?;
    let src = get_zone(source)?;
    if !(1..=30).contains(&targets.len()) {
        return Err("select 1..30 target zones".into());
    }
    let mut seen = HashSet::new();
    let names = std::iter::once(source)
        .chain(targets.iter().map(String::as_str))
        .filter(|n| seen.insert(*n))
        .map(|n| Ok((n, get_zone(n)?)))
        .collect::<Result<Vec<_>, String>>()?;
    let local = d.and_time(c);
    let candidates = resolve_local(local, src);
    let rows=candidates.iter().enumerate().map(|(i,u)|json!({"choice":if i==0{"earlier"}else{"later"},"utc":iso(*u),"zones":names.iter().map(|(n,z)|json!({"zone":n,"local":iso(u.with_timezone(z))})).collect::<Vec<_>>()})).collect::<Vec<_>>();
    let (status, message, selected) = if rows.is_empty() {
        (
            "nonexistent",
            "This local time does not exist due to a timezone transition. Select another time.",
            None,
        )
    } else if rows.len() > 1 && choice.is_none() {
        ("ambiguous","This local time occurs twice. Select earlier or later before choosing a single instant.",None)
    } else {
        (
            "resolved",
            if rows.len() == 1 {
                "One UTC instant."
            } else {
                "Ambiguous time explicitly resolved using selected occurrence."
            },
            rows.get(if choice == Some("later") {
                rows.len() - 1
            } else {
                0
            })
            .cloned(),
        )
    };
    Ok(
        json!({"kind":"conversion","source":source,"requested_local":local.format("%Y-%m-%dT%H:%M").to_string(),"status":status,"message":message,"choices":rows,"selected":selected}),
    )
}
#[derive(Clone, Debug)]
pub struct WorkRule {
    pub name: String,
    pub zone: Tz,
    pub start: NaiveTime,
    pub end: NaiveTime,
    pub weekdays_only: bool,
}
pub fn parse_rule(s: &str, weekdays: bool) -> Result<WorkRule, String> {
    let (name, times) = s
        .split_once('=')
        .ok_or("work rule must be Zone=HH:MM-HH:MM")?;
    let (a, b) = times
        .split_once('-')
        .ok_or("work rule must be Zone=HH:MM-HH:MM")?;
    let start = parse_clock(a.trim())?;
    let end = parse_clock(b.trim())?;
    if start == end {
        return Err("work start and end must differ".into());
    }
    Ok(WorkRule {
        name: name.trim().into(),
        zone: get_zone(name.trim())?,
        start,
        end,
        weekdays_only: weekdays,
    })
}
type Instant = DateTime<Utc>;
pub type Interval = (Instant, Instant);
pub fn merged(mut intervals: Vec<Interval>) -> Vec<Interval> {
    intervals.sort_unstable();
    let mut result: Vec<Interval> = vec![];
    for (a, b) in intervals {
        if a >= b {
            continue;
        }
        if let Some(last) = result.last_mut() {
            if a <= last.1 {
                last.1 = last.1.max(b);
                continue;
            }
        }
        result.push((a, b))
    }
    result
}
pub fn intersect(a: &[Interval], b: &[Interval]) -> Vec<Interval> {
    let (mut i, mut j) = (0, 0);
    let mut out = vec![];
    while i < a.len() && j < b.len() {
        let begin = a[i].0.max(b[j].0);
        let end = a[i].1.min(b[j].1);
        if begin < end {
            out.push((begin, end))
        }
        if a[i].1 <= b[j].1 {
            i += 1
        } else {
            j += 1
        }
    }
    merged(out)
}
// Gap assignments are not valid instants. Estimate only the old/new offsets
// from nearest valid wall minutes, solely to decide whether to warn.
fn rough(local: NaiveDateTime, z: Tz, valid: &[Instant]) -> Vec<Instant> {
    if !valid.is_empty() {
        return valid.to_vec();
    }
    let mut out = vec![];
    for sign in [-1, 1] {
        for step in 1..=2880 {
            let nearby = local + Duration::minutes(sign * step);
            let offsets = resolve_local(nearby, z);
            if !offsets.is_empty() {
                for u in offsets {
                    let off = u.with_timezone(&z).offset().fix().local_minus_utc();
                    out.push((local - Duration::seconds(off as i64)).and_utc());
                }
                break;
            }
        }
    }
    if out.is_empty() {
        out.push((local - Duration::days(1)).and_utc());
        out.push((local + Duration::days(1)).and_utc());
    }
    out
}
pub fn overlap(source: &str, day: &str, rules: &[WorkRule], min: u32) -> Result<Value, String> {
    let day = parse_date(day)?;
    if !(1..=30).contains(&rules.len()) {
        return Err("select 1..30 work-hour rules".into());
    }
    if !(1..=1440).contains(&min) {
        return Err("minimum meeting length must be 1..1440 minutes".into());
    }
    let mut names = HashSet::new();
    if rules.iter().any(|r| !names.insert(&r.name)) {
        return Err("each work rule must have a distinct timezone".into());
    }
    let src = get_zone(source)?;
    let next = day.checked_add_days(Days::new(1)).unwrap();
    let zero = NaiveTime::from_hms_opt(0, 0, 0).unwrap();
    let starts = resolve_local(day.and_time(zero), src);
    let ends = resolve_local(next.and_time(zero), src);
    let mut result = json!({"kind":"work_overlap","source":source,"date":day.to_string(),"minimum_minutes":min,"coverage_complete":true,"utc_window":null,"windows":[],"warnings":[],"rules":rules.iter().map(|r|json!({"zone":r.name,"start":r.start.format("%H:%M").to_string(),"end":r.end.format("%H:%M").to_string(),"weekdays_only":r.weekdays_only})).collect::<Vec<_>>()});
    if starts.len() != 1 || ends.len() != 1 || starts[0] >= ends[0] {
        result["coverage_complete"] = json!(false);
        result["warnings"] =
            json!(["Source local day boundary is ambiguous or nonexistent; no overlap inferred."]);
        return Ok(result);
    }
    let (begin, end) = (starts[0], ends[0]);
    result["utc_window"] = json!([iso(begin), iso(end)]);
    let mut common = vec![(begin, end)];
    let mut warnings = vec![];
    for r in rules {
        let mut current = begin
            .with_timezone(&r.zone)
            .date_naive()
            .pred_opt()
            .unwrap();
        let last = end.with_timezone(&r.zone).date_naive();
        if (last - current).num_days() > 5 {
            return Err("unexpected timezone date range".into());
        }
        let mut intervals = vec![];
        while current <= last {
            if !r.weekdays_only || current.weekday().num_days_from_monday() < 5 {
                let stop = if r.end < r.start {
                    current.succ_opt().unwrap()
                } else {
                    current
                };
                let sa = resolve_local(current.and_time(r.start), r.zone);
                let ea = resolve_local(stop.and_time(r.end), r.zone);
                if sa.len() != 1 || ea.len() != 1 {
                    if rough(current.and_time(r.start), r.zone, &sa)
                        .into_iter()
                        .min()
                        .unwrap()
                        < end
                        && rough(stop.and_time(r.end), r.zone, &ea)
                            .into_iter()
                            .max()
                            .unwrap()
                            > begin
                    {
                        warnings.push(format!(
                            "{}, {}: work boundary ambiguous/nonexistent; window omitted.",
                            r.name, current
                        ));
                    }
                } else if sa[0] >= ea[0] {
                    warnings.push(format!(
                        "{}, {}: work interval resolves to nonpositive length; omitted.",
                        r.name, current
                    ));
                } else {
                    let a = begin.max(sa[0]);
                    let b = end.min(ea[0]);
                    if a < b {
                        intervals.push((a, b))
                    }
                }
            }
            current = current.succ_opt().unwrap();
        }
        common = intersect(&common, &merged(intervals));
    }
    let windows=common.iter().filter_map(|(a,b)|{let seconds=(*b-*a).num_seconds();if seconds<(min as i64)*60{return None}Some(json!({"utc_start":iso(*a),"utc_end":iso(*b),"minutes":seconds as f64/60.0,"local":rules.iter().map(|r|json!({"zone":r.name,"start":iso(a.with_timezone(&r.zone)),"end":iso(b.with_timezone(&r.zone))})).collect::<Vec<_>>() }))}).collect::<Vec<_>>();
    result["coverage_complete"] = json!(warnings.is_empty());
    result["warnings"] = json!(warnings);
    result["windows"] = json!(windows);
    Ok(result)
}
fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}
pub fn conversion_text(r: &Value) -> String {
    let mut text = format!(
        "Conversion: {} in {}\n{}",
        s(&r["requested_local"]),
        s(&r["source"]),
        s(&r["message"])
    );
    let rows = if !r["selected"].is_null() {
        vec![&r["selected"]]
    } else {
        r["choices"].as_array().unwrap().iter().collect()
    };
    for row in rows {
        text += &format!(
            "\n{}: UTC {}",
            s(&row["choice"]).to_uppercase(),
            s(&row["utc"])
        );
        for x in row["zones"].as_array().unwrap() {
            text += &format!("\n  {}: {}", s(&x["zone"]), s(&x["local"]));
        }
    }
    text
}
pub fn overlap_text(r: &Value) -> String {
    let complete = r["coverage_complete"] == true;
    let mut text = format!(
        "Work overlap for {} in {}\nComplete boundary coverage: {}\nRules: {}",
        s(&r["date"]),
        s(&r["source"]),
        if complete { "yes" } else { "NO" },
        r["rules"]
            .as_array()
            .unwrap()
            .iter()
            .map(|x| format!(
                "{} {}–{}{}",
                s(&x["zone"]),
                s(&x["start"]),
                s(&x["end"]),
                if x["weekdays_only"] == true {
                    " weekday starts only"
                } else {
                    " daily"
                }
            ))
            .collect::<Vec<_>>()
            .join(", ")
    );
    if let Some(u) = r["utc_window"].as_array() {
        text += &format!("\nSource day in UTC: {} → {}", s(&u[0]), s(&u[1]));
    }
    for (i, w) in r["windows"].as_array().unwrap().iter().enumerate() {
        let n = w["minutes"].as_f64().unwrap();
        let places = (5 - n.log10().floor() as i32).max(0) as usize;
        let formatted = format!("{n:.places$}");
        let shown = if places > 0 {
            formatted.trim_end_matches('0').trim_end_matches('.')
        } else {
            &formatted
        };
        text += &format!(
            "\n{}. UTC {} → {} ({shown} minutes)",
            i + 1,
            s(&w["utc_start"]),
            s(&w["utc_end"])
        );
        for q in w["local"].as_array().unwrap() {
            text += &format!(
                "\n   {}: {} → {}",
                s(&q["zone"]),
                s(&q["start"]),
                s(&q["end"])
            );
        }
    }
    if r["windows"].as_array().unwrap().is_empty() {
        text += "\nNo qualifying resolved windows.";
        if !complete {
            text += " Coverage is incomplete; absence is not confirmed."
        }
    }
    for w in r["warnings"].as_array().unwrap() {
        text += &format!("\nWARNING: {}", s(w));
    }
    text
}
pub fn write_text(s: &str, p: &Path) -> Result<(), String> {
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)
        .map_err(|e| e.to_string())?
        .write_all(format!("{s}\n").as_bytes())
        .map_err(|e| e.to_string())
}
