use clap::Parser;
use packageversionsetdiff::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long)]
    include_details: bool,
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
        &a.old.ok_or("Select old list")?,
        2 * 1024 * 1024,
    )?)?;
    let y = parse(&common::read(
        &a.new.ok_or("Select new list")?,
        2 * 1024 * 1024,
    )?)?;
    let r = compare(&x, &y, a.include_details);
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Added {} Removed {} Upgraded {} Downgraded {} Metadata-only {} Unchanged {}",
            r.added, r.removed, r.upgraded, r.downgraded, r.metadata_only, r.unchanged
        )
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        old: String,
        new: String,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
        kind: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("PackageVersionSetDiff");ui.small("Manual SemVer lists • no registry or install");ui.columns(2,|cols|{for(i,(label,s))in[("Old list",&mut self.old),("New list",&mut self.new)].into_iter().enumerate(){let ui=&mut cols[i];ui.label(label);if ui.button("Select list file").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match common::read(&p,2*1024*1024){Ok(x)=>{*s=x;self.r=None},Err(e)=>self.msg=e.to_string()}}}if ui.add(e::TextEdit::multiline(s).desired_width(f32::INFINITY).desired_rows(7).char_limit(2*1024*1024)).changed(){self.r=None}}});if ui.checkbox(&mut self.details,"Include package names/version details").changed(){self.r=None}if ui.button("Compare version sets").clicked(){self.r=None;match (||->Result<Report>{Ok(compare(&parse(&self.old)?,&parse(&self.new)?,self.details))})(){Ok(r)=>{self.msg=format!("{} added • {} removed • {} upgraded • {} downgraded • {} metadata-only • {} unchanged",r.added,r.removed,r.upgraded,r.downgraded,r.metadata_only,r.unchanged);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.horizontal(|ui|{ui.label("Filter names");ui.text_edit_singleline(&mut self.filter);e::ComboBox::from_label("Kind").selected_text(&self.kind).show_ui(ui,|ui|{for n in["all","added","removed","upgraded","downgraded","build-metadata-only"]{ui.selectable_value(&mut self.kind,n.into(),n);}});if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("version-set-diff.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});if let Some(v)=&r.changes{e::ScrollArea::vertical().show(ui,|ui|{for x in v.iter().filter(|x|(self.kind=="all"||x.kind==self.kind)&&x.name.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} • {:?} → {:?} • {}",x.name,x.old,x.new,x.kind));}});}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "PackageVersionSetDiff",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let read = |p: Option<PathBuf>| {
                p.map(|p| common::read(&p, 2 * 1024 * 1024))
                    .transpose()
                    .map(|s| s.unwrap_or_default())
            };
            let (old, new, msg) = match (read(a.old), read(a.new)) {
                (Ok(x), Ok(y)) => (x, y, String::new()),
                (Err(e), _) | (_, Err(e)) => (String::new(), String::new(), e.to_string()),
            };
            Ok(Box::new(App {
                old,
                new,
                details: a.include_details,
                r: None,
                msg,
                filter: String::new(),
                kind: "all".into(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
