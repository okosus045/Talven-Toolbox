use clap::{Args, Parser, Subcommand};
use timecodedesk::*;
#[derive(Parser)]
#[command(version, about = "Exact rational frame and timecode arithmetic")]
struct Cli {
    #[command(subcommand)]
    action: Option<Action>,
}
#[derive(Args)]
struct Opt {
    #[arg(long)]
    rate: String,
    #[arg(long)]
    drop: bool,
}
#[derive(Subcommand)]
enum Action {
    Parse {
        label: String,
        #[command(flatten)]
        opt: Opt,
    },
    Format {
        #[arg(allow_negative_numbers = true)]
        frame: i128,
        #[command(flatten)]
        opt: Opt,
    },
    Seconds {
        value: String,
        #[arg(long, default_value = "exact")]
        round: String,
        #[command(flatten)]
        opt: Opt,
    },
    Offset {
        label: String,
        #[arg(allow_negative_numbers = true)]
        delta: i128,
        #[command(flatten)]
        opt: Opt,
    },
    Duration {
        start: String,
        end: String,
        #[arg(long)]
        inclusive: bool,
        #[command(flatten)]
        opt: Opt,
    },
    Gui,
}
fn run(a: Action) -> Result<(), String> {
    let output = match a {
        Action::Parse { label, opt } => {
            result(parse(&label, &opt.rate, opt.drop)?, &opt.rate, opt.drop)?
        }
        Action::Format { frame, opt } => result(
            u64::try_from(frame).map_err(|_| "Frame must be nonnegative")?,
            &opt.rate,
            opt.drop,
        )?,
        Action::Seconds { value, round, opt } => result(
            from_seconds(&value, &opt.rate, &round)?,
            &opt.rate,
            opt.drop,
        )?,
        Action::Offset { label, delta, opt } => offset(&label, delta, &opt.rate, opt.drop)?,
        Action::Duration {
            start,
            end,
            inclusive,
            opt,
        } => duration(&start, &end, &opt.rate, opt.drop, inclusive)?,
        Action::Gui => return gui(),
    };
    println!(
        "{}",
        serde_json::to_string_pretty(&output).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    if let Err(e) = run(Cli::parse().action.unwrap_or(Action::Gui)) {
        eprintln!("TimecodeDesk: {e}");
        std::process::exit(2)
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
