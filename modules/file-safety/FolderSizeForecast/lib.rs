use serde::Serialize;
#[derive(Clone, Debug, Serialize)]
pub struct Scenario {
    pub label: String,
    pub growth_mib_day: u64,
    pub weekly_reclaim_mib: u64,
}
#[derive(Clone, Debug, Serialize)]
pub struct Point {
    pub day: u32,
    pub remaining_mib: u64,
    pub shortfall_mib: u64,
}
#[derive(Clone, Debug, Serialize)]
pub struct Forecast {
    pub scenario: Scenario,
    pub capacity_mib: u64,
    pub first_below_reserve: Option<u32>,
    pub first_full: Option<u32>,
    pub days: Vec<Point>,
}
pub fn predict(
    capacity: u64,
    free: u64,
    reserve: u64,
    horizon: u32,
    s: Scenario,
) -> Result<Forecast, String> {
    if capacity == 0
        || free > capacity
        || reserve > capacity
        || capacity > 1_000_000_000_000
        || horizon > 3650
        || horizon == 0
        || s.growth_mib_day > capacity
        || s.weekly_reclaim_mib > capacity
        || s.label.len() > 100
    {
        return Err("Invalid capacity, horizon or scenario".into());
    }
    let mut used = (capacity - free) as u128;
    let mut f = Forecast {
        scenario: s.clone(),
        capacity_mib: capacity,
        first_below_reserve: None,
        first_full: None,
        days: vec![],
    };
    for day in 0..=horizon {
        if day > 0 {
            used += s.growth_mib_day as u128;
            if day % 7 == 0 {
                used = used.saturating_sub(s.weekly_reclaim_mib as u128)
            }
        }
        let remain = (capacity as u128).saturating_sub(used) as u64;
        let shortfall = used.saturating_sub(capacity as u128) as u64;
        if remain < reserve && f.first_below_reserve.is_none() {
            f.first_below_reserve = Some(day)
        }
        if remain == 0 && f.first_full.is_none() {
            f.first_full = Some(day)
        }
        f.days.push(Point {
            day,
            remaining_mib: remain,
            shortfall_mib: shortfall,
        });
    }
    Ok(f)
}
pub fn scenario(s: &str) -> Result<Scenario, String> {
    let x: Vec<_> = s.split(':').collect();
    if x.len() != 3 || x[0].is_empty() {
        return Err("Use label:growth-mib-per-day:weekly-reclaim-mib".into());
    }
    Ok(Scenario {
        label: x[0].into(),
        growth_mib_day: x[1].parse().map_err(|_| "Invalid daily growth")?,
        weekly_reclaim_mib: x[2].parse().map_err(|_| "Invalid weekly reclaim")?,
    })
}
