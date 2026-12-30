use chapterdesk::*;
use clap::{Parser, Subcommand};
use std::{io::Read, path::PathBuf};
#[derive(Parser)]
#[command(version, about = "Local chapter timestamp validation")]
struct Cli {
    #[command(subcommand)]
    action: Option<Action>,
}
#[derive(Subcommand)]
enum Action {
    Check {
        #[arg(long, required_unless_present = "stdin", conflicts_with = "stdin")]
        file: Option<PathBuf>,
        #[arg(long)]
        stdin: bool,
        #[arg(long)]
        duration: Option<String>,
        #[arg(long)]
        require_zero: bool,
        #[arg(long, conflicts_with = "export_json")]
        export_text: Option<PathBuf>,
        #[arg(long)]
        export_json: Option<PathBuf>,
    },
    Gui,
}
fn run(a: Action) -> Result<i32, String> {
    match a {
        Action::Gui => {
            gui()?;
            Ok(0)
        }
        Action::Check {
            file,
            stdin: _,
            duration,
            require_zero,
            export_text,
            export_json,
        } => {
            let text = if let Some(p) = file {
                read_text(&p)?
            } else {
                let mut b = Vec::new();
                std::io::stdin()
                    .take((MAX_CHARS * 4 + 1) as u64)
                    .read_to_end(&mut b)
                    .map_err(|e| e.to_string())?;
                String::from_utf8(b).map_err(|_| "Input must be UTF-8")?
            };
            let r = review(
                &text,
                duration.as_deref().map(parse_time).transpose()?,
                require_zero,
            )?;
            println!(
                "{}",
                serde_json::to_string_pretty(&summary(&r)).map_err(|e| e.to_string())?
            );
            if !r.valid() {
                return Ok(1);
            }
            if let Some(p) = export_text {
                export(&r, &p, "text")?
            }
            if let Some(p) = export_json {
                export(&r, &p, "json")?
            }
            Ok(0)
        }
    }
}
fn main() {
    match run(Cli::parse().action.unwrap_or(Action::Gui)) {
        Ok(code) => std::process::exit(code),
        Err(e) => {
            eprintln!("ChapterDesk: {e}");
            std::process::exit(2)
        }
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Rebuild with --features gui for native window".into())
}
#[cfg(feature = "gui")]
mod desktop;
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    desktop::launch()
}
