use clap::Parser;
use filemanifestcompare::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Compare explicitly selected SHA-256 manifests (no target files opened)"
)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long)]
    include_names: bool,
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
        let d = compare(
            &a.old.ok_or("Choose baseline manifest")?,
            &a.new.ok_or("Choose current manifest")?,
            a.include_names,
        )?;
        if let Some(p) = a.report {
            report(&p, &d)?
        }
        println!("{}", serde_json::to_string_pretty(&d).unwrap());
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
