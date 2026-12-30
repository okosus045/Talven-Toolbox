use clap::{Parser,Subcommand};
use readabilitylens::*;
use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]
struct Args{#[command(subcommand)]cmd:Option<Cmd>}
#[derive(Subcommand)]enum Cmd{
 Inspect{#[arg(long,conflicts_with="stdin",required_unless_present="stdin")]file:Option<PathBuf>,#[arg(long)]stdin:bool,#[arg(long,default_value_t=200)]wpm:usize,#[arg(long,default_value_t=25)]long_at:usize,#[arg(long,default_value_t=3)]phrase_size:usize,#[arg(long)]english_flesch:bool,#[arg(long)]report:Option<PathBuf>},Gui
}
fn run()->Result<(),String>{match Args::parse().cmd{
 Some(Cmd::Inspect{file,stdin:_,wpm,long_at,phrase_size,english_flesch,report})=>{
 let t=if let Some(p)=file{load_text(&p)?}else{read_text(std::io::stdin().lock())?};let a=analyze(&t,wpm,long_at,phrase_size,english_flesch)?;
 if let Some(p)=report{export_report(&p,&a)?}println!("{}",serde_json::to_string_pretty(&a.report).map_err(|e|e.to_string())?);Ok(())
 },_=>{
 #[cfg(feature="gui")]{gui::launch()}
 #[cfg(not(feature="gui"))]{Err("GUI feature not built".into())}
 }
}}
fn main(){if let Err(e)=run(){eprintln!("ReadabilityLens: {e}");std::process::exit(1)}}
