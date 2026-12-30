use clap::{Parser, Subcommand};
use crondesk::*;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
};
#[derive(Parser)]
#[command(
    version,
    about = "Offline five-field cron arithmetic; no tasks scheduled or executed."
)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,
}
#[derive(Subcommand)]
enum Cmd {
    Gui {
        #[arg(long,default_value="en",value_parser=["en","ru"])]
        lang: String,
    },
    Explain {
        expression: String,
        #[arg(long,default_value="en",value_parser=["en","ru"])]
        lang: String,
        #[arg(long)]
        json: bool,
    },
    Next {
        expression: String,
        #[arg(long)]
        tz: String,
        #[arg(long)]
        start: String,
        #[arg(long,value_parser=clap::value_parser!(u8).range(0..=1))]
        fold: Option<u8>,
        #[arg(long, default_value_t = 10)]
        count: usize,
        #[arg(long, default_value_t = 366)]
        horizon_days: i64,
        #[arg(long)]
        inclusive: bool,
        #[arg(long)]
        json: bool,
        #[arg(long)]
        output: Option<PathBuf>,
        #[arg(long,default_value="en",value_parser=["en","ru"])]
        lang: String,
    },
}
fn run(c: Cmd) -> Result<i32, String> {
    match c {
        Cmd::Gui { lang } => {
            gui(&lang)?;
            Ok(0)
        }
        Cmd::Explain {
            expression,
            lang,
            json,
        } => {
            let c = parse_cron(&expression)?;
            if json {
                println!("{}", serde_json::to_string_pretty(&c.data()).unwrap())
            } else {
                println!("{}", describe(&c, &lang))
            }
            Ok(0)
        }
        Cmd::Next {
            expression,
            tz,
            start,
            fold,
            count,
            horizon_days,
            inclusive,
            json,
            output,
            lang,
        } => {
            let c = parse_cron(&expression)?;
            let z = load_zone(&tz)?;
            let s = parse_start(&start, z, fold)?;
            let cancel = Arc::new(AtomicBool::new(false));
            let flag = cancel.clone();
            ctrlc::set_handler(move || flag.store(true, Ordering::Relaxed))
                .map_err(|e| e.to_string())?;
            let v = find_next(
                &c,
                z,
                s,
                count,
                horizon_days,
                inclusive,
                || cancel.load(Ordering::Relaxed),
                |_, _| {},
            )?;
            if let Some(p) = output {
                export_new(&p, &v)?
            } else if json {
                println!("{}", serde_json::to_string_pretty(&v).unwrap())
            } else {
                println!("{}", result_text(&c, &v, &lang))
            }
            Ok(if v["search_exhausted"] == true { 1 } else { 0 })
        }
    }
}
fn main() {
    match run(Cli::parse().cmd.unwrap_or(Cmd::Gui { lang: "en".into() })) {
        Ok(c) => std::process::exit(c),
        Err(e) => {
            eprintln!("CronDesk: {e}");
            std::process::exit(if e == "Cancelled" { 130 } else { 2 })
        }
    }
}
#[cfg(not(feature = "gui"))]
fn gui(_: &str) -> Result<(), String> {
    Err("Rebuild with --features gui".into())
}
#[cfg(feature = "gui")]
mod desktop;
#[cfg(feature = "gui")]
fn gui(lang: &str) -> Result<(), String> {
    desktop::launch(lang)
}
