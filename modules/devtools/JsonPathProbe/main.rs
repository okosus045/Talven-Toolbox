use clap::Parser;
use jsonpathprobe::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "")]
    pointer: String,
    #[arg(long)]
    include_value: bool,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    if a.gui || a.file.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let v = parse(&common::read(&a.file.unwrap(), 8 * 1024 * 1024)?)?;
    let r = probe(&v, &a.pointer, a.include_value)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Found {} • type {:?} • length {:?}",
            r.found, r.value_type, r.length
        );
        if let Some(v) = r.value {
            println!("{}", serde_json::to_string_pretty(&v)?);
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        pointer: String,
        include: bool,
        r: Option<Report>,
        msg: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("JsonPathProbe");ui.small("Local JSON Pointer selection • read-only");ui.separator();ui.horizontal(|ui|{if ui.button("Select JSON").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});ui.horizontal(|ui|{ui.label("Pointer");if ui.text_edit_singleline(&mut self.pointer).changed(){self.r=None}});if ui.checkbox(&mut self.include,"Include selected value (may be private)").changed(){self.r=None}if ui.button("Probe selected JSON").clicked(){self.r=None;match (||{let v=parse(&common::read(self.path.as_ref().ok_or("Select JSON")?,8*1024*1024)?)?;probe(&v,&self.pointer,self.include)})(){Ok(r)=>{self.msg=format!("Found {} • type {:?} • length {:?}",r.found,r.value_type,r.length);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("probe.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}if r.value_included{let s=serde_json::to_string_pretty(&r.value).unwrap_or_default();let mut preview:String=s.chars().take(50000).collect();e::ScrollArea::vertical().show(ui,|ui|{ui.add(e::TextEdit::multiline(&mut preview).desired_width(f32::INFINITY).desired_rows(20).interactive(false));});if s.chars().count()>50000{ui.small("Preview first 50,000 characters; export includes full selected value.");}}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "JsonPathProbe",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                pointer: a.pointer,
                include: a.include_value,
                r: None,
                msg: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
