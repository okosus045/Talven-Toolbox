use clap::Parser;
use csvrownumberer::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(version, about = "Local CSV record numbering with explicit new copy")]
struct Args {
    path: Option<PathBuf>,
    #[arg(long, default_value = "row_number")]
    header: String,
    #[arg(long, default_value_t = 1)]
    start: u64,
    #[arg(long, default_value_t = 1)]
    step: u64,
    #[arg(long)]
    front: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_numbering: bool,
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
        if a.output.is_some() && !a.confirm_numbering {
            return Err("Explicit --confirm-numbering required".into());
        }
        let r = plan(
            &a.path.ok_or("Choose CSV")?,
            &Options {
                header: a.header,
                start: a.start,
                step: a.step,
                front: a.front,
            },
        )?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_numbering)?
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
