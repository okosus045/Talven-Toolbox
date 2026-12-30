use csvcolumnchecksum::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    cols: String,
    header: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / COLUMN CHECKSUM");
            ui.label("SHA-256 · ordered parsed fields · no raw values");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("Column indices in desired order, comma separated");
            ui.text_edit_singleline(&mut self.cols);
            ui.checkbox(&mut self.header, "Include selected header cells in digest");
            if ui.button("Compute checksum").clicked() {
                let c = self
                    .cols
                    .split(',')
                    .map(|s| {
                        s.trim()
                            .parse::<usize>()
                            .map_err(|_| "Invalid column index".to_owned())
                    })
                    .collect::<Result<Vec<_>, _>>();
                match c.and_then(|c| checksum(&PathBuf::from(&self.path), &c, self.header)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Digest calculated".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!("{} data rows · columns {:?}", r.rows, r.columns));
                ui.monospace(&r.sha256);
                if ui.button("Copy checksum").clicked() {
                    ctx.copy_text(r.sha256.clone());
                }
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
        "CsvColumnChecksum",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
