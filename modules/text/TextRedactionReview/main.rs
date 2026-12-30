use clap::Parser;
use std::path::PathBuf;
use textredactionreview::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(version, about = "Local heuristic text redaction review")]
struct Args {
    path: Option<PathBuf>,
    #[arg(long)]
    no_emails: bool,
    #[arg(long)]
    no_ips: bool,
    #[arg(long)]
    no_secrets: bool,
    #[arg(long)]
    literals_file: Option<PathBuf>,
    #[arg(long)]
    show_preview: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    confirm_review: bool,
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
        if a.output.is_some() && !a.confirm_review {
            return Err("Explicit --confirm-review required".into());
        }
        let text = read(&a.path.ok_or("Choose selected local text file")?)?;
        let literals = if let Some(p) = a.literals_file {
            read(&p)?.lines().map(str::to_owned).collect()
        } else {
            vec![]
        };
        let r = redact(
            &text,
            &Options {
                emails: !a.no_emails,
                ips: !a.no_ips,
                secret_assignments: !a.no_secrets,
                literals,
            },
        )?;
        if let Some(p) = a.output {
            export(&p, &r, a.confirm_review)?
        }
        if a.show_preview {
            println!("{}", r.preview)
        } else {
            println!("{}", serde_json::to_string_pretty(&r.summary).unwrap())
        }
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
