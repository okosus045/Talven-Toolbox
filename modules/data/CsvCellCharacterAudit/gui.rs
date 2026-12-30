use csvcellcharacteraudit::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    cols: String,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / CELL CHARACTER AUDIT");
            ui.label("Invisible/control character locations · no raw cells");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("One-based columns, comma separated");
            ui.text_edit_singleline(&mut self.cols);
            if ui.button("Audit characters").clicked() {
                let c = self
                    .cols
                    .split(',')
                    .map(|s| {
                        s.trim()
                            .parse::<usize>()
                            .map_err(|_| "Invalid column index".to_owned())
                    })
                    .collect::<Result<Vec<_>, _>>();
                match c.and_then(|c| inspect(&PathBuf::from(&self.path), &c)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Character evidence ready".into()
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
                    "{} rows · {} flagged cells · {} flagged characters",
                    r.rows, r.flagged_cells, r.flagged_characters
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
                                "Record {} / Col {} / Scalar {} · {} · {}",
                                f.record, f.column, f.scalar_index, f.codepoint, f.category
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
        "CsvCellCharacterAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
