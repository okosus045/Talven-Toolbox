use clap::Parser;
use maketargetindex::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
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
    let r = index(&common::read(&a.file.unwrap(), 4 * 1024 * 1024)?)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} targets • {} rule lines • {} recipe lines skipped • {} unsupported",
            r.targets.len(),
            r.rule_lines,
            r.skipped_recipe_lines,
            r.unsupported_lines
        );
        for t in r.targets {
            println!("{} → {}", t.name, t.dependencies.join(", "))
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        text: String,
        r: Option<Report>,
        msg: String,
        filter: String,
        phony: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("MakeTargetIndex");ui.small("Literal target index • no make execution");ui.horizontal(|ui|{if ui.button("Select Makefile").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match common::read(&p,4*1024*1024){Ok(s)=>{self.text=s;self.r=None},Err(e)=>self.msg=e.to_string()}}}if ui.button("Index literal rules").clicked(){self.r=None;match index(&self.text){Ok(r)=>{self.msg=format!("{} targets • {} rule lines • {} recipe lines skipped • {} unsupported",r.targets.len(),r.rule_lines,r.skipped_recipe_lines,r.unsupported_lines);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}});if ui.add(e::TextEdit::multiline(&mut self.text).desired_rows(6).desired_width(f32::INFINITY).char_limit(4*1024*1024)).changed(){self.r=None}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("{} dependency names • {} without literal target rules",r.distinct_dependency_names,r.unresolved_target_names.len()));ui.horizontal(|ui|{ui.label("Filter targets");ui.text_edit_singleline(&mut self.filter);ui.checkbox(&mut self.phony,"Phony only");if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("targets.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});e::ScrollArea::vertical().show(ui,|ui|{for t in r.targets.iter().filter(|t|(!self.phony||t.declared_phony)&&t.name.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} {} • lines {:?} → {}",t.name,if t.declared_phony{"[phony]"}else{""},t.lines,t.dependencies.join(", ")));}});ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "MakeTargetIndex",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (text, msg) = match a.file.as_ref().map(|p| common::read(p, 4 * 1024 * 1024)) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (String::new(), String::new()),
            };
            Ok(Box::new(App {
                text,
                r: None,
                msg,
                filter: String::new(),
                phony: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
