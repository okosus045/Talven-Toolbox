use clap::{Parser,Subcommand,Args};use frametimechart::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Cli{#[command(subcommand)]cmd:Option<Cmd>}
#[derive(Args)]struct Settings{#[arg(long)]frame:usize,#[arg(long)]time:Option<usize>,#[arg(long,default_value="ms")]unit:String,#[arg(long,default_value="s")]time_unit:String,#[arg(long,default_value_t=50.)]spike:f64,#[arg(long)]export:Option<PathBuf>}
#[derive(Subcommand)]enum Cmd{List{csv:PathBuf},Analyze{csv:PathBuf,#[command(flatten)]opts:Settings},Compare{csv:PathBuf,other:PathBuf,#[arg(long)]other_frame:Option<usize>,#[arg(long)]other_time:Option<usize>,#[command(flatten)]opts:Settings},Gui}
fn report(p:&PathBuf,o:&Settings,frame:usize,time:Option<usize>)->Res<serde_json::Value>{analyze(&load(p,None)?,frame,time,&o.unit,&o.time_unit,o.spike,None)}
fn print(v:serde_json::Value,path:Option<PathBuf>)->Res<()>{if let Some(p)=path{write_report(&p,&v)?}println!("{}",serde_json::to_string_pretty(&v).map_err(|e|e.to_string())?);Ok(())}
fn run()->Res<()>{match Cli::parse().cmd{
 Some(Cmd::List{csv})=>print(serde_json::json!(load(&csv,None)?.columns.iter().enumerate().map(|(i,s)|serde_json::json!({"column":i+1,"label":s})).collect::<Vec<_>>()),None),
 Some(Cmd::Analyze{csv,opts})=>print(report(&csv,&opts,opts.frame,opts.time)?,opts.export),
 Some(Cmd::Compare{csv,other,other_frame,other_time,opts})=>print(compare(report(&csv,&opts,opts.frame,opts.time)?,report(&other,&opts,other_frame.unwrap_or(opts.frame),other_time.or(opts.time))?)?,opts.export),
 _=>{#[cfg(feature="gui")]{gui::launch()}#[cfg(not(feature="gui"))]{Err("GUI feature not built".into())}}
}}
fn main(){if let Err(e)=run(){eprintln!("FrameTimeChart: {e}");std::process::exit(2)}}
