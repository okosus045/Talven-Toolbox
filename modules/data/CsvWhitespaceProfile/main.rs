use clap::Parser;
use csvwhitespaceprofile::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV whitespace metadata profile, no trims or values"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, value_delimiter = ',')]
    columns: Vec<usize>,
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
        let r = profile(&a.path.ok_or("Choose CSV")?, &a.columns)?;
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
