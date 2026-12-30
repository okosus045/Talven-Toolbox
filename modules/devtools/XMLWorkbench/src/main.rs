use clap::Parser;use xmlworkbench::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[arg(long,conflicts_with="file")]gui:bool,#[arg(long)]file:Option<PathBuf>,#[arg(long)]pretty_copy:Option<PathBuf>,#[arg(long)]accept_whitespace_changes:bool}
fn run()->Res<()>{let a=Args::parse();if a.gui{#[cfg(feature="gui")]{return gui::launch()}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 if a.pretty_copy.is_some()&&!a.accept_whitespace_changes{return Err("Pretty formatting may alter significant whitespace; use --accept-whitespace-changes".into())}
 let b=read_document(&a.file.ok_or("Choose --file or --gui")?)?;let r=inspect(&b)?;if let Some(p)=a.pretty_copy{save_new(&p,&pretty(&b)?)?}println!("{}",serde_json::to_string_pretty(&r.report).map_err(|_|"Report serialization failed")?);Ok(())}
fn main(){if let Err(e)=run(){eprintln!("XMLWorkbench: {e}");std::process::exit(2)}}
