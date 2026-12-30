use clap::Parser;
use jsonobjectkeysort::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local strict duplicate-free recursive JSON key ordering"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    compact: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_sort: bool,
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
        if a.output.is_some() && !a.confirm_sort {
            return Err("Explicit --confirm-sort required".into());
        }
        let r = plan(&a.path.ok_or("Choose JSON")?, a.compact)?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_sort)?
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
