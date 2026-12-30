use clap::{Parser, Subcommand};
#[derive(Parser)]
#[command(version, about)]
struct Args {
    #[command(subcommand)]
    cmd: Command,
}
#[derive(Subcommand)]
enum Command {
    Gui,
    Inspect {
        wav: std::path::PathBuf,
        #[arg(long, default_value_t = 1.)]
        minimum_bin_seconds: f64,
        #[arg(long)]
        output: Option<std::path::PathBuf>,
    },
}
fn main() {
    match Args::parse().cmd {
        Command::Gui => {
            #[cfg(feature = "gui")]
            {
                if let Err(e) = gui::launch() {
                    eprintln!("AudioLevel: {e}");
                    std::process::exit(2);
                }
                return;
            }
            #[cfg(not(feature = "gui"))]
            {
                eprintln!("GUI disabled");
                std::process::exit(2);
            }
        }
        Command::Inspect {
            wav,
            minimum_bin_seconds,
            output,
        } => {
            let r =
                audiolevel::analyze(&wav, minimum_bin_seconds, || false, |_, _| {}).and_then(|r| {
                    println!("{}", audiolevel::describe(&r));
                    if let Some(p) = output {
                        audiolevel::save(&p, &r)?;
                    }
                    Ok(r)
                });
            match r {
                Ok(r) => std::process::exit(i32::from(r["complete"] != true)),
                Err(e) => {
                    eprintln!("AudioLevel: {e}");
                    std::process::exit(2)
                }
            }
        }
    }
}
#[cfg(feature = "gui")]
mod gui;
