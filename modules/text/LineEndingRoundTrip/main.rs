use clap::Parser;
use lineendingroundtrip::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Strict UTF-8 line-ending normalization with byte round-trip verification"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, default_value = "lf")]
    to: String,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_normalize: bool,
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
        if a.output.is_some() && !a.confirm_normalize {
            return Err("Explicit --confirm-normalize required".into());
        }
        let r = plan(
            &a.path.ok_or("Choose selected local UTF-8 text")?,
            Mode::parse(&a.to)?,
        )?;
        if let Some(p) = a.report {
            save(&p, &r.summary)?
        }
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_normalize)?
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
