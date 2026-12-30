use clap::Parser;use mailinspect::*;use std::{path::{Path,PathBuf},io::Write};
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{eml:Option<PathBuf>,#[arg(long)]gui:bool,#[arg(long,default_value_t=30.)]timeout:f64,#[arg(long)]include_filenames:bool,#[arg(long)]json:bool,#[arg(long)]output:Option<PathBuf>}
fn run()->Res<i32>{let a=Args::parse();if a.gui||a.eml.is_none(){#[cfg(feature="gui")]{gui::launch(a.eml)?;return Ok(0)}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 if let Some(p)=&a.output{if std::fs::symlink_metadata(p).is_ok(){return Err("Output exists; choose new filename".into())}}
 let r=inspect(&a.eml.unwrap(),a.timeout,None,a.include_filenames)?;if let Some(p)=a.output{save_new(&r,&p)?}if a.json{println!("{}",serde_json::to_string_pretty(&r).map_err(|_|"Report serialization failed")?)}else{print!("{}",render(&r))}Ok(if r["partial"]==true||r["findings"].as_array().is_some_and(|a|a.iter().any(|f|f["severity"]=="risk")){2}else{0})}
fn worker(args:&[std::ffi::OsString])->Res<()>{
 if args.len()!=5{return Err("Invalid worker args".into())}worker_limits();let include=args[3]=="1";let timeout=args[4].to_str().and_then(|s|s.parse::<f64>().ok()).ok_or("Invalid timeout")?;let r=worker_read(Path::new(&args[2]),include,timeout)?;let out=serde_json::to_vec(&r).map_err(|_|"Report serialization failed")?;if out.len()>MAX_STDOUT{return Err("Parser output exceeds safe limit".into())}std::io::stdout().lock().write_all(&out).map_err(|_|"Parser output failed".into())
}
fn main(){let args:Vec<_>=std::env::args_os().collect();if args.get(1).is_some_and(|a|a=="__worker"){std::process::exit(if worker(&args).is_ok(){0}else{1})}
 match run(){Ok(code)=>std::process::exit(code),Err(e)=>{eprintln!("MailInspect: {e}");std::process::exit(1)}}}
