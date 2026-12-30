use clap::Parser;
use csvanomalydesk::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "auto")]
    delimiter: String,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long, default_value_t = 1.5)]
    iqr: f64,
    #[arg(long)]
    include_numeric_summary: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    json: bool,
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
    let t = table::load(&a.file.unwrap(), &a.delimiter, &a.encoding)?;
    let r = analyze(&t, a.iqr, a.include_numeric_summary)?;
    if let Some(p) = a.output {
        save(&r, &p)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Rows={} • duplicate rows={} • blank cells={}",
            r.rows, r.duplicate_rows, r.blank_cells
        );
        for c in &r.profiles {
            println!(
                "{}: blank {}, duplicates {}, outliers {:?}",
                c.header, c.blank, c.duplicate_nonblank, c.outliers
            )
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        delimiter: String,
        encoding: String,
        iqr: f64,
        stats: bool,
        report: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("CsvAnomalyDesk");ui.small("Local data profile • counts, not raw records");ui.separator();ui.horizontal(|ui|{if ui.button("Select table").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.report=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});let old=(self.delimiter.clone(),self.encoding.clone(),self.iqr,self.stats);ui.horizontal(|ui|{e::ComboBox::from_label("Delimiter").selected_text(&self.delimiter).show_ui(ui,|ui|{for n in["auto","comma","tab","semicolon","pipe"]{ui.selectable_value(&mut self.delimiter,n.into(),n);}});e::ComboBox::from_label("Encoding").selected_text(&self.encoding).show_ui(ui,|ui|{for n in table::ENCODINGS{ui.selectable_value(&mut self.encoding,n.into(),n);}});ui.add(e::Slider::new(&mut self.iqr,0.1..=10.).text("IQR multiplier"));});ui.checkbox(&mut self.stats,"Include numeric summary in result/export (may reveal values)");if old!=(self.delimiter.clone(),self.encoding.clone(),self.iqr,self.stats){self.report=None}
if ui.button("Analyze selected table").clicked(){self.report=None;match (||{let t=table::load(self.path.as_ref().ok_or("Select a table")?,&self.delimiter,&self.encoding)?;analyze(&t,self.iqr,self.stats)})(){Ok(r)=>{self.msg=format!("{} rows • {} duplicate rows • {} blank cells • {} rows with blanks",r.rows,r.duplicate_rows,r.blank_cells,r.rows_with_blanks);self.report=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.report{ui.horizontal(|ui|{ui.label("Filter column");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("profile.json").save_file(){self.msg=save(r,&p).map(|_|"Saved new report".into()).unwrap_or_else(|e|e.to_string());}}});e::ScrollArea::both().show(ui,|ui|{e::Grid::new("columns").striped(true).show(ui,|ui|{for h in ["Column","Blank","Distinct","Duplicate","Numeric","Other","IQR outliers","Quartiles (opt-in)"]{ui.strong(h);}ui.end_row();for c in r.profiles.iter().filter(|c|c.header.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(&c.header);for n in[c.blank,c.distinct_nonblank,c.duplicate_nonblank,c.numeric_count,c.non_numeric_count]{ui.label(n.to_string());}ui.label(c.outliers.map(|n|n.to_string()).unwrap_or_else(||"N/A".into()));ui.label(c.numeric_summary.as_ref().map(|s|format!("{:.4} / {:.4} / {:.4}",s.q1,s.median,s.q3)).unwrap_or_default());ui.end_row();}});});ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "CsvAnomalyDesk",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                delimiter: a.delimiter,
                encoding: a.encoding,
                iqr: a.iqr,
                stats: a.include_numeric_summary,
                report: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
