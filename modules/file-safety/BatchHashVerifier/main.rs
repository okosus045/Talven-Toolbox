use batchhashverifier::*;
use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Explicit local batch SHA-256 verification; no file changes"
)]
struct Args {
    root: Option<PathBuf>,
    manifest: Option<PathBuf>,
    #[arg(long)]
    include_names: bool,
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
        let r = verify(
            &a.root.ok_or("Choose local root")?,
            &a.manifest.ok_or("Choose SHA256SUMS manifest")?,
            a.include_names,
            &AtomicBool::new(false),
            |_, _| {},
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.unavailable > 0 || r.cancelled {
            2
        } else if r.mismatch > 0 {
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
