use clap::Parser;
use std::path::PathBuf;
use textprefixsuffixsearch::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local literal prefix/suffix line search; preview opt-in"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    prefix: Option<String>,
    #[arg(long)]
    suffix: Option<String>,
    #[arg(long)]
    trim: bool,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    preview: bool,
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
        let r = search(
            &a.path.ok_or("Choose selected local text")?,
            &Options {
                prefix: a.prefix,
                suffix: a.suffix,
                trim: a.trim,
                ignore_case: a.ignore_case,
                preview: a.preview,
            },
        )?;
        if let Some(p) = a.report {
            save(&p, &r.summary)?
        }
        if a.preview {
            println!(
                "{}",
                serde_json::to_string_pretty(
                    &serde_json::json!({"summary":r.summary,"preview":r.preview})
                )
                .unwrap()
            )
        } else {
            println!("{}", serde_json::to_string_pretty(&r.summary).unwrap())
        }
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
