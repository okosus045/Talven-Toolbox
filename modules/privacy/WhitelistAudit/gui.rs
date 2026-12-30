use eframe::egui;
use std::path::PathBuf;
use whitelistaudit::*;
#[derive(Default)]
struct App {
    allow: String,
    input: String,
    apath: String,
    ipath: String,
    glob: bool,
    fold: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("ALLOWLIST / AUDIT");
            ui.label("Explicit pattern comparison · no device scan or enforcement");
            ui.columns(2, |c| {
                c[0].label("Allowlist file / paste");
                c[0].text_edit_singleline(&mut self.apath);
                if c[0].button("Load allowlist").clicked() {
                    match read(&PathBuf::from(&self.apath)) {
                        Ok(s) => self.allow = s,
                        Err(e) => self.status = e,
                    }
                }
                c[0].text_edit_multiline(&mut self.allow);
                c[1].label("Input file / paste");
                c[1].text_edit_singleline(&mut self.ipath);
                if c[1].button("Load inputs").clicked() {
                    match read(&PathBuf::from(&self.ipath)) {
                        Ok(s) => self.input = s,
                        Err(e) => self.status = e,
                    }
                }
                c[1].text_edit_multiline(&mut self.input);
            });
            ui.checkbox(&mut self.glob, "Glob * and ? (otherwise literal exact)");
            ui.checkbox(&mut self.fold, "Case-insensitive");
            if ui.button("Compare").clicked() {
                match audit(&self.allow, &self.input, self.glob, self.fold) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Reviewed list".into()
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
                    "{} patterns · {} input rows · {} allowed · {} denied",
                    r.patterns, r.entries, r.allowed, r.denied
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for e in &r.rows {
                            ui.label(format!(
                                "Line {} · {} · pattern lines {:?}",
                                e.line,
                                if e.allowed { "allowed" } else { "denied" },
                                e.matched_pattern_lines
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
        "WhitelistAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
