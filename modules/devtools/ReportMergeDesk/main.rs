use clap::Parser;
use reportmergedesk::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Top-level JSON object report merge; no implicit conflict overwrite"
)]
struct Args {
    paths: Vec<PathBuf>,
    #[arg(long)]
    include_keys: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_merge: bool,
    #[arg(long)]
    omit_conflicts: bool,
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
        if a.output.is_some() && !a.confirm_merge {
            return Err("Explicit --confirm-merge required".into());
        }
        let r = plan(&a.paths, a.include_keys)?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_merge, a.omit_conflicts)?
        }
        println!("{}", serde_json::to_string_pretty(&r.summary).unwrap());
        Ok(if r.summary.conflicts.is_empty() { 0 } else { 1 })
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
