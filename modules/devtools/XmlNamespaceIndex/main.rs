use clap::Parser;
use std::path::PathBuf;
use xmlnamespaceindex::*;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    include_names: bool,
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
    let r = index(
        &common::read(&a.file.unwrap(), 8 * 1024 * 1024)?,
        a.include_names,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} elements • {} attributes • {} used namespace URIs • depth {}",
            r.elements, r.attributes, r.used_namespace_uris, r.max_element_depth
        );
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        names: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("XmlNamespaceIndex");ui.small("Local XML namespace inventory • DTD/entities disabled");ui.horizontal(|ui|{if ui.button("Select XML").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});if ui.checkbox(&mut self.names,"Include expanded names / namespace URIs").changed(){self.r=None}if ui.button("Index XML").clicked(){self.r=None;match self.path.as_ref().ok_or_else(|| -> Box<dyn std::error::Error+Send+Sync>{"Select XML".into()}).and_then(|p|common::read(p,8*1024*1024)).and_then(|s|index(&s,self.names)){Ok(r)=>{self.msg=format!("{} elements • {} attributes • {} used URIs • max depth {}",r.elements,r.attributes,r.used_namespace_uris,r.max_element_depth);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("{} distinct element names • {} distinct attribute names • {} in-scope URIs",r.distinct_element_names,r.distinct_attribute_names,r.in_scope_namespace_uris));ui.horizontal(|ui|{ui.label("Filter names");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("xml-index.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});e::ScrollArea::vertical().show(ui,|ui|{let f=self.filter.to_lowercase();for(label,v)in[("Elements",&r.element_names),("Attributes",&r.attribute_names)]{if let Some(v)=v{ui.heading(label);for n in v.iter().filter(|n|format!("{:?} {}",n.namespace,n.local_name).to_lowercase().contains(&f)){ui.label(format!("{:?}:{} • {}",n.namespace,n.local_name,n.count));}}}});ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "XmlNamespaceIndex",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                names: a.include_names,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
