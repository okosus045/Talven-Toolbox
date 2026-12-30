use clap::{Parser,Subcommand};use bookmarkaudit::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[command(subcommand)]cmd:Option<Cmd>}
#[derive(Subcommand)]enum Cmd{Gui{#[arg(long,default_value="en",value_parser=["en","ru"])]lang:String},Audit{file:PathBuf,#[arg(long)]reveal:bool,#[arg(long)]export:Option<PathBuf>}}
fn run()->Res<i32>{match Args::parse().cmd{
 Some(Cmd::Audit{file,reveal,export})=>{let a=audit_file(&file,None)?;println!("{}",serde_json::to_string_pretty(&a.report()).map_err(|_|"Report serialization failed")?);if reveal{let counts=a.duplicate_counts();for b in &a.bookmarks{println!("{}\t{}\t{}\tduplicates={}\t{}",terminal_text(&b.title),terminal_text(&b.folders.join(" / ")),terminal_text(&b.url),b.duplicate_key.as_deref().and_then(|k|counts.get(k)).copied().unwrap_or(0),b.hints.join(","));}}if let Some(p)=export{export_new(&a,&p)?}Ok(if a.status=="complete"{0}else{1})},
 Some(Cmd::Gui{lang})=>{#[cfg(feature="gui")]{gui::launch(lang)?;Ok(0)}#[cfg(not(feature="gui"))]{let _=lang;Err("GUI feature not built".into())}},
 None=>Err("Choose audit or gui".into())
}}
fn main(){match run(){Ok(code)=>std::process::exit(code),Err(e)=>{eprintln!("BookmarkAudit: {e}");std::process::exit(2)}}}
