use clap::Parser;
use std::path::PathBuf;
use whitespaceaudit::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local whitespace/line-ending audit and explicit new-copy normalization"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, default_value = "keep")]
    endings: String,
    #[arg(long)]
    strip_trailing: bool,
    #[arg(long)]
    tab_spaces: Option<usize>,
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
        let r = review(
            &a.path.ok_or("Choose UTF-8 text")?,
            Endings::parse(&a.endings)?,
            a.strip_trailing,
            a.tab_spaces,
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
