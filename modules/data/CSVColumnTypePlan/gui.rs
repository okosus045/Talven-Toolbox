use csvcolumntypeplan::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    cols: String,
    trim: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / COLUMN TYPE PLAN");
            ui.label("Parseability distribution · suggested schema · no data conversion");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("One-based columns, comma separated");
            ui.text_edit_singleline(&mut self.cols);
            ui.checkbox(&mut self.trim, "Trim whitespace before classification");
            if ui.button("Profile selected columns").clicked() {
                let c = self
                    .cols
                    .split(',')
                    .map(|s| {
                        s.trim()
                            .parse::<usize>()
                            .map_err(|_| "Invalid column index".to_owned())
                    })
                    .collect::<Result<Vec<_>, _>>();
                match c.and_then(|c| inspect(&PathBuf::from(&self.path), &c, self.trim)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Type evidence prepared".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!("{} data rows", r.rows));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for c in &r.columns {
                            ui.group(|ui| {
                                ui.heading(format!("Column {} · {}", c.index, c.suggested));
                                for (k, v) in &c.distribution {
                                    ui.horizontal(|ui| {
                                        ui.label(*k);
                                        ui.add(
                                            egui::ProgressBar::new(
                                                *v as f32 / r.rows.max(1) as f32,
                                            )
                                            .text(v.to_string()),
                                        );
                                    });
                                }
                            });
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
        "CSVColumnTypePlan",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
