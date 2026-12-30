use eframe::egui;
use linelengthhistogram::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    text: String,
    bytes: bool,
    out: String,
    r: Option<Summary>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("LINE LENGTH / HISTOGRAM");
            ui.label("Length distribution and nearest-rank percentiles · no raw text in report");
            ui.horizontal(|ui| {
                ui.text_edit_singleline(&mut self.path);
                if ui.button("Load selected text").clicked() {
                    match read(&PathBuf::from(&self.path)) {
                        Ok(s) => self.text = s,
                        Err(e) => self.status = e,
                    }
                }
            });
            ui.label("Explicit paste or selected text");
            ui.text_edit_multiline(&mut self.text);
            ui.checkbox(
                &mut self.bytes,
                "Count UTF-8 bytes (otherwise Unicode scalars)",
            );
            if ui.button("Calculate").clicked() {
                match inspect(&self.text, self.bytes) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Distribution ready".into()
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
                    "{} lines · {} · min {:?} max {:?} · P50 {:?} P90 {:?} P95 {:?} P99 {:?}",
                    r.lines, r.units, r.min, r.max, r.p50, r.p90, r.p95, r.p99
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for (i, v) in r.histogram.iter().enumerate() {
                            ui.horizontal(|ui| {
                                ui.label(r.labels[i]);
                                ui.add(
                                    egui::ProgressBar::new(*v as f32 / r.lines.max(1) as f32)
                                        .text(v.to_string()),
                                );
                            });
                        }
                        ui.heading("Longest positions");
                        for x in &r.longest {
                            ui.label(format!("Line {}: {}", x.line, x.length));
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
        "LineLengthHistogram",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
