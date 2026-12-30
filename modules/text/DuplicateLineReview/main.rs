use clap::Parser;
use duplicatelinereview::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local text duplicate line groups with explicit unique copy"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    trim: bool,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_unique: bool,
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
        if a.output.is_some() && !a.confirm_unique {
            return Err("Explicit --confirm-unique required".into());
        }
        let r = inspect(
            &a.path.ok_or("Choose selected UTF-8 text")?,
            &Options {
                trim: a.trim,
                ignore_case: a.ignore_case,
            },
        )?;
        if let Some(p) = a.report {
            save(&p, &r.summary)?
        }
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_unique)?
        }
        println!("{}", serde_json::to_string_pretty(&r.summary).unwrap());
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
