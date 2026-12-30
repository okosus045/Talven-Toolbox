use clap::{Parser,Subcommand};use textlens::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[command(subcommand)]mode:Option<Mode>}
#[derive(Subcommand)]enum Mode{
 Inspect{#[arg(long,conflicts_with="stdin",required_unless_present="stdin")]file:Option<PathBuf>,#[arg(long)]stdin:bool,#[arg(long,default_value="utf-8")]encoding:String,#[arg(long)]json:bool,#[arg(long)]output:Option<PathBuf>},
 Clean{input:PathBuf,output:PathBuf,#[arg(long,default_value="utf-8")]encoding:String,#[arg(long,default_value="none")]normalize:String,#[arg(long,default_value="preserve")]line_endings:String,#[arg(long)]remove_bidi:bool,#[arg(long)]remove_zero_width:bool,#[arg(long)]remove_controls:bool,#[arg(long)]normalize_nbsp:bool},Gui}
fn run()->Res<()>{match Args::parse().mode{
 Some(Mode::Inspect{file,stdin:_,encoding,json,output})=>{let (t,m)=if let Some(p)=file{load(&p,&encoding)?}else{read_reader(std::io::stdin().lock(),&encoding)?};let r=analyze(&t,Some(&m))?;if let Some(p)=output{save_report(&p,&r)?}if json{println!("{}",serde_json::to_string_pretty(&r).map_err(|_|"Report serialization failed")?)}else{print!("{}",render(&r))}Ok(())},
 Some(Mode::Clean{input,output,encoding,normalize,line_endings,remove_bidi,remove_zero_width,remove_controls,normalize_nbsp})=>{let(t,_)=load(&input,&encoding)?;let r=cleanup(&t,&Cleanup{normalization:normalize,line_endings,remove_bidi,remove_zero_width,remove_controls,normalize_nbsp})?;save_bytes(&output,r.as_bytes())?;println!("New UTF-8 file created. Code points: {} -> {}; changed: {}",t.chars().count(),r.chars().count(),r!=t);Ok(())},
 _=>{#[cfg(feature="gui")]{gui::launch()}#[cfg(not(feature="gui"))]{Err("GUI feature not built".into())}}
}}
fn main(){if let Err(e)=run(){eprintln!("TextLens: {e}");std::process::exit(1)}}
