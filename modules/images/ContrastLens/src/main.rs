use clap::{Parser, Subcommand};
use contrastlens::{assess, matrix, parse, suggest};
#[derive(Parser)]
#[command(version, about)]
struct Args {
    #[arg(long)]
    gui: bool,
    #[command(subcommand)]
    action: Option<Action>,
}
#[derive(Subcommand)]
enum Action {
    Check {
        foreground: String,
        background: String,
        #[arg(long, default_value_t = 4.5)]
        target: f64,
        #[arg(long,default_value="foreground",value_parser=["foreground","background"])]
        adjust: String,
        #[arg(long)]
        json: bool,
    },
    Palette {
        #[arg(required=true,num_args=2..=24)]
        colors: Vec<String>,
        #[arg(long, default_value_t = 4.5)]
        target: f64,
        #[arg(long)]
        json: bool,
    },
}
fn run(action: Action) -> Result<(), String> {
    match action {
        Action::Check {
            foreground,
            background,
            target,
            adjust,
            json,
        } => {
            let a = parse(&foreground)?;
            let b = parse(&background)?;
            let r = assess(a, b);
            let s = suggest(a, b, target, &adjust)?;
            if json {
                println!(
                    "{}",
                    serde_json::to_string_pretty(
                        &serde_json::json!({"assessment":r,"suggestions":s.json()})
                    )
                    .unwrap()
                );
            } else {
                println!(
                    "Foreground: {} Background: {}\nContrast ratio: {:.3}:1",
                    a.hex(),
                    b.hex(),
                    s.original_ratio
                );
                for (name, min) in contrastlens::THRESHOLDS {
                    println!(
                        "{name}: {} (minimum {min}:1)",
                        if s.original_ratio >= min {
                            "PASS"
                        } else {
                            "FAIL"
                        }
                    );
                }
                if !s.attainable {
                    println!(
                        "Target unavailable; best {} ({:.3}:1)",
                        s.best.hex(),
                        s.best_ratio
                    );
                }
                for a in s.alternatives {
                    println!(
                        "{} · {} · {:.3}:1 · {}",
                        a.color.hex(),
                        a.direction,
                        a.ratio,
                        if a.hue_preserved {
                            "approx. hue retained"
                        } else {
                            "hue not retained"
                        }
                    );
                }
                println!("Opaque sRGB pair only; not a full WCAG assessment.");
            }
        }
        Action::Palette {
            colors,
            target,
            json,
        } => {
            let c = colors
                .iter()
                .map(|s| parse(s))
                .collect::<Result<Vec<_>, _>>()?;
            let m = matrix(&c, target)?;
            if json {
                println!("{}", serde_json::to_string_pretty(&m).unwrap());
            } else {
                println!("Rows=foreground; columns=background; target {target}:1");
                print!("          ");
                for x in &c {
                    print!("{:>11}", x.hex());
                }
                println!();
                for a in &c {
                    print!("{:>8}  ", a.hex());
                    for b in &c {
                        let r = contrastlens::ratio(*a, *b);
                        print!("{:7.3} {:>2} ", r, if r >= target { "OK" } else { "NO" });
                    }
                    println!();
                }
            }
        }
    }
    Ok(())
}
fn main() {
    let a = Args::parse();
    if a.gui {
        #[cfg(feature = "gui")]
        {
            if let Err(e) = gui::launch() {
                eprintln!("GUI unavailable: {e}");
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
    if let Some(action) = a.action {
        if let Err(e) = run(action) {
            eprintln!("Error: {e}");
            std::process::exit(2)
        }
    } else {
        use clap::CommandFactory;
        Args::command().print_help().unwrap()
    }
}
#[cfg(feature = "gui")]
mod gui;
