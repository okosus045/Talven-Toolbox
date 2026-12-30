use clap::Parser;use pdfproof::{io::*,*};use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version,about="Local PDF structure metadata audit")]struct Args{path:Option<PathBuf>,#[arg(long,default_value_t=30.)]timeout:f64,#[arg(long)]json:bool,#[arg(long)]output:Option<PathBuf>,#[arg(long)]gui:bool}
fn main(){let mut raw=std::env::args_os();raw.next();if raw.next().as_deref()==Some(std::ffi::OsStr::new("__worker")){worker_limits();let r=raw.next().ok_or("Missing PDF").and_then(|p|read_bytes(&PathBuf::from(p),MAX_SIZE).map_err(|_|"Input read failed"));match r{Ok(b)=>{println!("{}",audit(&b));return},Err(_)=>std::process::exit(1)}}
let a=Args::parse();if a.gui||a.path.is_none(){#[cfg(feature="gui")]{if gui::run(a.path).is_ok(){return}}eprintln!("GUI unavailable; supply a PDF path");std::process::exit(1)}
match inspect(&a.path.unwrap(),a.timeout,None){Ok(r)=>{if let Some(p)=a.output{if let Err(e)=save_report(&r,&p){eprintln!("{e}");std::process::exit(1)}}if a.json{println!("{}",serde_json::to_string_pretty(&r).unwrap())}else{print!("{}",render(&r))}if r["status"]!="completed"{std::process::exit(2)}},Err(e)=>{eprintln!("{e}");std::process::exit(1)}}}
