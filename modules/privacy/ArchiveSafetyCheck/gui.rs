use archivesafetycheck::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    names: bool,
    save: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("ARCHIVE / SAFETY CHECK");
            ui.label("Static ZIP metadata only · no extraction · no safe verdict");
            ui.separator();
            ui.label("Selected local ZIP");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(&mut self.names, "Reveal flagged entry names");
            if ui.button("Inspect central directory").clicked() {
                match inspect(&PathBuf::from(&self.path), self.names) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Inspection complete".into()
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
                    "{} entries · {} flagged · {} encrypted",
                    r.entries, r.flagged, r.encrypted
                ));
                ui.label(format!(
                    "Declared packed / unpacked: {} / {} bytes",
                    r.compressed_bytes, r.declared_uncompressed_bytes
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for f in &r.findings {
                            ui.label(format!(
                                "#{} {} — {}",
                                f.entry,
                                f.name.as_deref().unwrap_or("(hidden)"),
                                f.flags.join(", ")
                            ));
                        }
                    });
                ui.separator();
                ui.label("New JSON report");
                ui.text_edit_singleline(&mut self.save);
                if ui.button("Save").clicked() {
                    self.status = save(&PathBuf::from(&self.save), r)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "ArchiveSafetyCheck",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
