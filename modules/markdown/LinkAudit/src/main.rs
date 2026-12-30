use clap::{Parser,Subcommand};use linkaudit::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[command(subcommand)]cmd:Option<Cmd>}
#[derive(Subcommand)]enum Cmd{Gui,Check{folder:PathBuf,#[arg(long)]site_root_links:bool,#[arg(long)]redacted:bool,#[arg(long)]output:Option<PathBuf>}}
fn run()->Res<i32>{match Args::parse().cmd{
 Some(Cmd::Check{folder,site_root_links,redacted:r,output})=>{let mut result=audit(&folder,site_root_links,Limits::default(),None)?;if r{result=redacted(&result)}if let Some(p)=output{write_report(&result,&p)?}print!("{}",describe(&result));Ok(if result["records"].as_array().is_some_and(|a|a.iter().any(|r|r["level"]=="error")){1}else{0})},
 _=>{#[cfg(feature="gui")]{gui::launch()?;Ok(0)}#[cfg(not(feature="gui"))]{Err("GUI feature not built".into())}}
}}
fn main(){match run(){Ok(code)=>std::process::exit(code),Err(e)=>{eprintln!("LinkAudit: {e}");std::process::exit(2)}}}
