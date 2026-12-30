use eframe::egui;
use std::path::PathBuf;
use whitespaceaudit::*;
struct App {
    path: String,
    endings: String,
    strip: bool,
    tabs: bool,
    width: usize,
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
            endings: "keep".into(),
            strip: false,
            tabs: false,
            width: 4,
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
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("WHITESPACE / AUDIT");ui.label("Line endings · tabs · trailing ASCII whitespace");ui.label("Selected local UTF-8 text");ui.text_edit_singleline(&mut self.path);egui::ComboBox::from_id_salt("endings").selected_text(&self.endings).show_ui(ui,|ui|for s in ["keep","lf","crlf"]{ui.selectable_value(&mut self.endings,s.into(),s);});ui.checkbox(&mut self.strip,"Strip trailing spaces/tabs");ui.horizontal(|ui|{ui.checkbox(&mut self.tabs,"Replace tabs with fixed spaces");ui.add(egui::DragValue::new(&mut self.width).range(1..=16));});if ui.button("Audit and prepare copy").clicked(){self.confirm=false;match Endings::parse(&self.endings).and_then(|e|review(&PathBuf::from(&self.path),e,self.strip,self.tabs.then_some(self.width))){Ok(r)=>{self.r=Some(r);self.status="Snapshot prepared".into()},Err(e)=>{self.r=None;self.status=e}}}ui.label(&self.status);if let Some(r)=&self.r{let s=&r.summary;ui.label(format!("{} bytes / {} lines · {} LF · {} CRLF · {} CR",s.bytes,s.lines,s.lf,s.crlf,s.cr));ui.label(format!("{} tabs · {} trailing lines / {} characters · final newline {} · copy differs {}",s.tab_count,s.trailing_lines,s.trailing_ascii_count,s.final_newline,s.changed));ui.label("Warning: whitespace can be meaningful in code, Markdown and data. A prepared copy may change semantics.");ui.label("New normalized text path");ui.text_edit_singleline(&mut self.out);ui.checkbox(&mut self.confirm,"I confirm this normalization snapshot.");if ui.add_enabled(self.confirm,egui::Button::new("Export new copy")).clicked(){self.status=export(&PathBuf::from(&self.out),r,true).map(|_|"Saved".into()).unwrap_or_else(|e|e);self.confirm=false;}ui.label("New summary JSON");ui.text_edit_singleline(&mut self.report);if ui.button("Save report").clicked(){self.status=save(&PathBuf::from(&self.report),s).map(|_|"Saved".into()).unwrap_or_else(|e|e);}}});
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "WhitespaceAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
