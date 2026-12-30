use csvmissingvaluemap::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    cols: String,
    markers: String,
    trim: bool,
    fold: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / MISSING VALUE MAP");
            ui.label("User-defined exact markers · completeness heatmap");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("One-based columns, comma separated");
            ui.text_edit_singleline(&mut self.cols);
            ui.label(
                "Missing markers, one per line (empty list = empty cell; use <empty> to add empty)",
            );
            ui.text_edit_multiline(&mut self.markers);
            ui.checkbox(&mut self.trim, "Trim values");
            ui.checkbox(&mut self.fold, "Unicode lowercase");
            if ui.button("Map completeness").clicked() {
                let c = self
                    .cols
                    .split(',')
                    .map(|s| {
                        s.trim()
                            .parse::<usize>()
                            .map_err(|_| "Invalid column index".to_owned())
                    })
                    .collect::<Result<Vec<_>, _>>();
                let markers = self
                    .markers
                    .lines()
                    .map(|s| {
                        if s == "<empty>" {
                            String::new()
                        } else {
                            s.into()
                        }
                    })
                    .collect();
                match c.and_then(|columns| {
                    inspect(
                        &PathBuf::from(&self.path),
                        &Options {
                            columns,
                            markers,
                            trim: self.trim,
                            ignore_case: self.fold,
                        },
                    )
                }) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Map ready".into()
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
                    "{} rows · {} complete · {} incomplete",
                    r.rows, r.complete_rows, r.incomplete_rows
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for c in &r.columns {
                            ui.horizontal(|ui| {
                                ui.label(format!("Column {}", c.index));
                                ui.add(
                                    egui::ProgressBar::new(c.present as f32 / r.rows.max(1) as f32)
                                        .text(format!(
                                            "{} present / {} missing",
                                            c.present, c.missing
                                        )),
                                );
                            });
                        }
                        ui.label("Heatmap: red missing / teal present · first 100 records");
                        let n = r.detail.len().min(100);
                        let width =
                            (ui.available_width() / r.columns.len().max(1) as f32).clamp(3., 16.);
                        let (rect, _) = ui.allocate_exact_size(
                            egui::vec2(width * r.columns.len() as f32, width * n as f32),
                            egui::Sense::hover(),
                        );
                        for (i, row) in r.detail.iter().take(n).enumerate() {
                            for (j, c) in r.columns.iter().enumerate() {
                                let pos = rect.min + egui::vec2(j as f32 * width, i as f32 * width);
                                let color = if row.missing_columns.contains(&c.index) {
                                    egui::Color32::LIGHT_RED
                                } else {
                                    egui::Color32::from_rgb(35, 128, 119)
                                };
                                ui.painter().rect_filled(
                                    egui::Rect::from_min_size(
                                        pos,
                                        egui::vec2(width - 1., width - 1.),
                                    ),
                                    0.,
                                    color,
                                );
                            }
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
        "CsvMissingValueMap",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
