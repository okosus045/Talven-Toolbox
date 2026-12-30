use clap::{Parser, Subcommand};
use std::path::PathBuf;
use timezonedesk::*;
#[derive(Parser)]
#[command(
    version,
    about = "Offline IANA timezone meeting planner; no scheduling"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,
}
#[derive(Subcommand)]
enum Cmd {
    Gui,
    Zones,
    Convert {
        #[arg(long)]
        source: String,
        #[arg(long)]
        date: String,
        #[arg(long)]
        time: String,
        #[arg(long, required = true)]
        zone: Vec<String>,
        #[arg(long,value_parser=["earlier","later"])]
        choice: Option<String>,
        #[arg(long)]
        output: Option<PathBuf>,
    },
    Overlap {
        #[arg(long)]
        source: String,
        #[arg(long)]
        date: String,
        #[arg(long, required = true)]
        work: Vec<String>,
        #[arg(long)]
        weekdays_only: bool,
        #[arg(long, default_value_t = 30)]
        minimum_minutes: u32,
        #[arg(long)]
        output: Option<PathBuf>,
    },
}
fn run(c: Cmd) -> Result<i32, String> {
    match c {
        Cmd::Gui => {
            gui()?;
            Ok(0)
        }
        Cmd::Zones => {
            println!("{}", zones().join("\n"));
            Ok(0)
        }
        Cmd::Convert {
            source,
            date,
            time,
            zone,
            choice,
            output,
        } => {
            let v = convert(&source, &date, &time, &zone, choice.as_deref())?;
            let text = conversion_text(&v);
            println!("{text}");
            if let Some(p) = output {
                write_text(&text, &p)?
            }
            Ok(if v["status"] == "resolved" { 0 } else { 1 })
        }
        Cmd::Overlap {
            source,
            date,
            work,
            weekdays_only,
            minimum_minutes,
            output,
        } => {
            let rules = work
                .iter()
                .map(|x| parse_rule(x, weekdays_only))
                .collect::<Result<Vec<_>, _>>()?;
            let v = overlap(&source, &date, &rules, minimum_minutes)?;
            let text = overlap_text(&v);
            println!("{text}");
            if let Some(p) = output {
                write_text(&text, &p)?
            }
            Ok(if v["coverage_complete"] == true { 0 } else { 1 })
        }
    }
}
fn main() {
    match run(Cli::parse().cmd.unwrap_or(Cmd::Gui)) {
        Ok(c) => std::process::exit(c),
        Err(e) => {
            eprintln!("TimeZoneDesk: {e}");
            std::process::exit(2)
        }
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Rebuild with --features gui".into())
}
#[cfg(feature = "gui")]
mod desktop;
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    desktop::launch()
}
