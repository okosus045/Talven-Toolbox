use clap::Parser;
use csvrowfilter::*;
use std::path::PathBuf;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(version, about = "Local CSV field predicate filter; new copy only")]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    column: Option<usize>,
    #[arg(long, default_value = "eq")]
    op: String,
    #[arg(long, default_value = "")]
    value: String,
    #[arg(long)]
    value_file: Option<PathBuf>,
    #[arg(long)]
    trim: bool,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_filter: bool,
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
        if a.output.is_some() && !a.confirm_filter {
            return Err("Explicit --confirm-filter required".into());
        }
        let pred = Predicate {
            column: a.column.ok_or("Choose column")?,
            op: Op::parse(&a.op)?,
            value: if let Some(p) = a.value_file {
                read_value(&p)?
            } else {
                a.value
            },
            ignore_case: a.ignore_case,
            trim: a.trim,
        };
        let r = plan(&a.path.ok_or("Choose CSV")?, &pred)?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_filter)?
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
