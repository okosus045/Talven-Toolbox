use clap::Parser;
use foldersizeforecast::*;
#[cfg(feature = "gui")]
mod gui;
#[derive(Parser)]
#[command(version, about = "Model disk growth scenarios offline; no disk reads")]
struct Args {
    #[arg(long)]
    capacity_mib: Option<u64>,
    #[arg(long)]
    free_mib: Option<u64>,
    #[arg(long, default_value_t = 1024)]
    reserve_mib: u64,
    #[arg(long, default_value_t = 90)]
    days: u32,
    #[arg(long)]
    scenario: Vec<String>,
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
        if a.scenario.is_empty() || a.scenario.len() > 20 {
            return Err("Choose 1–20 scenarios".into());
        }
        let mut rows = vec![];
        for s in &a.scenario {
            rows.push(predict(
                a.capacity_mib.ok_or("Capacity required")?,
                a.free_mib.ok_or("Free space required")?,
                a.reserve_mib,
                a.days,
                scenario(s)?,
            )?)
        }
        println!("{}", serde_json::to_string_pretty(&rows).unwrap());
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
