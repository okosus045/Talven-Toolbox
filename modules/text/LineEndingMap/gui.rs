use eframe::egui;
use lineendingmap::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    paths: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("LINE / ENDING MAP");
            ui.label("Multiple explicit UTF-8 files · counts only · no writes");
            ui.label("Local paths, one per line (1–64)");
            ui.text_edit_multiline(&mut self.paths);
            if ui.button("Compare endings").clicked() {
                match inspect(
                    &self
                        .paths
                        .lines()
                        .filter(|s| !s.trim().is_empty())
                        .map(PathBuf::from)
                        .collect::<Vec<_>>(),
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Counts prepared".into()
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
                    "{} files · {} unavailable · {} LF · {} CRLF · {} CR",
                    r.files, r.unavailable, r.total_lf, r.total_crlf, r.total_cr
                ));
                ui.label(r.notice);
                ui.separator();
                for (k, v) in &r.histogram {
                    ui.horizontal(|ui| {
                        ui.label(*k);
                        ui.add(
                            egui::ProgressBar::new(*v as f32 / r.files.max(1) as f32)
                                .text(format!("{v} files")),
                        );
                    });
                }
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for e in &r.rows {
                            ui.label(format!(
                                "#{} · {} · LF {} CRLF {} CR {} · final newline {:?}",
                                e.index, e.kind, e.lf, e.crlf, e.cr, e.final_newline
                            ));
                        }
                    });
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "LineEndingMap",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
