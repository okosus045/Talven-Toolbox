use apischemadiff::*;
use clap::Parser;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long)]
    include_routes: bool,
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
    if a.gui || (a.old.is_none() && a.new.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let x = parse(&common::read(
        &a.old.ok_or("Select old spec")?,
        8 * 1024 * 1024,
    )?)?;
    let y = parse(&common::read(
        &a.new.ok_or("Select new spec")?,
        8 * 1024 * 1024,
    )?)?;
    let r = compare(&x, &y, a.include_routes);
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Added {} Removed {} Modified {} Unchanged {}",
            r.added, r.removed, r.modified, r.unchanged
        );
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        old: Option<PathBuf>,
        new: Option<PathBuf>,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("ApiSchemaDiff");ui.small("Offline OpenAPI JSON comparison");ui.separator();for(label,p)in[("Select old spec",&mut self.old),("Select new spec",&mut self.new)]{ui.horizontal(|ui|{if ui.button(label).clicked(){if let Some(x)=rfd::FileDialog::new().pick_file(){*p=Some(x);self.r=None}}ui.label(p.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});}if ui.checkbox(&mut self.details,"Include route/method identifiers in report").changed(){self.r=None}if ui.button("Compare specs").clicked(){self.r=None;let res=(||->Result<Report>{let x=parse(&common::read(self.old.as_ref().ok_or("Select old spec")?,8*1024*1024)?)?;let y=parse(&common::read(self.new.as_ref().ok_or("Select new spec")?,8*1024*1024)?)?;Ok(compare(&x,&y,self.details))})();match res{Ok(r)=>{self.msg=format!("{} added • {} removed • {} modified • {} unchanged",r.added,r.removed,r.modified,r.unchanged);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("Parameters {} • request {} • responses {} • security {} • other {}",r.parameters_changed,r.request_changed,r.responses_changed,r.security_changed,r.other_changed));ui.label(format!("Components changed: {} • global security changed: {} • path refs old/new {} / {}",r.components_changed,r.global_security_changed,r.old_path_refs,r.new_path_refs));ui.horizontal(|ui|{ui.label("Filter routes");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("api-diff.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});if let Some(v)=&r.details{e::ScrollArea::vertical().show(ui,|ui|{for x in v.iter().filter(|x|format!("{} {}",x.path,x.method).to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} {} • {} {:?}",x.method,x.path,x.kind,x.changed_fields));}});}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "ApiSchemaDiff",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                old: a.old,
                new: a.new,
                details: a.include_routes,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
