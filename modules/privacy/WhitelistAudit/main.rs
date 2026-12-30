use clap::Parser;
use std::path::PathBuf;
use whitelistaudit::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Explicit text allowlist versus selected input list; no device scan"
)]
struct Args {
    allowlist: Option<PathBuf>,
    input: Option<PathBuf>,
    #[arg(long)]
    glob: bool,
    #[arg(long)]
    ignore_case: bool,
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
        let r = audit(
            &read(&a.allowlist.ok_or("Choose allowlist")?)?,
            &read(&a.input.ok_or("Choose input list")?)?,
            a.glob,
            a.ignore_case,
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.denied > 0 { 1 } else { 0 })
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
