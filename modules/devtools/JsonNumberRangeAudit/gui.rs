use eframe::egui;
use jsonnumberrangeaudit::*;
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
            ui.heading("JSON / NUMBER RANGE AUDIT");
            ui.label("Numeric interoperability evidence · no values");
            ui.label("Selected local JSON");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.paths,
                "Reveal structural paths (may contain private keys)",
            );
            if ui.button("Audit numbers").clicked() {
                match inspect(&PathBuf::from(&self.path), self.paths) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Numeric evidence prepared".into()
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
                    "{} nodes · {} numbers · {} flagged",
                    r.nodes, r.numbers, r.flagged
                ));
                ui.label(r.notice);
                ui.horizontal_wrapped(|ui| {
                    for (k, v) in &r.counts {
                        ui.label(format!("{k}: {v}"));
                    }
                });
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for f in &r.findings {
                            ui.label(format!(
                                "#{} {:?} · {}",
                                f.number_index,
                                f.path,
                                f.flags.join(", ")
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
        "JsonNumberRangeAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
