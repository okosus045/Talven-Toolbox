use chrono::{
    DateTime, Datelike, Duration, FixedOffset, LocalResult, NaiveDate, NaiveDateTime, Offset,
    TimeZone, Timelike, Utc,
};
use chrono_tz::Tz;
use regex::Regex;
use serde_json::{json, Value};
use std::{
    collections::{BTreeSet, BinaryHeap},
    fs::OpenOptions,
    io::Write,
    path::Path,
    sync::OnceLock,
};
pub const MAX_COUNT: usize = 1000;
pub const MAX_HORIZON: i64 = 3660;
const MAX_ORDINAL: i32 = 3652059;
const DAY_US: i64 = 86_400_000_000;
pub const FIELDS: [&str; 5] = ["minute", "hour", "day_of_month", "month", "day_of_week"];
#[derive(Clone, Debug)]
pub struct Field {
    pub values: Vec<u32>,
    pub starts_with_star: bool,
}
#[derive(Clone, Debug)]
pub struct Cron {
    pub expression: String,
    pub fields: [Field; 5],
}
impl Cron {
    pub fn day_rule(&self) -> &'static str {
        if self.fields[2].starts_with_star || self.fields[4].starts_with_star {
            "and_if_either_starts_star"
        } else {
            "or_if_both_restricted"
        }
    }
    pub fn date_matches(&self, d: NaiveDate) -> bool {
        if !self.fields[3].values.contains(&d.month()) {
            return false;
        }
        let a = self.fields[2].values.contains(&d.day());
        let b = self.fields[4]
            .values
            .contains(&d.weekday().num_days_from_sunday());
        if self.day_rule() == "and_if_either_starts_star" {
            a && b
        } else {
            a || b
        }
    }
    pub fn data(&self) -> Value {
        let fields = FIELDS
            .iter()
            .zip(&self.fields)
            .map(|(name, f)| {
                (
                    name.to_string(),
                    json!({"values":f.values,"starts_with_star":f.starts_with_star}),
                )
            })
            .collect::<serde_json::Map<_, _>>();
        json!({"expression":self.expression,"fields":fields,"day_rule":self.day_rule(),"sunday_numbers":"0 and 7 normalize to 0"})
    }
}
const MONTHS: [&str; 12] = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
];
const DOW: [&str; 7] = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
fn digits(s: &str) -> bool {
    !s.is_empty() && s.len() <= 3 && s.bytes().all(|b| b.is_ascii_digit())
}
pub fn parse_field(text: &str, index: usize) -> Result<Field, String> {
    let (lo, hi) = match index {
        0 => (0, 59),
        1 => (0, 23),
        2 => (1, 31),
        3 => (1, 12),
        4 => (0, 7),
        _ => return Err("Invalid field index".into()),
    };
    let field = FIELDS[index];
    let scalar = |s: &str| -> Result<u32, String> {
        let upper = s.to_ascii_uppercase();
        let named = if index == 3 {
            MONTHS
                .iter()
                .position(|x| *x == upper)
                .map(|i| i as u32 + 1)
        } else if index == 4 {
            DOW.iter().position(|x| *x == upper).map(|i| i as u32)
        } else {
            None
        };
        if let Some(n) = named {
            return Ok(n);
        }
        if !digits(s) {
            return Err(format!("Invalid {field} value"));
        }
        let n = s.parse::<u32>().unwrap();
        if !(lo..=hi).contains(&n) {
            return Err(format!("{field} must be {lo}–{hi}"));
        }
        Ok(n)
    };
    if text.is_empty() || text.len() > 120 {
        return Err(format!("Invalid {field} field"));
    }
    let parts = text.split(',').collect::<Vec<_>>();
    if parts.len() > 60
        || parts.iter().any(|p| p.is_empty())
        || parts.len() > 1 && parts.iter().any(|p| p.contains('*'))
    {
        return Err(format!("Invalid {field} list"));
    }
    let mut set = BTreeSet::new();
    for part in parts {
        let (base, step) = if let Some((a, b)) = part.split_once('/') {
            if !digits(b) {
                return Err(format!("Invalid {field} step"));
            }
            let step = b.parse::<u32>().unwrap();
            if !(1..=hi - lo + 1).contains(&step) {
                return Err(format!("Invalid {field} step width"));
            }
            (a, Some(step))
        } else {
            (part, None)
        };
        let (a, b) = if base == "*" {
            (lo, hi)
        } else if let Some((a, b)) = base.split_once('-') {
            let (a, b) = (scalar(a)?, scalar(b)?);
            if a > b {
                return Err(format!("Descending {field} ranges are unsupported"));
            }
            (a, b)
        } else {
            if step.is_some() {
                return Err(format!("{field}: steps require * or an explicit range"));
            }
            let a = scalar(base)?;
            (a, a)
        };
        for v in (a..=b).step_by(step.unwrap_or(1) as usize) {
            set.insert(if index == 4 && v == 7 { 0 } else { v });
        }
    }
    Ok(Field {
        values: set.into_iter().collect(),
        starts_with_star: text.starts_with('*'),
    })
}
pub fn parse_cron(s: &str) -> Result<Cron, String> {
    if s.chars().count() > 256 {
        return Err("Cron expression too long".into());
    }
    let f = s.split_whitespace().collect::<Vec<_>>();
    if f.len() != 5 {
        return Err("Exactly five fields required: minute hour day-of-month month day-of-week; no command or seconds field".into());
    }
    let fields = f
        .iter()
        .enumerate()
        .map(|(i, x)| parse_field(x, i))
        .collect::<Result<Vec<_>, _>>()?
        .try_into()
        .map_err(|_| "Invalid field count")?;
    Ok(Cron {
        expression: f.join(" "),
        fields,
    })
}
pub fn load_zone(s: &str) -> Result<Tz, String> {
    if s.len() > 128 || s.is_empty() {
        return Err("Explicit IANA timezone required, e.g. UTC or Europe/Berlin".into());
    }
    s.parse::<Tz>().map_err(|_| {
        "IANA timezone unavailable. Verify its name or bundled timezone database.".into()
    })
}
pub fn wall_instants(local: NaiveDateTime, z: Tz) -> Vec<(DateTime<Utc>, DateTime<Tz>)> {
    let mut a = match z.from_local_datetime(&local) {
        LocalResult::None => vec![],
        LocalResult::Single(t) => vec![t],
        LocalResult::Ambiguous(a, b) => vec![a, b],
    };
    a.retain(|d| {
        let utc = d.with_timezone(&Utc);
        (1..=9999).contains(&utc.year()) && utc.with_timezone(&z).naive_local() == local
    });
    a.sort_by_key(|d| d.with_timezone(&Utc));
    a.dedup_by_key(|d| d.with_timezone(&Utc));
    a.into_iter().map(|d| (d.with_timezone(&Utc), d)).collect()
}
pub fn iso<T: TimeZone>(d: DateTime<T>) -> String
where
    T::Offset: std::fmt::Display,
{
    let o = d.offset().fix().local_minus_utc();
    let v = o.unsigned_abs();
    let sign = if o < 0 { '-' } else { '+' };
    let local = d.naive_local();
    let mut s = local.format("%Y-%m-%dT%H:%M:%S").to_string();
    let micro = local.and_utc().timestamp_subsec_micros();
    if micro != 0 {
        s += &format!(".{micro:06}")
    }
    s += &format!("{sign}{:02}:{:02}", v / 3600, v / 60 % 60);
    if v % 60 != 0 {
        s += &format!(":{:02}", v % 60)
    }
    s
}
pub fn parse_start(s: &str, z: Tz, fold: Option<u8>) -> Result<DateTime<Utc>, String> {
    if fold.is_some_and(|x| x > 1) {
        return Err("Fold must be 0 (earlier) or 1 (later)".into());
    }
    static PAT: OnceLock<Regex> = OnceLock::new();
    let p=PAT.get_or_init(||Regex::new(r"^([0-9]{4}-[0-9]{2}-[0-9]{2})[T ]([0-9]{2}:[0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,6}))?)?(Z|[+-][0-9]{2}:[0-9]{2})?\z").unwrap());
    let c = p
        .captures(s)
        .ok_or("Start must be ISO YYYY-MM-DDTHH:MM[:SS][offset]")?;
    let d = NaiveDate::parse_from_str(&c[1], "%Y-%m-%d").map_err(|_| "Invalid start date/time")?;
    if !(1..=9999).contains(&d.year()) {
        return Err("Invalid start date/time".into());
    }
    let t =
        chrono::NaiveTime::parse_from_str(&c[2], "%H:%M").map_err(|_| "Invalid start date/time")?;
    let second = c.get(3).map_or(0, |x| x.as_str().parse::<u32>().unwrap());
    let micros = c
        .get(4)
        .map_or(0, |x| format!("{:0<6}", x.as_str()).parse::<u32>().unwrap());
    let local = d
        .and_hms_micro_opt(t.hour(), t.minute(), second, micros)
        .ok_or("Invalid start date/time")?;
    if let Some(offset) = c.get(5) {
        if fold.is_some() {
            return Err("Explicit start offset already determines the instant; omit fold".into());
        }
        let s = offset.as_str();
        let seconds = if s == "Z" {
            0
        } else {
            let h = s[1..3].parse::<i32>().unwrap();
            let m = s[4..6].parse::<i32>().unwrap();
            if h >= 24 || m >= 60 {
                return Err("Invalid start date/time".into());
            }
            (h * 3600 + m * 60) * if s.starts_with('-') { -1 } else { 1 }
        };
        let f = FixedOffset::east_opt(seconds).ok_or("Invalid start date/time")?;
        let u = f
            .from_local_datetime(&local)
            .single()
            .ok_or("Start instant outside supported date range")?
            .with_timezone(&Utc);
        if !(1..=9999).contains(&u.year()) || !(1..=9999).contains(&u.with_timezone(&z).year()) {
            return Err("Start instant outside supported date range".into());
        }
        return Ok(u);
    }
    let v = wall_instants(local, z);
    if v.is_empty() {
        return Err("Local start time is skipped/nonexistent in this timezone; enter a valid time or explicit offset".into());
    }
    if v.len() > 1 && fold.is_none() {
        return Err("Local start time is ambiguous (repeated by timezone transition); specify fold 0 or 1, or an explicit offset".into());
    }
    Ok(v[if v.len() == 1 {
        0
    } else {
        fold.unwrap() as usize
    }]
    .0)
}
fn idx(d: DateTime<Utc>) -> i64 {
    (d.date_naive().num_days_from_ce() as i64 - 1) * DAY_US
        + d.num_seconds_from_midnight() as i64 * 1_000_000
        + d.timestamp_subsec_micros() as i64
}
pub fn find_next(
    cron: &Cron,
    z: Tz,
    start: DateTime<Utc>,
    count: usize,
    horizon: i64,
    inclusive: bool,
    cancel: impl Fn() -> bool,
    progress: impl Fn(usize, usize),
) -> Result<Value, String> {
    if !(1..=MAX_COUNT).contains(&count) {
        return Err("Next count must be 1–1000".into());
    }
    if !(1..=MAX_HORIZON).contains(&horizon) {
        return Err("Horizon must be 1–3660 elapsed days".into());
    }
    if !(1..=9999).contains(&start.year()) || !(1..=9999).contains(&start.with_timezone(&z).year())
    {
        return Err("Start outside supported date range".into());
    }
    let max = NaiveDate::from_ymd_opt(9999, 12, 31)
        .unwrap()
        .and_hms_micro_opt(23, 59, 59, 999999)
        .unwrap()
        .and_utc();
    let limit = start
        .checked_add_signed(Duration::days(horizon))
        .unwrap_or(max)
        .min(max);
    let first = (start.date_naive().num_days_from_ce() - 1).max(1);
    let last = (limit.date_naive().num_days_from_ce() + 1).min(MAX_ORDINAL);
    let mut heap: BinaryHeap<(i64, DateTime<Utc>, DateTime<Tz>, bool, usize)> = BinaryHeap::new();
    let (mut examined, mut checked, mut skipped, mut ambiguous) = (0usize, 0usize, 0usize, 0usize);
    for ordinal in first..=last {
        if cancel() {
            return Err("Cancelled".into());
        }
        if heap.len() >= count && (ordinal as i64 - 2) * DAY_US > heap.peek().unwrap().0 {
            break;
        }
        let day = NaiveDate::from_num_days_from_ce_opt(ordinal).unwrap();
        examined += 1;
        if examined % 32 == 0 {
            progress(examined, (last - first + 1) as usize)
        }
        if !cron.date_matches(day) {
            continue;
        }
        for h in &cron.fields[1].values {
            for m in &cron.fields[0].values {
                if checked % 128 == 0 && cancel() {
                    return Err("Cancelled".into());
                }
                checked += 1;
                let vs = wall_instants(day.and_hms_opt(*h, *m, 0).unwrap(), z);
                let repeated = vs.len() > 1;
                if vs.is_empty() {
                    skipped += 1;
                    continue;
                }
                if repeated {
                    ambiguous += 1
                }
                for (fold, (u, local)) in vs.into_iter().enumerate() {
                    if u < start || !inclusive && u == start || u > limit {
                        continue;
                    }
                    let i = idx(u);
                    let item = (i, u, local, repeated, fold);
                    if heap.len() < count {
                        heap.push(item)
                    } else if i < heap.peek().unwrap().0 {
                        heap.pop();
                        heap.push(item)
                    }
                }
            }
        }
    }
    if cancel() {
        return Err("Cancelled".into());
    }
    let mut sorted = heap.into_vec();
    sorted.sort_by_key(|x| x.0);
    let occurrences=sorted.into_iter().map(|(_,u,l,repeated,fold)|json!({"utc":iso(u),"local":iso(l),"fold":fold,"ambiguous_wall_time":repeated,"abbreviation":l.format("%Z").to_string()})).collect::<Vec<_>>();
    let mut result = cron.data();
    let obj = result.as_object_mut().unwrap();
    obj.extend(json!({"schema":1,"timezone":z.name(),"start_utc":iso(start),"start_local":iso(start.with_timezone(&z)),"inclusive_start":inclusive,"horizon_days":horizon,"requested_count":count,"search_exhausted":occurrences.len()<count,"occurrences":occurrences,"examined_dates":examined,"checked_wall_minutes":checked,"skipped_wall_minutes_checked":skipped,"ambiguous_wall_minutes_checked":ambiguous,"dst_policy":"Exact local wall-minute instants: nonexistent wall times omitted; both distinct instants of repeated times included. Daemon behavior may differ. Counters describe checked dates, not all times in horizon.","note":"Offline calculation only; no task scheduled or executed."}).as_object().unwrap().clone());
    Ok(result)
}
pub fn export_new(p: &Path, v: &Value) -> Result<(), String> {
    let data = serde_json::to_string_pretty(v).map_err(|e| e.to_string())? + "\n";
    OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(p)
        .map_err(|e| e.to_string())?
        .write_all(data.as_bytes())
        .map_err(|e| e.to_string())
}
pub fn describe(c: &Cron, lang: &str) -> String {
    let ru = lang == "ru";
    let t = |a, b| if ru { b } else { a };
    let minute = &c.fields[0].values;
    let hour = &c.fields[1].values;
    let nums = |v: &Vec<u32>| {
        v.iter()
            .map(|n| format!("{n:02}"))
            .collect::<Vec<_>>()
            .join(", ")
    };
    let timing = if minute.len() == 60 && hour.len() == 24 {
        t("Every minute", "Каждую минуту").into()
    } else if minute.len() == 1 && hour.len() == 1 {
        format!("{}{:02}:{:02}", t("At ", "В "), hour[0], minute[0])
    } else if hour.len() == 24 {
        format!(
            "{}{}",
            t("Every hour at minute(s) ", "Каждый час в минуты "),
            nums(minute)
        )
    } else if minute.len() == 60 {
        format!(
            "{}{}",
            t("Every minute of hour(s) ", "Каждую минуту в часы "),
            nums(hour)
        )
    } else {
        format!(
            "{}{}{}{}",
            t("At minute(s) ", "В минуты "),
            nums(minute),
            t(" of hour(s) ", " часов "),
            nums(hour)
        )
    };
    const M_EN: [&str; 12] = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ];
    const M_RU: [&str; 12] = [
        "янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек",
    ];
    const D_EN: [&str; 7] = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const D_RU: [&str; 7] = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];
    let month = if c.fields[3].values.len() == 12 {
        t("all months", "все месяцы").into()
    } else {
        c.fields[3]
            .values
            .iter()
            .map(|x| {
                if ru {
                    M_RU[*x as usize - 1]
                } else {
                    M_EN[*x as usize - 1]
                }
            })
            .collect::<Vec<_>>()
            .join(", ")
    };
    let dom = if c.fields[2].values.len() == 31 {
        t("all calendar day numbers", "все числа месяца").into()
    } else {
        c.fields[2]
            .values
            .iter()
            .map(u32::to_string)
            .collect::<Vec<_>>()
            .join(", ")
    };
    let dow = if c.fields[4].values.len() == 7 {
        t("all weekdays", "все дни недели").into()
    } else {
        c.fields[4]
            .values
            .iter()
            .map(|x| {
                if ru {
                    D_RU[*x as usize]
                } else {
                    D_EN[*x as usize]
                }
            })
            .collect::<Vec<_>>()
            .join(", ")
    };
    let rule = if c.day_rule() == "and_if_either_starts_star" {
        t("DOM and DOW are combined with AND when either field syntactically begins with * (including */step).","DOM и DOW объединяются И, если хотя бы одно поле синтаксически начинается с * (включая */шаг).")
    } else {
        t(
            "DOM and DOW are combined with OR when neither field begins with * (Vixie-style).",
            "DOM и DOW объединяются ИЛИ, если ни одно поле не начинается с * (логика Vixie).",
        )
    };
    [
        c.expression.clone(),
        timing,
        format!("{}{}", t("Months: ", "Месяцы: "), month),
        format!("{}{}", t("Day of month: ", "Числа месяца: "), dom),
        format!("{}{}", t("Day of week: ", "Дни недели: "), dow),
        rule.into(),
        t(
            "Sunday 0 and 7 are equivalent.",
            "Воскресенье 0 и 7 равнозначны.",
        )
        .into(),
    ]
    .join("\n")
}
pub fn result_text(c: &Cron, v: &Value, lang: &str) -> String {
    let ru = lang == "ru";
    let t = |a, b| if ru { b } else { a };
    let occurrences = v["occurrences"].as_array().unwrap();
    let mut lines = vec![
        describe(c, lang),
        String::new(),
        format!(
            "{}{}",
            t("Timezone: ", "Часовой пояс: "),
            v["timezone"].as_str().unwrap()
        ),
        format!(
            "{}{}",
            t("Start (local): ", "Начало (локальное): "),
            v["start_local"].as_str().unwrap()
        ),
        format!(
            "{}{}",
            t("Start included only if requested: ", "Включение начала: "),
            if v["inclusive_start"] == true {
                "True"
            } else {
                "False"
            }
        ),
        format!(
            "{}{}/{}{}{}{}",
            t("Found: ", "Найдено: "),
            occurrences.len(),
            v["requested_count"],
            t(" within ", " в пределах "),
            v["horizon_days"],
            t(" elapsed days", " суток")
        ),
    ];
    for (i, o) in occurrences.iter().enumerate() {
        let mut line = format!(
            "{:3}. {} | UTC {}",
            i + 1,
            o["local"].as_str().unwrap(),
            o["utc"].as_str().unwrap()
        );
        if o["ambiguous_wall_time"] == true {
            line += &format!(" | fold={}", o["fold"])
        }
        if let Some(a) = o["abbreviation"].as_str().filter(|x| !x.is_empty()) {
            line += &format!(" | {a}")
        }
        lines.push(line);
    }
    if v["search_exhausted"] == true {
        lines.push(
            t(
                "Fewer occurrences found within the bounded horizon or representable date range.",
                "В пределах заданного горизонта или диапазона дат найдено меньше моментов.",
            )
            .into(),
        )
    }
    lines.push(format!(
        "{}{}{}{}",
        t("Examined local dates: ", "Проверено локальных дат: "),
        v["examined_dates"],
        t(
            " · matching wall minutes checked: ",
            " · проверено подходящих локальных минут: "
        ),
        v["checked_wall_minutes"]
    ));
    lines.push(format!(
        "{}{} / {}",
        t(
            "Skipped / ambiguous wall minutes among checked dates: ",
            "Пропущенные / неоднозначные минуты среди проверенных дат: "
        ),
        v["skipped_wall_minutes_checked"],
        v["ambiguous_wall_minutes_checked"]
    ));
    // Keep the labels and counts readable; exact values remain in JSON.
    lines.push(t("Exact local wall-minute instants: nonexistent times are skipped, both distinct instants of repeated times included. Real cron daemon DST behavior may differ.","Точные моменты локальных минут: несуществующее время пропускается, оба разных момента повторяющегося времени включаются. Реальное поведение cron при DST может отличаться.").into());
    lines.push(
        t(
            "No jobs scheduled or executed.",
            "Задачи не создавались и не запускались.",
        )
        .into(),
    );
    lines.join("\n")
}
