use clap::{Parser,Subcommand};use jsonworkbench::*;use std::{path::PathBuf,io::Write};
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{#[command(subcommand)]cmd:Option<Cmd>}
#[derive(Subcommand)]enum Cmd{
 Check{#[arg(long)]file:PathBuf,#[arg(long)]schema:Option<PathBuf>,#[arg(long)]json:bool},
 Format{#[arg(long)]file:PathBuf,#[arg(long,default_value="pretty")]style:String,#[arg(long,default_value_t=2)]indent:usize,#[arg(long)]output:Option<PathBuf>},Gui}
fn run()->Res<i32>{match Args::parse().cmd{
 Some(Cmd::Check{file,schema,json})=>{let d=parse_file(&file,None)?;let mut r=d.report.clone();let mut ok=r["valid"]==true;if let Some(p)=schema{let s=parse_file(&p,None)?;let schema=schema::schema_check(&d,&s,None);ok&=schema["valid"]==true;r["schema"]=schema;}if json{println!("{}",serde_json::to_string_pretty(&r).map_err(|_|"Report serialization failed")?)}else{println!("JSON validity: {} · Complete: {} · Nodes: {} · Duplicate keys: {}",r["valid"],r["complete"],r["node_count"],r["duplicate_keys"]);if let Some(a)=r["issues"].as_array(){for i in a{println!("Line {}, column {}: {} — {}",i["line"],i["column"],i["code"],i["message"])}}if let Some(s)=r.get("schema"){println!("Local schema subset: {} · Valid: {}",s["status"],s["valid"]);if let Some(a)=s["issues"].as_array(){for i in a{println!("Line {}, column {}: {}",i["line"],i["column"],i["keyword"])}}}println!("Diagnostics omit original property names, values and paths.");}Ok(if ok{0}else{1})},
 Some(Cmd::Format{file,style,indent,output})=>{let d=parse_file(&file,None)?;let s=format(&d,&style,indent,None)?;if let Some(p)=output{save_new(&p,s.as_bytes())?}else{eprintln!("Privacy warning: formatted JSON includes source content.");std::io::stdout().lock().write_all(s.as_bytes()).map_err(|_|"Output write failed")?}Ok(0)},
 _=>{#[cfg(feature="gui")]{gui::launch()?;Ok(0)}#[cfg(not(feature="gui"))]{Err("GUI feature not built".into())}}
}}
fn main(){match run(){Ok(code)=>std::process::exit(code),Err(e)=>{eprintln!("JsonWorkbench: {e}");std::process::exit(if e=="Operation cancelled"{130}else{2})}}}
