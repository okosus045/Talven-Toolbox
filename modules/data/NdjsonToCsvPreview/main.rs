use clap::Parser;
use ndjsontocsvpreview::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local NDJSON selected scalar field conversion to new CSV"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    field: Vec<String>,
    #[arg(long)]
    missing_empty: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_conversion: bool,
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
        if a.output.is_some() && !a.confirm_conversion {
            return Err("Explicit --confirm-conversion required".into());
        }
        let r = plan(&a.path.ok_or("Choose NDJSON")?, &a.field, a.missing_empty)?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_conversion)?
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
