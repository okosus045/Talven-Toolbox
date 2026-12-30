use eframe::egui;
use filemanifestcompare::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    old: String,
    new: String,
    save: String,
    names: bool,
    result: Option<Diff>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("FILE / MANIFEST COMPARE");
            ui.label("Integrity inventory · SHA-256 · no target-file reads");
            ui.separator();
            ui.label("Baseline manifest (JSON object or SHA256SUMS)");
            ui.text_edit_singleline(&mut self.old);
            ui.label("Current manifest");
            ui.text_edit_singleline(&mut self.new);
            ui.checkbox(
                &mut self.names,
                "Include relative names (otherwise counts only)",
            );
            if ui.button("Compare").clicked() {
                match compare(
                    &PathBuf::from(&self.old),
                    &PathBuf::from(&self.new),
                    self.names,
                ) {
                    Ok(d) => {
                        self.result = Some(d);
                        self.status = "Comparison complete".into()
                    }
                    Err(e) => {
                        self.result = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(d) = &self.result {
                ui.horizontal_wrapped(|ui| {
                    ui.label(format!("{} added", d.added));
                    ui.label(format!("{} removed", d.removed));
                    ui.label(format!("{} changed", d.changed));
                    ui.label(format!("{} unchanged", d.unchanged));
                });
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for r in &d.records {
                            ui.label(format!("{}  {}", r.change, r.name));
                        }
                    });
                ui.separator();
                ui.label("New report path");
                ui.text_edit_singleline(&mut self.save);
                if ui.button("Save JSON").clicked() {
                    self.status = report(&PathBuf::from(&self.save), d)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "FileManifestCompare",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([780., 580.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
