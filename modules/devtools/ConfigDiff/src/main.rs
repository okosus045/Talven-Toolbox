use clap::Parser;use configdiff::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{old:Option<PathBuf>,new:Option<PathBuf>,#[arg(long,value_parser=["json","ini","toml"])]old_format:Option<String>,#[arg(long,value_parser=["json","ini","toml"])]new_format:Option<String>,#[arg(long,default_value_t=10000)]max_changes:usize,#[arg(long)]paths_only:bool,#[arg(long)]json:bool,#[arg(long)]gui:bool}
fn run()->Res<()>{let a=Args::parse();if a.gui{#[cfg(feature="gui")]{return gui::launch(a.old,a.new)}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 let old=a.old.ok_or("Select two configurations or --gui")?;let new=a.new.ok_or("Select two configurations or --gui")?;let r=compare_files(&old,&new,a.old_format.as_deref(),a.new_format.as_deref(),a.max_changes,a.paths_only,None)?;
 if a.json{println!("{}",serde_json::to_string_pretty(&r).map_err(|_|"Report serialization failed")?)}else{print!("{}",format_report(&r))}Ok(())}
fn main(){if let Err(e)=run(){eprintln!("ConfigDiff: {e}");std::process::exit(2)}}
