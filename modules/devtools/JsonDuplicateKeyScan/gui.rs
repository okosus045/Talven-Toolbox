use eframe::egui;
use jsonduplicatekeyscan::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    paths: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("JSON / DUPLICATE KEY SCAN");
            ui.label("Decoded key identity · nested object locations · no values");
            ui.label("Selected local JSON");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.paths,
                "Reveal duplicate key and object path (may be private)",
            );
            if ui.button("Scan keys").clicked() {
                match scan(&PathBuf::from(&self.path), self.paths) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Valid JSON syntax checked".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!(
                    "{} nodes · {} objects · {} repeated keys",
                    r.nodes, r.objects, r.duplicate_count
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for d in &r.duplicates {
                            ui.label(format!(
                                "{}:{} → {}:{} · {:?} {}",
                                d.first.line,
                                d.first.byte_column,
                                d.repeated.line,
                                d.repeated.byte_column,
                                d.object_path,
                                d.key.as_deref().unwrap_or("(hidden)")
                            ));
                        }
                    });
                ui.label("New report path");
                ui.text_edit_singleline(&mut self.out);
                if ui.button("Save JSON").clicked() {
                    self.status = save(&PathBuf::from(&self.out), r)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "JsonDuplicateKeyScan",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
