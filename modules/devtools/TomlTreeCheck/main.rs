use clap::Parser;
use std::path::PathBuf;
use tomltreecheck::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local TOML structural inspection, scalar values never output"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    include_paths: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    let r = (|| -> Result<(), String> {
        if a.gui {
            #[cfg(feature = "gui")]
            {
                return gui::start().map_err(|_| "GUI unavailable".into());
            }
            #[cfg(not(feature = "gui"))]
            return Err("Build with --features gui".into());
        }
        let r = inspect(&a.path.ok_or("Choose TOML")?, a.include_paths)?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(())
    })();
    match r {
        Ok(()) => 0,
        Err(e) => {
            eprintln!("{e}");
            2
        }
    }
    .into()
}
