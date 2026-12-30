use clap::Parser;use markdownoutline::*;use std::path::PathBuf;
#[cfg(feature="gui")]mod gui;
#[derive(Parser)]#[command(version)]struct Args{files:Vec<PathBuf>,#[arg(long)]json:bool,#[arg(long)]include_headings:bool,#[arg(long)]toc_output:Option<PathBuf>,#[arg(long)]gui:bool}
fn run()->Res<()>{let a=Args::parse();if a.gui{#[cfg(feature="gui")]{return gui::launch(a.files)}#[cfg(not(feature="gui"))]{return Err("GUI feature not built".into())}}
 if !(1..=MAX_FILES).contains(&a.files.len()){return Err("Select 1–32 Markdown files or --gui".into())}
 if a.toc_output.is_some()&&a.files.len()!=1{return Err("--toc-output needs one input".into())}
 let outlines:Vec<_>=a.files.iter().map(|p|load(p,None)).collect::<Res<_>>()?;
 if let Some(p)=a.toc_output{write_toc(&outlines[0],&p)?}
 if a.json{let r:Vec<_>=outlines.iter().map(|o|o.report(a.include_headings)).collect();let v=if r.len()==1{r.into_iter().next().unwrap()}else{serde_json::json!(r)};println!("{}",serde_json::to_string_pretty(&v).map_err(|e|e.to_string())?)}
 else{println!("{}",outlines.iter().map(|o|format_report(o,a.include_headings)).collect::<Vec<_>>().join("\n\n"));}Ok(())}
fn main(){if let Err(e)=run(){eprintln!("Error: {e}");std::process::exit(2)}}
