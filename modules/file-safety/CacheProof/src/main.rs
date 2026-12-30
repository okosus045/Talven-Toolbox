use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Metadata-only cache/build inventory")]
struct Args {
    root: Option<PathBuf>,
    #[arg(long, default_value_t = 200000)]
    max_entries: usize,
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
            eprintln!("Select workspace or --gui");
            return 2.into();
        }
    };
    match cacheproof::inventory(&root, a.max_entries, &AtomicBool::new(false), |_| {}) {
        Ok(r) => {
            if let Some(p) = a.output {
                if let Err(e) = cacheproof::save(&p, &r) {
                    eprintln!("{e}");
                    return 2.into();
                }
            }
            if a.json {
                println!("{}", serde_json::to_string_pretty(&r).unwrap())
            } else {
                println!(
                    "CacheProof | {} candidates | {} logical size",
                    r.candidates.len(),
                    cacheproof::human_size(r.candidates.iter().map(|c| c.size_bytes).sum::<u128>())
                );
                for c in &r.candidates {
                    println!(
                        "[{}] {} | {} | {} | {} files",
                        c.evidence,
                        c.path,
                        c.kind,
                        cacheproof::human_size(c.size_bytes),
                        c.file_count
                    );
                    println!(
                        "  Regeneration: {} | Downloadability: {}",
                        c.regeneration, c.downloadable
                    );
                    for p in &c.manifest_paths {
                        println!("  Manifest: {p}");
                    }
                    for p in &c.prerequisites {
                        println!("  Prerequisite: {p}")
                    }
                    for p in &c.warnings {
                        println!("  Warning: {p}")
                    }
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
