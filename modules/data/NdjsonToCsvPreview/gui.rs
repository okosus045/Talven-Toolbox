use eframe::egui;
use ndjsontocsvpreview::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    fields: String,
    missing: bool,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("NDJSON / CSV PREVIEW");
            ui.label("Selected top-level scalar fields · no flattening or execution");
            ui.label("Selected local NDJSON file");
            ui.text_edit_singleline(&mut self.path);
            ui.label("Exact field names in desired order, one per line");
            ui.text_edit_multiline(&mut self.fields);
            ui.checkbox(
                &mut self.missing,
                "Allow missing fields as empty (null always empty)",
            );
            if ui.button("Preview conversion").clicked() {
                self.confirm = false;
                match plan(
                    &PathBuf::from(&self.path),
                    &self
                        .fields
                        .lines()
                        .map(str::to_owned)
                        .filter(|s| !s.is_empty())
                        .collect::<Vec<_>>(),
                    self.missing,
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Snapshot prepared".into()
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
                    "{} rows · {} columns · {} null · {} missing · {} formula-like",
                    s.rows, s.columns, s.null_cells, s.missing_cells, s.formula_like_fields
                ));
                ui.colored_label(egui::Color32::LIGHT_RED, s.notice);
                ui.label("New CSV path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this conversion and formula warning",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export new CSV"))
                    .clicked()
                {
                    self.status = export(&PathBuf::from(&self.out), r, true)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                    self.confirm = false;
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "NdjsonToCsvPreview",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
