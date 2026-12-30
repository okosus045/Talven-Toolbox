use clap::{Parser, Subcommand};
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Local photo capture month distribution")]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,
}
#[derive(Subcommand)]
enum Cmd {
    Scan {
        folder: PathBuf,
        #[arg(long)]
        recursive: bool,
        #[arg(long)]
        modified_fallback: bool,
        #[arg(long, default_value_t = 2000)]
        limit: usize,
        #[arg(long)]
        report: Option<PathBuf>,
    },
    Gui,
}
fn run() -> Result<(), String> {
    match Cli::parse().cmd {
        Some(Cmd::Scan {
            folder,
            recursive,
            modified_fallback,
            limit,
            report,
        }) => {
            let s = photodatemap::scan(
                &folder,
                recursive,
                modified_fallback,
                limit,
                &AtomicBool::new(false),
            )?;
            if let Some(p) = report {
                photodatemap::export(&s, &p)?;
            }
            println!("{}", serde_json::to_string_pretty(&s.report()).unwrap());
            Ok(())
        }
        _ => gui(),
    }
}
#[cfg(feature = "gui")]
mod native;
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    native::run()
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("GUI not compiled; use scan".into())
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(2)
    }
}
