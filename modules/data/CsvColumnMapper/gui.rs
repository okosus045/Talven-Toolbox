use csvcolumnmapper::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    map: String,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / COLUMN MAPPER");
            ui.label("Manual reorder and rename · new copy only");
            ui.label("Selected local CSV (header required)");
            if ui.text_edit_singleline(&mut self.path).changed() {
                self.r = None;
                self.confirm = false
            }
            ui.label("Desired order, one source-index:new-header per line (e.g. 3:Name)");
            if ui.text_edit_multiline(&mut self.map).changed() {
                self.r = None;
                self.confirm = false
            }
            if ui.button("Preview mapping").clicked() {
                self.confirm = false;
                match self
                    .map
                    .lines()
                    .filter(|s| !s.trim().is_empty())
                    .map(mapping)
                    .collect::<Result<Vec<_>, _>>()
                    .and_then(|c| plan(&PathBuf::from(&self.path), &c))
                {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Mapping validated".into()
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
                    "{} source columns → {} output · {} rows · {} formula-like fields",
                    r.summary.source_columns,
                    r.summary.output_columns,
                    r.summary.rows,
                    r.summary.formula_like_fields
                ));
                ui.colored_label(egui::Color32::LIGHT_RED, r.summary.notice);
                ui.label("New CSV path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm mapping and understand formula-like values are retained.",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export mapped copy"))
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
        "CsvColumnMapper",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
