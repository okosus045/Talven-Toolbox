use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Metadata-only folder organization proposals")]
struct Args {
    folder: Option<PathBuf>,
    #[arg(long,default_value="type",value_parser=["type","date","extension"],conflicts_with="rules")]
    recipe: String,
    #[arg(long)]
    rules: Option<PathBuf>,
    #[arg(long)]
    recursive: bool,
    #[arg(long, default_value_t = 50000)]
    max_entries: usize,
    #[arg(long, default_value_t = 32)]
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
            return if let Err(e) = gui::run(a.folder) {
                eprintln!("{e}");
                1.into()
            } else {
                0.into()
            };
        }
        #[cfg(not(feature = "gui"))]
        {
            eprintln!("Rebuild with --features gui");
            return 1.into();
        }
    }
    let result = (|| -> Result<u8, String> {
        let root = a.folder.ok_or("Select a folder or --gui")?;
        let rules = if let Some(p) = a.rules {
            folderrecipes::load_rules(&p)?
        } else {
            folderrecipes::builtin(&a.recipe)?
        };
        let r = folderrecipes::plan(
            &root,
            &rules,
            a.recursive,
            a.max_entries,
            a.max_depth,
            &AtomicBool::new(false),
            |_| {},
        )?;
        if let Some(p) = a.output {
            folderrecipes::save(&p, &r)?
        }
        if a.json {
            let mut writer = folderrecipes::local::Limited {
                inner: std::io::stdout().lock(),
                remaining: 64 * 1024 * 1024,
            };
            serde_json::to_writer_pretty(&mut writer, &r)
                .map_err(|_| "JSON output exceeds limit or failed")?;
            drop(writer);
            println!();
        } else {
            println!(
                "FolderRecipes | PREVIEW ONLY | {} entries | {:?}",
                r.observed_entries, r.counts
            );
            for row in r.proposals.iter().take(1000) {
                println!(
                    "[{}] {} -> {} ({})",
                    row.status,
                    row.source,
                    row.destination.as_deref().unwrap_or("—"),
                    row.reasons.join(", ")
                )
            }
            if r.proposals.len() > 1000 {
                println!("Console detail capped at 1000; JSON contains observed proposals")
            }
            println!("{}", r.warning);
        }
        Ok(if r.conflicts() { 2 } else { 0 })
    })();
    match result {
        Ok(n) => n.into(),
        Err(e) => {
            eprintln!("FolderRecipes: {e}");
            1.into()
        }
    }
}
#[cfg(feature = "gui")]
mod gui;
