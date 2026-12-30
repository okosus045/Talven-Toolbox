use clap::Parser;
use documentwordfrequency::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local document word/token frequencies; token reveal opt-in"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    case_sensitive: bool,
    #[arg(long)]
    reveal_tokens: bool,
    #[arg(long, default_value_t = 25)]
    top: usize,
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
        let r = inspect(
            &a.path.ok_or("Choose selected local text")?,
            a.case_sensitive,
            a.reveal_tokens,
            a.top,
        )?;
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
