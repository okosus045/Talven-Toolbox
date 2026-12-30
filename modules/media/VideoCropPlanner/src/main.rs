use clap::{ArgGroup, Parser, Subcommand};
use std::path::PathBuf;
use videocropplanner::*;
#[derive(Parser)]
#[command(version, about = "Local still-image crop and letterbox planner")]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,
}
#[derive(Subcommand)]
enum Cmd {
    #[command(group(ArgGroup::new("source").required(true).args(["size","image"])))]
    Plan {
        #[arg(long, num_args = 2)]
        size: Option<Vec<u32>>,
        #[arg(long)]
        image: Option<PathBuf>,
        #[arg(long, num_args = 2, required = true)]
        output: Vec<u32>,
        #[arg(long,default_value="crop",value_parser=["crop","letterbox"])]
        mode: String,
        #[arg(long,num_args=2,default_values=["0.5","0.5"])]
        focal: Vec<f64>,
        #[arg(long)]
        preview: Option<PathBuf>,
    },
    Gui,
}
fn run() -> Result<()> {
    match Cli::parse().cmd {
        Some(Cmd::Plan {
            size,
            image,
            output,
            mode,
            focal,
            preview,
        }) => {
            let im = image.as_deref().map(read_still).transpose()?;
            let (w, h) = if let Some(i) = &im {
                i.dimensions()
            } else {
                let s = size.ok_or("Choose dimensions or still")?;
                (s[0], s[1])
            };
            let p = plan(w, h, output[0], output[1], &mode, focal[0], focal[1])?;
            if let Some(path) = preview {
                export(
                    im.as_ref().ok_or("Preview requires a still image")?,
                    &p,
                    &path,
                )?;
            }
            println!("{}", serde_json::to_string_pretty(&p).unwrap());
            Ok(())
        }
        _ => gui(),
    }
}
#[cfg(feature = "gui")]
mod native;
#[cfg(feature = "gui")]
fn gui() -> Result<()> {
    native::run()
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<()> {
    Err("GUI not compiled; use plan".into())
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(2)
    }
}
