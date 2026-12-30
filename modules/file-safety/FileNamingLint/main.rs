use clap::Parser;
use filenaminglint::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Lint selected text list of names, no filesystem changes"
)]
struct Args {
    list: Option<PathBuf>,
    #[arg(long, default_value = "snake")]
    style: String,
    #[arg(long, default_value_t = 80)]
    max_chars: usize,
    #[arg(long)]
    include_names: bool,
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
        let r = lint(
            &read(&a.list.ok_or("Choose name list")?)?,
            Style::parse(&a.style)?,
            a.max_chars,
            a.include_names,
        )?;
        if let Some(p) = a.report {
            save(&p, &r)?
        }
        println!("{}", serde_json::to_string_pretty(&r).unwrap());
        Ok(if r.flagged > 0 { 1 } else { 0 })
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
