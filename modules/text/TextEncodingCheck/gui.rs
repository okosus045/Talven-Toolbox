use eframe::egui;
use std::path::PathBuf;
use textencodingcheck::*;
#[derive(Default)]
struct App {
    path: String,
    out: String,
    report: String,
    confirm: bool,
    r: Option<Review>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("TEXT / ENCODING CHECK");
            ui.label("Strict decoding · no automatic guessing");
            ui.label("Explicit selected local file");
            ui.text_edit_singleline(&mut self.path);
            if ui.button("Inspect encoding").clicked() {
                self.confirm = false;
                match inspect(&PathBuf::from(&self.path)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Decoding assessment complete".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                let s = &r.summary;
                ui.label(format!(
                    "{} bytes · BOM {} · candidate {} · valid {}",
                    s.bytes, s.detected_bom, s.candidate, s.valid
                ));
                ui.label(format!(
                    "Decoded chars {:?} · NUL {:?}",
                    s.decoded_chars, s.nul_count
                ));
                ui.label(s.notice);
                ui.label("New UTF-8 path (BOM removed)");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(&mut self.confirm, "I confirm this encoding conversion.");
                if ui
                    .add_enabled(
                        self.confirm && s.valid,
                        egui::Button::new("Export UTF-8 copy"),
                    )
                    .clicked()
                {
                    self.status = export(&PathBuf::from(&self.out), r, true)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                    self.confirm = false;
                }
                ui.label("New summary report");
                ui.text_edit_singleline(&mut self.report);
                if ui.button("Save JSON").clicked() {
                    self.status = save(&PathBuf::from(&self.report), s)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "TextEncodingCheck",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
