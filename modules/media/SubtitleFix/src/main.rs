use clap::{Args, Parser, Subcommand};
use std::path::PathBuf;
use subtitlefix::*;
#[derive(Parser)]
#[command(
    version,
    about = "Inspect and retime user-selected SRT/WebVTT; no external media access"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,
}
#[derive(Args)]
struct Input {
    input: PathBuf,
    #[arg(long, default_value_t = 20.0)]
    reading_limit: f64,
}
#[derive(Args)]
struct Transform {
    #[arg(long, default_value_t = 0, allow_negative_numbers = true)]
    shift_ms: i64,
    #[arg(long, default_value = "1")]
    stretch: String,
}
#[derive(Subcommand)]
enum Cmd {
    Gui,
    Inspect {
        #[command(flatten)]
        i: Input,
    },
    Preview {
        #[command(flatten)]
        i: Input,
        #[command(flatten)]
        t: Transform,
    },
    Export {
        #[command(flatten)]
        i: Input,
        output: PathBuf,
        #[command(flatten)]
        t: Transform,
        #[arg(long)]
        apply: bool,
    },
}
fn preview(i: Input, t: Option<Transform>, out: Option<(PathBuf, bool)>) -> Result<i32, String> {
    let doc = load_document(&i.input)?;
    let after = if let Some(t) = t {
        retime(&doc, t.shift_ms, &t.stretch)?
    } else {
        doc.clone()
    };
    println!("{}", describe(&doc, &after, i.reading_limit, 20)?);
    if let Some((p, apply)) = out {
        if !apply {
            eprintln!("Preview only; pass --apply after reviewing the transformation.");
            return Ok(2);
        }
        export(&after, &p)?;
        println!("Exported new file. Original untouched.")
    }
    Ok(0)
}
fn run(c: Cmd) -> Result<i32, String> {
    match c {
        Cmd::Gui => {
            gui()?;
            Ok(0)
        }
        Cmd::Inspect { i } => preview(i, None, None),
        Cmd::Preview { i, t } => preview(i, Some(t), None),
        Cmd::Export {
            i,
            output,
            t,
            apply,
        } => preview(i, Some(t), Some((output, apply))),
    }
}
fn main() {
    match run(Cli::parse().cmd.unwrap_or(Cmd::Gui)) {
        Ok(c) => std::process::exit(c),
        Err(e) => {
            eprintln!("SubtitleFix: {e}");
            std::process::exit(2)
        }
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Rebuild with --features gui".into())
}
#[cfg(feature = "gui")]
mod desktop;
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    desktop::launch()
}
