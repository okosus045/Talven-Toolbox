use eframe::egui;
use std::path::PathBuf;
use tomltreecheck::*;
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
            ui.heading("TOML / TREE CHECK");
            ui.label("Structural parse · no scalar values");
            ui.label("Selected local TOML");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.paths,
                "Reveal structural key paths (may be private)",
            );
            if ui.button("Parse tree").clicked() {
                match inspect(&PathBuf::from(&self.path), self.paths) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Valid TOML".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!("{} nodes", r.nodes));
                ui.horizontal_wrapped(|ui| {
                    for (k, v) in &r.type_counts {
                        ui.label(format!("{k}: {v}"));
                    }
                });
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for x in &r.tree {
                            ui.label(format!(
                                "{}{} : {} ({})",
                                "  ".repeat(x.path.len().min(20)),
                                x.path.last().map(String::as_str).unwrap_or("(root)"),
                                x.kind,
                                x.children
                            ));
                        }
                    });
                ui.label(r.notice);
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
        "TomlTreeCheck",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
