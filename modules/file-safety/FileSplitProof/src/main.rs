use clap::{Parser, Subcommand};
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Local verified file split/rejoin")]
struct Args {
    #[command(subcommand)]
    cmd: Command,
}
#[derive(Subcommand)]
enum Command {
    Split {
        source: PathBuf,
        directory: PathBuf,
        #[arg(long)]
        part_bytes: u64,
    },
    Rejoin {
        manifest: PathBuf,
        parts_directory: PathBuf,
        output: PathBuf,
    },
    Gui,
}
fn main() -> std::process::ExitCode {
    let cancel = AtomicBool::new(false);
    let result = match Args::parse().cmd {
        Command::Split {
            source,
            directory,
            part_bytes,
        } => filesplitproof::split(&source, &directory, part_bytes, &cancel, |_, _| {}).and_then(
            |r| serde_json::to_string_pretty(&r).map_err(|_| "Report encoding failed".into()),
        ),
        Command::Rejoin {
            manifest,
            parts_directory,
            output,
        } => filesplitproof::rejoin(&manifest, &parts_directory, &output, &cancel, |_, _| {})
            .and_then(|r| {
                serde_json::to_string_pretty(&r).map_err(|_| "Report encoding failed".into())
            }),
        Command::Gui => {
            #[cfg(feature = "gui")]
            {
                return if let Err(e) = gui::run() {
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
    };
    match result {
        Ok(s) => {
            println!("{s}");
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
