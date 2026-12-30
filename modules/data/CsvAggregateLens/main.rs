use clap::Parser;
use csvaggregatelens::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV grouping/count and optional exact decimal sums"
)]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    group: Option<usize>,
    #[arg(long)]
    sum: Option<usize>,
    #[arg(long, default_value_t = 2)]
    scale: u32,
    #[arg(long)]
    include_labels: bool,
    #[arg(long)]
    include_sums: bool,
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
            &a.path.ok_or("Choose CSV")?,
            &Options {
                group: a.group.ok_or("Choose group column")?,
                sum: a.sum,
                scale: a.scale,
                include_labels: a.include_labels,
                include_sums: a.include_sums,
            },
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
