use clap::Parser;
use csvcolumnmapper::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV manual column mapping; no formulas executed"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    column: Vec<String>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_mapping: bool,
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
        if a.output.is_some() && !a.confirm_mapping {
            return Err("Explicit --confirm-mapping required".into());
        }
        let cols = a
            .column
            .iter()
            .map(|s| mapping(s))
            .collect::<Result<Vec<_>, _>>()?;
        let r = plan(&a.path.ok_or("Choose CSV")?, &cols)?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_mapping)?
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
