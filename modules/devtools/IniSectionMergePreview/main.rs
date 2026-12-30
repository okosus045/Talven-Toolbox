use clap::Parser;
use inisectionmergepreview::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    left: Option<PathBuf>,
    right: Option<PathBuf>,
    #[arg(long, default_value = "error")]
    conflict: String,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    report: Option<PathBuf>,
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
    if a.gui || (a.left.is_none() && a.right.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let x = parse(&common::read(
        &a.left.ok_or("Select left")?,
        2 * 1024 * 1024,
    )?)?;
    let y = parse(&common::read(
        &a.right.ok_or("Select right")?,
        2 * 1024 * 1024,
    )?)?;
    let r = preview(&x, &y);
    if let Some(p) = a.output {
        common::write_new(&p, merge(&x, &y, &a.conflict)?.as_bytes())?
    }
    if let Some(p) = a.report {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Left-only {} Right-only {} Identical {} Conflicts {}",
            r.left_only_keys,
            r.right_only_keys,
            r.identical_keys,
            r.conflicts.len()
        );
        for c in r.conflicts {
            println!("[{}] {}", c.section, c.key)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        left: Option<PathBuf>,
        right: Option<PathBuf>,
        policy: String,
        docs: Option<(Ini, Ini)>,
        r: Option<Report>,
        merged: Option<String>,
        msg: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::SidePanel::left("controls").default_width(430.).show(ctx,|ui|{ui.heading("IniSectionMergePreview");ui.small("Conflict preview • explicit new merged copy");for(label,p)in[("Select left INI",&mut self.left),("Select right INI",&mut self.right)]{ui.horizontal(|ui|{if ui.button(label).clicked(){if let Some(x)=rfd::FileDialog::new().pick_file(){*p=Some(x);self.docs=None;self.r=None;self.merged=None}}ui.label(p.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});}if ui.button("Preview conflicts").clicked(){self.docs=None;self.r=None;self.merged=None;match (||->Result<(Ini,Ini)>{Ok((parse(&common::read(self.left.as_ref().ok_or("Select left")?,2*1024*1024)?)?,parse(&common::read(self.right.as_ref().ok_or("Select right")?,2*1024*1024)?)?))})(){Ok((x,y))=>{let r=preview(&x,&y);self.msg=format!("{} left-only • {} right-only • {} identical • {} conflicts",r.left_only_keys,r.right_only_keys,r.identical_keys,r.conflicts.len());self.r=Some(r);self.docs=Some((x,y));},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{e::ScrollArea::vertical().max_height(240.).show(ui,|ui|{for c in &r.conflicts{ui.label(format!("[{}] {}",c.section,c.key));}});if ui.button("Export conflict JSON (no values)").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("merge-preview.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}}let old=self.policy.clone();e::ComboBox::from_label("Conflict policy").selected_text(&self.policy).show_ui(ui,|ui|{for n in["error","left","right"]{ui.selectable_value(&mut self.policy,n.into(),n);}});if old!=self.policy{self.merged=None}if let Some((x,y))=&self.docs{if ui.button("Generate merged preview (includes values)").clicked(){self.merged=None;match merge(x,y,&self.policy){Ok(s)=>self.merged=Some(s),Err(e)=>self.msg=e.to_string()}}}if let Some(s)=&self.merged{if ui.button("Save NEW merged INI").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("merged.ini").save_file(){self.msg=common::write_new(&p,s.as_bytes()).map(|_|"Saved new INI".into()).unwrap_or_else(|e|e.to_string());}}}ui.small("Comments/formatting omitted. Merged copy includes supplied secret values; review before sharing.");});
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("Merged value preview");
                if let Some(s) = &self.merged {
                    let mut v: String = s.chars().take(50000).collect();
                    e::ScrollArea::vertical().show(ui, |ui| {
                        ui.add(
                            e::TextEdit::multiline(&mut v)
                                .desired_width(f32::INFINITY)
                                .desired_rows(25)
                                .interactive(false),
                        );
                    });
                    if s.chars().count() > 50000 {
                        ui.small("Preview limited; saved file full.");
                    }
                }
            });
        }
    }
    eframe::run_native(
        "IniSectionMergePreview",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                left: a.left,
                right: a.right,
                policy: a.conflict,
                docs: None,
                r: None,
                merged: None,
                msg: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
