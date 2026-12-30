use clap::Parser;
use metascrub::*;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local metadata presence audit; verified new PNG export"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    output_png: Option<PathBuf>,
    #[arg(long)]
    confirm_conversion: bool,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    let result = (|| -> Result<(), String> {
        if a.gui {
            #[cfg(feature = "gui")]
            {
                return gui::start().map_err(|_| "Unable to start GUI".into());
            }
            #[cfg(not(feature = "gui"))]
            return Err("Build with --features gui".into());
        }
        if a.output_png.is_some() && !a.confirm_conversion {
            return Err("Explicit --confirm-conversion required".into());
        }
        let c = AtomicBool::new(false);
        let item = audit(&a.path.ok_or("Choose a local image")?, &c)?;
        if let Some(p) = a.report {
            report(&item.report, &p)?
        }
        let _ = a.json;
        println!("{}", serde_json::to_string_pretty(&item.report).unwrap());
        if let Some(p) = a.output_png {
            let e = export(&item, &p, a.confirm_conversion, &c)?;
            eprintln!("{}", serde_json::to_string_pretty(&e).unwrap());
        }
        Ok(())
    })();
    match result {
        Ok(()) => 0,
        Err(e) => {
            eprintln!("{e}");
            2
        }
    }
    .into()
}
