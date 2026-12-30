use clap::Parser;
use sheetpivot::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(
    version,
    about = "Local categorical aggregation with exact decimal arithmetic"
)]
struct Args {
    table: Option<PathBuf>,
    #[arg(long)]
    group: Vec<String>,
    #[arg(long)]
    numeric: Option<String>,
    #[arg(long, default_value = "auto")]
    separator: String,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long)]
    preview: bool,
    #[arg(long)]
    export: Option<PathBuf>,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn run(a: Args) -> Result<()> {
    if a.gui || a.table.is_none() {
        #[cfg(feature = "gui")]
        {
            return ui::run();
        }
        #[cfg(not(feature = "gui"))]
        {
            return Err("GUI feature not built".into());
        }
    }
    let table = load(&a.table.unwrap(), &a.separator, &a.encoding)?;
    let result = aggregate(&table, &a.group, a.numeric.as_deref())?;
    if let Some(p) = a.export {
        export(&p, &a.group, &result)?;
        eprintln!("Export includes aggregate values/labels; formula-like labels escaped. Review before sharing.");
    }
    if let Some(p) = a.report {
        save_report(&p, &result.report)?;
    }
    let output = if a.preview {
        serde_json::json!({"report":result.report,"local_preview":result.groups.iter().take(MAX_PREVIEW).map(|(k,g)|group_record(k,g,result.report.numeric_selected)).collect::<Vec<_>>()})
    } else {
        serde_json::to_value(result.report).map_err(|e| e.to_string())?
    };
    println!(
        "{}",
        serde_json::to_string_pretty(&output).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    if let Err(e) = run(Args::parse()) {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    struct App {
        path: Option<PathBuf>,
        separator: String,
        encoding: String,
        table: Option<Table>,
        groups: Vec<(String, bool)>,
        numeric: Option<String>,
        preview: bool,
        confirm: bool,
        agg: Option<Aggregates>,
        selected: Vec<String>,
        status: String,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                path: None,
                separator: "auto".into(),
                encoding: "auto".into(),
                table: None,
                groups: vec![],
                numeric: None,
                preview: false,
                confirm: false,
                agg: None,
                selected: vec![],
                status: "Choose a local table.".into(),
            }
        }
    }
    impl App {
        fn clear(&mut self) {
            self.agg = None;
            self.confirm = false;
        }
        fn invalidate(&mut self) {
            self.table = None;
            self.groups.clear();
            self.numeric = None;
            self.clear();
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(ctx,|ui|{
  ui.heading("SheetPivot");ui.label("Local categorical summaries • Exact decimal totals • Read-only originals");
  ui.separator();let mut changed=false;
  ui.horizontal(|ui|{
   if ui.button("Choose local table…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);changed=true;}}
   if let Some(p)=&self.path{ui.label(p.file_name().unwrap_or_default().to_string_lossy());}
   egui::ComboBox::from_id_salt("separator").selected_text(&self.separator).show_ui(ui,|ui|{for n in std::iter::once("auto").chain(DELIMITERS.iter().map(|x|x.0)){changed|=ui.selectable_value(&mut self.separator,n.into(),n).changed();}});
   egui::ComboBox::from_id_salt("encoding").selected_text(&self.encoding).show_ui(ui,|ui|{for n in ENCODINGS{changed|=ui.selectable_value(&mut self.encoding,n.into(),n).changed();}});
  });
  if changed{self.invalidate();}
  if ui.button("Load headers").clicked(){self.invalidate();if let Some(p)=&self.path{match load(p,&self.separator,&self.encoding){Ok(t)=>{self.groups=t.headers.iter().map(|h|(h.clone(),false)).collect();self.status=format!("Loaded {} rows",t.rows.len());self.table=Some(t);},Err(e)=>self.status=e}}}
  ui.separator();ui.label("Group columns");
  let mut changed=false;egui::ScrollArea::vertical().max_height(130.).show(ui,|ui|{for (h,on)in &mut self.groups{changed|=ui.checkbox(on,h.as_str()).changed();}});
  egui::ComboBox::from_label("Numeric column").selected_text(self.numeric.as_deref().unwrap_or("(count only)")).show_ui(ui,|ui|{
   changed|=ui.selectable_value(&mut self.numeric,None,"(count only)").changed();
   for (h,_) in &self.groups{changed|=ui.selectable_value(&mut self.numeric,Some(h.clone()),h.as_str()).changed();}
  });
  changed|=ui.checkbox(&mut self.preview,"Reveal up to 100 aggregate labels locally").changed();if changed{self.clear();}
  if ui.button("Aggregate").clicked(){if let Some(t)=&self.table{let groups=self.groups.iter().filter(|(_,on)|*on).map(|(h,_)|h.clone()).collect::<Vec<_>>();match aggregate(t,&groups,self.numeric.as_deref()){Ok(a)=>{self.agg=Some(a);self.selected=groups;self.status="Aggregation complete.".into();},Err(e)=>{self.clear();self.status=e}}}}
  ui.horizontal(|ui|{
   if ui.button("Save counts JSON…").clicked(){if let Some(a)=&self.agg{if let Some(p)=rfd::FileDialog::new().set_file_name("counts.json").save_file(){self.status=save_report(&p,&a.report).map(|_|"New report saved.".into()).unwrap_or_else(|e|e);}}}
   ui.checkbox(&mut self.confirm,"Export reveals aggregate labels/values");
   if ui.add_enabled(self.confirm&&self.agg.is_some(),egui::Button::new("Export CSV…")).clicked(){if let (Some(a),Some(p))=(&self.agg,rfd::FileDialog::new().set_file_name("summary.csv").save_file()){self.status=export(&p,&self.selected,a).map(|_|"New CSV created.".into()).unwrap_or_else(|e|e);}}
  });
  ui.label("Mean: exact numerator/denominator plus rounded decimal. Formula-like text labels get an apostrophe in CSV.");
  egui::ScrollArea::vertical().max_height((ui.available_height()-32.).max(60.)).show(ui,|ui|{if let Some(a)=&self.agg{ui.monospace(serde_json::to_string_pretty(&a.report).unwrap_or_default());if self.preview{for(k,g)in a.groups.iter().take(MAX_PREVIEW){ui.monospace(serde_json::to_string(&group_record(k,g,a.report.numeric_selected)).unwrap_or_default());}}}});
  ui.label(&self.status);
 });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "SheetPivot",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([900., 680.]),
                ..Default::default()
            },
            Box::new(|cc| {
                cc.egui_ctx.set_visuals(egui::Visuals::dark());
                Ok(Box::<App>::default())
            }),
        )
        .map_err(|e| e.to_string())
    }
}
