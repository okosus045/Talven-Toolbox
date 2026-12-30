use clap::Parser;use docdiff::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{left:Option<PathBuf>,right:Option<PathBuf>,#[arg(long)]gui:bool,#[arg(long,default_value="utf-8")]left_encoding:String,#[arg(long,default_value="utf-8")]right_encoding:String,#[arg(long)]ignore_whitespace:bool,#[arg(long)]ignore_line_endings:bool,#[arg(long)]json:bool,#[arg(long)]output:Option<PathBuf>,#[arg(long)]patch_output:Option<PathBuf>,#[arg(long)]include_content:bool}
fn run()->Res<i32>{let a=Args::parse();if a.gui||a.left.is_none()&&a.right.is_none(){#[cfg(feature="gui")]{gui::launch(a.left,a.right)?;return Ok(0)}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 if a.patch_output.is_some()!=a.include_content{return Err("Patch requires --patch-output and --include-content together".into())}
 if let(Some(p),Some(q))=(&a.output,&a.patch_output){if p==q{return Err("Report and patch must use separate new paths".into())}}
 for p in [&a.output,&a.patch_output].into_iter().flatten(){if std::fs::symlink_metadata(p).is_ok(){return Err("Output exists; choose new filename".into())}}
 let(l,lm)=read_text(&a.left.ok_or("Choose both files")?,&a.left_encoding)?;let(r,rm)=read_text(&a.right.ok_or("Choose both files")?,&a.right_encoding)?;
 let c=compare(&l,&r,Options{ignore_whitespace:a.ignore_whitespace,ignore_line_endings:a.ignore_line_endings},Some(&lm),Some(&rm))?;
 if let Some(p)=a.output{save_report(&p,&c.report)?}if let Some(p)=a.patch_output{save_patch(&p,&c,true)?}
 if a.json{println!("{}",serde_json::to_string_pretty(&c.report).map_err(|_|"Report serialization failed")?)}else{print!("{}",render(&c.report))}Ok(if c.report["equal_under_options"]==true{0}else{2})}
fn main(){match run(){Ok(code)=>std::process::exit(code),Err(e)=>{eprintln!("DocDiff: {e}");std::process::exit(1)}}}
