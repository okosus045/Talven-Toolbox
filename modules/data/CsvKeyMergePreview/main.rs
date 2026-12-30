use clap::Parser;
use csvkeymergepreview::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Validate CSV join cardinality without raw IDs; one-to-one inner export only"
)]
struct Args {
    left: Option<PathBuf>,
    right: Option<PathBuf>,
    #[arg(long, default_value_t = 1)]
    left_key: usize,
    #[arg(long, default_value_t = 1)]
    right_key: usize,
    #[arg(long)]
    trim: bool,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_merge: bool,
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
        let r = plan(
            &a.left.ok_or("Choose left CSV")?,
            &a.right.ok_or("Choose right CSV")?,
            &Options {
                left_key: a.left_key,
                right_key: a.right_key,
                trim: a.trim,
                ignore_case: a.ignore_case,
            },
        )?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_merge)?
        }
        println!("{}", serde_json::to_string_pretty(&r.summary).unwrap());
        Ok(
            if !r.summary.exportable || r.summary.left_only_keys + r.summary.right_only_keys > 0 {
                1
            } else {
                0
            },
        )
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
