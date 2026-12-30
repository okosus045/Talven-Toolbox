use clap::Parser;
use csvformulaguard::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV formula prefix review; no spreadsheet execution"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, default_value = "comma")]
    delimiter: String,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_export: bool,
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
        if a.output.is_some() && !a.confirm_export {
            return Err("Explicit --confirm-export required".into());
        }
        let r = inspect(&a.path.ok_or("Choose CSV")?, delimiter(&a.delimiter)?)?;
        if let Some(p) = a.report {
            save_report(&p, &r.report)?
        }
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_export)?
        }
        println!("{}", serde_json::to_string_pretty(&r.report).unwrap());
        Ok(if r.report.flagged > 0 { 1 } else { 0 })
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
