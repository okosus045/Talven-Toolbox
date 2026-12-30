use clap::{Parser, Subcommand};
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Offline bounded literal search")]
struct Args {
    #[command(subcommand)]
    cmd: Command,
}
#[derive(Subcommand)]
enum Command {
    Search {
        folder: PathBuf,
        query: String,
        #[arg(short = 'i', long)]
        ignore_case: bool,
        #[arg(long)]
        snippets: bool,
        #[arg(long, default_value_t = 1024)]
        max_file_kib: u64,
        #[arg(long, default_value_t = 32)]
        max_total_mib: u64,
        #[arg(long, default_value_t = 500)]
        max_rows: usize,
        #[arg(long)]
        export: Option<PathBuf>,
    },
    Gui {
        #[arg(long, default_value = "en")]
        lang: String,
    },
}
fn main() -> std::process::ExitCode {
    let code = match Args::parse().cmd {
        Command::Search {
            folder,
            query,
            ignore_case,
            snippets,
            max_file_kib,
            max_total_mib,
            max_rows,
            export,
        } => {
            let lim = textsearchdesk::Limits {
                file_bytes: max_file_kib.saturating_mul(1024),
                total_bytes: max_total_mib.saturating_mul(1024 * 1024),
                rows: max_rows,
                ..Default::default()
            };
            match textsearchdesk::search(
                &folder,
                &query,
                ignore_case,
                snippets,
                lim,
                &AtomicBool::new(false),
            ) {
                Ok(r) => {
                    for m in &r.results {
                        println!(
                            "{}:{}{}",
                            m.path,
                            m.line,
                            m.snippet
                                .as_ref()
                                .map(|s| format!("  {s}"))
                                .unwrap_or_default()
                        )
                    }
                    eprintln!(
                        "{} matching lines; {} files; {} bytes; {}; skipped={:?}",
                        r.results.len(),
                        r.scanned,
                        r.bytes_read,
                        r.stop,
                        r.skip
                    );
                    if let Some(p) = export {
                        if let Err(e) = textsearchdesk::export(&r, &p) {
                            eprintln!("{e}");
                            return 2.into();
                        }
                    }
                    if r.stop == "complete" {
                        0
                    } else {
                        1
                    }
                }
                Err(e) => {
                    eprintln!("{e}");
                    2
                }
            }
        }
        Command::Gui { lang } => {
            #[cfg(feature = "gui")]
            {
                if let Err(e) = gui::run(lang == "ru") {
                    eprintln!("{e}");
                    2
                } else {
                    0
                }
            }
            #[cfg(not(feature = "gui"))]
            {
                let _ = lang;
                eprintln!("Rebuild with --features gui");
                2
            }
        }
    };
    code.into()
}
#[cfg(feature = "gui")]
mod gui;
