use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Read-only batch filename preview")]
struct Args {
    #[arg(long)]
    folder: Option<PathBuf>,
    #[arg(long,default_value="normalize",value_parser=["normalize","lowercase","slug","spaces","pattern","date-number"])]
    mode: String,
    #[arg(long, default_value = "{date}-{n:03d}{ext}")]
    pattern: String,
    #[arg(long = "match", default_value = "*")]
    selection: String,
    #[arg(long)]
    recursive: bool,
    #[arg(long)]
    include_hidden: bool,
    #[arg(long, default_value_t = 1)]
    start: u64,
    #[arg(long)]
    date: Option<String>,
    #[arg(long, default_value_t = 200000)]
    max_entries: usize,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    if a.gui {
        #[cfg(feature = "gui")]
        {
            return if let Err(e) = gui::run(a.folder) {
                eprintln!("{e}");
                2.into()
            } else {
                0.into()
            };
        }
        #[cfg(not(feature = "gui"))]
        {
            eprintln!("Rebuild with --features gui");
            return 2.into();
        }
    }
    let root = match a.folder {
        Some(p) => p,
        None => {
            eprintln!("Select --folder or --gui");
            return 2.into();
        }
    };
    let o = renameplan::Options {
        mode: a.mode,
        pattern: a.pattern,
        selection: a.selection,
        recursive: a.recursive,
        include_hidden: a.include_hidden,
        start: a.start,
        forced_date: a.date,
        limit: a.max_entries,
    };
    match renameplan::plan(&root, &o, &AtomicBool::new(false), |_| {}) {
        Ok(r) => {
            println!("PREVIEW ONLY — no renaming performed. {:?}", r.counts);
            for i in &r.global_issues {
                println!("[{}] {}", i.severity, i.message)
            }
            for row in r.rows.iter().take(1000) {
                println!("[{}] {} -> {}", row.status, row.original, row.proposed);
                for i in &row.issues {
                    println!("  {}", i.message)
                }
            }
            if r.rows.len() > 1000 {
                println!("Console detail capped at 1000; full report available")
            }
            if let Some(p) = a.report {
                if let Err(e) = renameplan::save(&root, &p, &r) {
                    eprintln!("{e}");
                    return 2.into();
                }
            }
            if r.collision_free_preview {
                0.into()
            } else {
                1.into()
            }
        }
        Err(e) => {
            eprintln!("RenamePlan: {e}");
            2.into()
        }
    }
}
#[cfg(feature = "gui")]
mod gui;
