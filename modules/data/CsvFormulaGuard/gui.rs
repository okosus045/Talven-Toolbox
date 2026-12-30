use csvformulaguard::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    delimiter: String,
    out: String,
    report: String,
    confirm: bool,
    r: Option<Review>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            delimiter: "comma".into(),
            out: String::new(),
            report: String::new(),
            confirm: false,
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("CSV / FORMULA GUARD");ui.colored_label(egui::Color32::LIGHT_RED,"Formula-like cells may execute in spreadsheet software. Never opens a spreadsheet.");ui.label("Selected local CSV");ui.text_edit_singleline(&mut self.path);egui::ComboBox::from_id_salt("delimiter").selected_text(&self.delimiter).show_ui(ui,|ui|for s in ["comma","semicolon","tab"]{ui.selectable_value(&mut self.delimiter,s.into(),s);});if ui.button("Review risky cells").clicked(){self.confirm=false;match delimiter(&self.delimiter).and_then(|d|inspect(&PathBuf::from(&self.path),d)){Ok(r)=>{self.r=Some(r);self.status="Reviewed parsed cells".into()},Err(e)=>{self.r=None;self.status=e}}}ui.label(&self.status);if let Some(r)=&self.r{ui.label(format!("{} records · {} cells · {} flagged",r.report.records,r.report.cells,r.report.flagged));ui.label(r.report.notice);egui::ScrollArea::vertical().max_height(240.).show(ui,|ui|for f in &r.report.findings{ui.label(format!("Record {} / column {} — {}",f.record,f.column,f.category));});ui.separator();ui.label("New CSV (all fields quoted; suspicious cells prefixed with apostrophe)");ui.text_edit_singleline(&mut self.out);ui.checkbox(&mut self.confirm,"I understand this changes flagged cell content, and is not guaranteed safe.");if ui.add_enabled(self.confirm,egui::Button::new("Export reviewed copy")).clicked(){self.status=export(&PathBuf::from(&self.out),r,true).map(|_|"Saved".into()).unwrap_or_else(|e|e);self.confirm=false;}ui.label("New metadata-only report");ui.text_edit_singleline(&mut self.report);if ui.button("Save report").clicked(){self.status=save_report(&PathBuf::from(&self.report),&r.report).map(|_|"Saved".into()).unwrap_or_else(|e|e);}}});
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "CsvFormulaGuard",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 720.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
