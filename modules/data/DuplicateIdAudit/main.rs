use clap::Parser;
use duplicateidaudit::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV duplicate composite keys; no key values in report"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, value_delimiter = ',')]
    columns: Vec<usize>,
    #[arg(long)]
    trim: bool,
    #[arg(long)]
    ignore_case: bool,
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
        let r = audit(
            &a.path.ok_or("Choose CSV")?,
            &a.columns,
            a.trim,
            a.ignore_case,
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.duplicate_groups > 0 || !r.missing_records.is_empty() {
            1
        } else {
            0
        })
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
