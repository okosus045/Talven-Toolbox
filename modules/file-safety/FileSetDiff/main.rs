use clap::Parser;
use filesetdiff::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Compare manual filename sets; exact or Unicode casefold"
)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    include_names: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    let r = (|| -> Result<u8, String> {
        if a.gui {
            #[cfg(feature = "gui")]
            {
                return gui::start()
                    .map(|_| 0)
                    .map_err(|_| "GUI unavailable".into());
            }
            #[cfg(not(feature = "gui"))]
            return Err("Build with --features gui".into());
        }
        let r = compare(
            &read(&a.old.ok_or("Choose baseline list")?)?,
            &read(&a.new.ok_or("Choose current list")?)?,
            a.ignore_case,
            a.include_names,
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.changes.is_empty() { 0 } else { 1 })
    })();
    match r {
        Ok(n) => n,
        Err(e) => {
            eprintln!("{e}");
            2
        }
    }
    .into()
}
