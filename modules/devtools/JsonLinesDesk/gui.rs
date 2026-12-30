use eframe::egui;
use jsonlinesdesk::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    strict: bool,
    object: bool,
    out: String,
    r: Option<Summary>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("JSON / LINES DESK");
            ui.label("Bounded syntax validation · metadata-only results");
            ui.label("Selected local JSONL file");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(&mut self.strict, "Reject blank lines");
            ui.checkbox(
                &mut self.object,
                "Require JSON object on every nonblank line",
            );
            if ui.button("Validate").clicked() {
                match validate(&PathBuf::from(&self.path), self.strict, self.object) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Validation complete".into()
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
                    "{} lines · {} valid · {} invalid · {} blank",
                    r.lines, r.valid, r.invalid, r.blank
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
                        for f in &r.faults {
                            ui.label(format!(
                                "Line {} · {} · column {:?}",
                                f.line, f.category, f.column
                            ));
                        }
                    });
                if r.fault_details_truncated {
                    ui.label("Fault details limited to 10,000 rows.");
                }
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
        "JsonLinesDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
