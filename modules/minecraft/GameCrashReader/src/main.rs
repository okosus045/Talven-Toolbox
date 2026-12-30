use clap::Parser;use gamecrashreader::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[arg(long,conflicts_with="file")]gui:bool,#[arg(long)]file:Option<PathBuf>,#[arg(long)]json:bool}
fn run()->Res<()>{let a=Args::parse();if a.gui{#[cfg(feature="gui")]{return gui::launch()}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 let p=a.file.ok_or("Choose --file or --gui")?;let r=analyze(&read_log(&p)?)?;if a.json{println!("{}",serde_json::to_string_pretty(&r).map_err(|_|"Report serialization failed")?)}else{print!("{}",render(&r))}Ok(())}
fn main(){if let Err(e)=run(){eprintln!("GameCrashReader: {e}");std::process::exit(2)}}
