use clap::Parser;
use csvmissingvaluemap::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV missing-marker completeness map; no raw values"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, value_delimiter = ',')]
    columns: Vec<usize>,
    #[arg(long)]
    marker: Vec<String>,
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
    let r = (|| -> Result<(), String> {
        if a.gui {
            #[cfg(feature = "gui")]
            {
                return gui::start().map_err(|_| "GUI unavailable".into());
            }
            #[cfg(not(feature = "gui"))]
            return Err("Build with --features gui".into());
        }
        let r = inspect(
            &a.path.ok_or("Choose CSV")?,
            &Options {
                columns: a.columns,
                markers: a.marker,
                trim: a.trim,
                ignore_case: a.ignore_case,
            },
        )?;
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
