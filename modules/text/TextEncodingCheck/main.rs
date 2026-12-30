use clap::Parser;
use std::path::PathBuf;
use textencodingcheck::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(version, about = "Strict UTF-8 / BOM UTF-16 local decoding audit")]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_conversion: bool,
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
        if a.output.is_some() && !a.confirm_conversion {
            return Err("Explicit --confirm-conversion required".into());
        }
        let r = inspect(&a.path.ok_or("Choose local file")?)?;
        if let Some(p) = a.report {
            save(&p, &r.summary)?
        }
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_conversion)?
        }
        println!("{}", serde_json::to_string_pretty(&r.summary).unwrap());
        Ok(if r.summary.valid { 0 } else { 1 })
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
