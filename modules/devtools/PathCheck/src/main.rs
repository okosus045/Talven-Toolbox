use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Metadata-only delivery path audit")]
struct Args {
    root: Option<PathBuf>,
    #[arg(long, default_value_t = 12)]
    prefix_length: usize,
    #[arg(long, default_value_t = 100000)]
    max_entries: usize,
    #[arg(long, default_value_t = 64)]
    max_depth: usize,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    if a.gui {
        #[cfg(feature = "gui")]
        {
            return if let Err(e) = gui::run(a.root) {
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
    let root = match a.root {
        Some(p) => p,
        None => {
            eprintln!("Select delivery folder or --gui");
            return 2.into();
        }
    };
    match pathcheck::audit(
        &root,
        a.prefix_length,
        a.max_entries,
        a.max_depth,
        &AtomicBool::new(false),
        |_| {},
    ) {
        Ok(r) => {
            if let Some(p) = a.output {
                if let Err(e) = pathcheck::save(&r, &p) {
                    eprintln!("{e}");
                    return 2.into();
                }
            }
            if a.json {
                println!("{}", serde_json::to_string_pretty(&r).unwrap())
            } else {
                println!("PathCheck | {} entries, {} files, {} directories, {} findings, {} collisions, {} excluded",r.entries,r.files,r.directories,r.findings.len(),r.collisions,r.excluded);
                for f in &r.findings {
                    println!(
                        "[{}] {} | {}{}",
                        f.kind,
                        f.path,
                        f.message,
                        f.suggested_name
                            .as_ref()
                            .map(|s| format!(" | Suggested: {s}"))
                            .unwrap_or_default()
                    )
                }
                if r.cancelled || r.truncated {
                    println!("WARNING: incomplete inventory")
                }
            }
            0.into()
        }
        Err(e) => {
            eprintln!("{e}");
            2.into()
        }
    }
}
#[cfg(feature = "gui")]
mod gui;
