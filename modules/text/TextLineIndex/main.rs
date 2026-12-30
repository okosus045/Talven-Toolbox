use clap::Parser;
use std::path::PathBuf;
use textlineindex::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local UTF-8 byte-offset line index; explicit line retrieval"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    line: Option<usize>,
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
        let r = index(&a.path.ok_or("Choose selected local UTF-8 file")?)?;
        if let Some(p) = a.report {
            save(&p, &r.summary)?
        }
        if let Some(n) = a.line {
            println!("{}", serde_json::json!({"line":n,"text":r.line(n)?}));
        } else {
            println!("{}", serde_json::to_string_pretty(&r.summary).unwrap());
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
