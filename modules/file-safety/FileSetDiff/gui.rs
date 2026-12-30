use eframe::egui;
use filesetdiff::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    old_path: String,
    new_path: String,
    old: String,
    new: String,
    fold: bool,
    names: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("FILE / SET DIFF");
            ui.label("Manual list comparison · no deletions or filesystem reads except lists");
            ui.columns(2, |c| {
                c[0].label("Baseline list path / paste");
                c[0].text_edit_singleline(&mut self.old_path);
                if c[0].button("Load baseline").clicked() {
                    match read(&PathBuf::from(&self.old_path)) {
                        Ok(s) => self.old = s,
                        Err(e) => self.status = e,
                    }
                }
                c[0].text_edit_multiline(&mut self.old);
                c[1].label("Current list path / paste");
                c[1].text_edit_singleline(&mut self.new_path);
                if c[1].button("Load current").clicked() {
                    match read(&PathBuf::from(&self.new_path)) {
                        Ok(s) => self.new = s,
                        Err(e) => self.status = e,
                    }
                }
                c[1].text_edit_multiline(&mut self.new);
            });
            ui.checkbox(&mut self.fold, "Unicode casefold comparison");
            ui.checkbox(&mut self.names, "Reveal names in differences");
            if ui.button("Compare lists").clicked() {
                match compare(&self.old, &self.new, self.fold, self.names) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Comparison prepared".into()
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
                    "{} added · {} removed · {} unchanged · {} spelling variants · {} ambiguous",
                    r.added, r.removed, r.unchanged, r.spelling_changed, r.ambiguous
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for c in &r.changes {
                            ui.collapsing(c.kind, |ui| {
                                for x in &c.old {
                                    ui.label(format!(
                                        "Old {} · {}",
                                        x.line,
                                        x.name.as_deref().unwrap_or("(hidden)")
                                    ));
                                }
                                for x in &c.new {
                                    ui.label(format!(
                                        "New {} · {}",
                                        x.line,
                                        x.name.as_deref().unwrap_or("(hidden)")
                                    ));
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
        "FileSetDiff",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
