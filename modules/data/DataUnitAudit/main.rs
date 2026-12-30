use clap::Parser;
use dataunitaudit::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "value")]
    value_header: String,
    #[arg(long, default_value = "unit")]
    unit_header: String,
    #[arg(long)]
    expected_unit: Option<String>,
    #[arg(long, default_value = "auto")]
    delimiter: String,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long)]
    include_labels: bool,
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
    let t = table::load(&a.file.unwrap(), &a.delimiter, &a.encoding)?;
    let r = audit(
        &t,
        &a.value_header,
        &a.unit_header,
        &a.expected_unit.ok_or("--expected-unit required")?,
        a.include_labels,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!("Rows {} • numeric {} • missing {} • invalid {} • expected unit {} • unexpected {} • missing unit {}",r.rows,r.valid_numeric,r.missing_numeric,r.invalid_numeric,r.expected_unit_rows,r.unexpected_unit_rows,r.missing_unit_rows);
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        value: String,
        unit: String,
        expected: String,
        delimiter: String,
        encoding: String,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("DataUnitAudit");ui.small("Local numeric/unit consistency audit • no conversions");ui.separator();if ui.button("Select CSV/TSV").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());let old=(self.value.clone(),self.unit.clone(),self.expected.clone(),self.delimiter.clone(),self.encoding.clone(),self.details);for(label,s)in[("Numeric value header",&mut self.value),("Unit label header",&mut self.unit),("Expected exact unit label",&mut self.expected)]{ui.horizontal(|ui|{ui.label(label);ui.text_edit_singleline(s);});}ui.horizontal(|ui|{e::ComboBox::from_label("Delimiter").selected_text(&self.delimiter).show_ui(ui,|ui|{for n in["auto","comma","tab","semicolon","pipe"]{ui.selectable_value(&mut self.delimiter,n.into(),n);}});e::ComboBox::from_label("Encoding").selected_text(&self.encoding).show_ui(ui,|ui|{for n in table::ENCODINGS{ui.selectable_value(&mut self.encoding,n.into(),n);}});});ui.checkbox(&mut self.details,"Show unit labels in report (may expose cell values)");if old!=(self.value.clone(),self.unit.clone(),self.expected.clone(),self.delimiter.clone(),self.encoding.clone(),self.details){self.r=None}if ui.button("Audit selected table").clicked(){self.r=None;match (||{let t=table::load(self.path.as_ref().ok_or("Select table")?,&self.delimiter,&self.encoding)?;audit(&t,&self.value,&self.unit,&self.expected,self.details)})(){Ok(r)=>{self.msg=format!("{} rows • {} numeric and expected unit",r.rows,r.numeric_and_expected_rows);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.columns(2,|cols|{cols[0].heading("Numeric check");cols[0].label(format!("Valid {} • missing {} • invalid {}",r.valid_numeric,r.missing_numeric,r.invalid_numeric));cols[1].heading("Unit check");cols[1].label(format!("Expected {} • unexpected {} • blank {}",r.expected_unit_rows,r.unexpected_unit_rows,r.missing_unit_rows));cols[1].label(format!("{} distinct labels • mixed={}",r.distinct_nonblank_units,r.mixed_units));});ui.horizontal(|ui|{ui.label("Filter labels");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("unit-audit.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});if let Some(v)=&r.label_profiles{e::ScrollArea::vertical().show(ui,|ui|{for u in v.iter().filter(|v|v.label.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} • {} rows • numeric {} • missing {} • invalid {} • expected={}",if u.label.is_empty(){"<blank>"}else{&u.label},u.rows,u.numeric_rows,u.missing_numeric_rows,u.non_numeric_rows,u.matches_expected));}});}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "DataUnitAudit",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                value: a.value_header,
                unit: a.unit_header,
                expected: a.expected_unit.unwrap_or_default(),
                delimiter: a.delimiter,
                encoding: a.encoding,
                details: a.include_labels,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
