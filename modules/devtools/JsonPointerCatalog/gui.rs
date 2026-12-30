use eframe::egui;
use jsonpointercatalog::*;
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
            ui.heading("JSON / POINTER CATALOG");
            ui.label("Structural pointers and types · no scalar values");
            ui.label("Selected local JSON");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.paths,
                "Reveal structural pointers (may expose key names)",
            );
            if ui.button("Catalog structure").clicked() {
                match inspect(&PathBuf::from(&self.path), self.paths) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Catalog prepared".into()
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
                    "{} nodes · {} omitted paths",
                    r.nodes, r.omitted_paths
                ));
                ui.horizontal_wrapped(|ui| {
                    for (k, v) in &r.type_counts {
                        ui.label(format!("{k}: {v}"));
                    }
                });
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for p in &r.paths {
                            ui.label(format!(
                                "{} · {}",
                                if p.pointer.is_empty() {
                                    "(root)"
                                } else {
                                    &p.pointer
                                },
                                p.kind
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
        "JsonPointerCatalog",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
