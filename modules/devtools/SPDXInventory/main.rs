use clap::Parser;
use spdxinventory::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    include_packages: bool,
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
    let r = summarize(&read(&a.file.unwrap())?, a.include_packages)?;
    if let Some(p) = a.output {
        save(&r, &p)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} • {} packages • {} files • {} relationships",
            r.version, r.package_count, r.file_count, r.relationship_count
        );
        println!(
            "{} duplicate IDs • {} invalid IDs • {} unresolved local refs",
            r.duplicate_ids, r.invalid_ids, r.unresolved_local_reference_count
        );
        println!("{:?}", r.declared_status);
        if let Some(p) = &r.packages {
            for v in p {
                println!("{} {:?}: {}", v.name, v.version, v.declared)
            }
        }
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        include: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("SPDXInventory");ui.small("Local manifest inventory • no remote lookups");ui.separator();ui.horizontal(|ui|{if ui.button("Select SPDX JSON").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});if ui.checkbox(&mut self.include,"Include package names, versions and license expressions").changed(){self.r=None}if ui.button("Summarize manifest").clicked(){self.r=None;match (||summarize(&read(self.path.as_ref().ok_or("Select a manifest")?)?,self.include))(){Ok(r)=>{self.msg=format!("{} • {} packages • {} files • {} relationships",r.version,r.package_count,r.file_count,r.relationship_count);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("ID problems: {} duplicates, {} invalid; unresolved local reference endpoints: {}",r.duplicate_ids,r.invalid_ids,r.unresolved_local_reference_count));ui.label(format!("External/special reference endpoints: {} (not fetched)",r.external_or_special_reference_count));ui.separator();ui.columns(2,|cols|{for(i,m)in[&r.declared_status,&r.concluded_status].into_iter().enumerate(){cols[i].heading(if i==0{"Declared license"}else{"Concluded license"});for(k,v)in m{cols[i].label(format!("{k}: {v}"));}}});ui.horizontal(|ui|{if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("inventory.json").save_file(){self.msg=save(r,&p).map(|_|"Saved new report".into()).unwrap_or_else(|e|e.to_string());}}ui.label("Filter packages");ui.text_edit_singleline(&mut self.filter);});if let Some(p)=&r.packages{e::ScrollArea::vertical().show(ui,|ui|{for v in p.iter().filter(|v|format!("{} {}",v.name,v.declared).to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} {:?} • declared {} • concluded {}",v.name,v.version,v.declared,v.concluded));}});}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "SPDXInventory",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                include: a.include_packages,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
