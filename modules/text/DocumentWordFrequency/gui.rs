use documentwordfrequency::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    case: bool,
    reveal: bool,
    top: usize,
    out: String,
    r: Option<Report>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            case: false,
            reveal: false,
            top: 25,
            out: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DOCUMENT / WORD FREQUENCY");
            ui.label("Selected local text · simple Unicode tokens · no uploads");
            ui.label("Local UTF-8 document");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.case,
                "Case-sensitive (otherwise full Unicode casefold)",
            );
            ui.checkbox(&mut self.reveal, "Reveal tokens (may be private text)");
            ui.horizontal(|ui| {
                ui.label("Top tokens");
                ui.add(egui::DragValue::new(&mut self.top).range(1..=1000));
            });
            if ui.button("Count tokens").clicked() {
                match inspect(&PathBuf::from(&self.path), self.case, self.reveal, self.top) {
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
                    "{} total · {} distinct",
                    r.total_tokens, r.distinct_tokens
                ));
                ui.label(r.notice);
                let max = r.entries.first().map_or(1, |e| e.frequency).max(1);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for e in &r.entries {
                            ui.horizontal(|ui| {
                                ui.label(format!(
                                    "#{} {}",
                                    e.rank,
                                    e.token.as_deref().unwrap_or("(hidden)")
                                ));
                                ui.add(
                                    egui::ProgressBar::new(e.frequency as f32 / max as f32)
                                        .text(e.frequency.to_string()),
                                );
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
        "DocumentWordFrequency",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
