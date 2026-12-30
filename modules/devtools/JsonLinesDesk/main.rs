use clap::Parser;
use jsonlinesdesk::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local bounded JSONL syntax summary without field values"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    strict_blank: bool,
    #[arg(long)]
    object_only: bool,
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
        let r = validate(
            &a.path.ok_or("Choose JSONL")?,
            a.strict_blank,
            a.object_only,
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.invalid > 0 { 1 } else { 0 })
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
