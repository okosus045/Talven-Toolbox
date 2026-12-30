use eframe::egui;
use std::path::PathBuf;
use textredactionreview::*;
struct App {
    path: String,
    text: String,
    literals: String,
    opts: Options,
    r: Option<Review>,
    out: String,
    confirm: bool,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            text: String::new(),
            literals: String::new(),
            opts: Options::default(),
            r: None,
            out: String::new(),
            confirm: false,
            status: "Paste or load explicitly selected UTF-8 text.".into(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("TEXT / REDACTION REVIEW");
            ui.label("Local heuristic preview · nothing shared automatically");
            ui.horizontal(|ui| {
                ui.text_edit_singleline(&mut self.path);
                if ui.button("Load selected text").clicked() {
                    match read(&PathBuf::from(&self.path)) {
                        Ok(s) => {
                            self.text = s;
                            self.r = None;
                            self.confirm = false
                        }
                        Err(e) => self.status = e,
                    }
                }
            });
            ui.label("Source (local only)");
            if ui
                .add(egui::TextEdit::multiline(&mut self.text).desired_rows(5))
                .changed()
            {
                self.r = None;
                self.confirm = false
            }
            ui.horizontal(|ui| {
                let a = ui.checkbox(&mut self.opts.emails, "Emails").changed();
                let b = ui.checkbox(&mut self.opts.ips, "IPv4-like").changed();
                let c = ui
                    .checkbox(&mut self.opts.secret_assignments, "Secret assignments")
                    .changed();
                if a || b || c {
                    self.r = None;
                    self.confirm = false
                }
            });
            ui.label("Optional exact literals, one per line (local only)");
            if ui.text_edit_multiline(&mut self.literals).changed() {
                self.r = None;
                self.confirm = false
            }
            if ui.button("Prepare redacted preview").clicked() {
                self.opts.literals = self
                    .literals
                    .lines()
                    .map(str::to_owned)
                    .filter(|s| !s.is_empty())
                    .collect();
                self.confirm = false;
                match redact(&self.text, &self.opts) {
                    Ok(r) => {
                        self.status = format!(
                            "{} replacements",
                            r.summary.replacements.values().sum::<usize>()
                        );
                        self.r = Some(r)
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(r.summary.warning);
                let mut preview = r.preview.as_str();
                egui::ScrollArea::vertical()
                    .max_height(240.)
                    .show(ui, |ui| {
                        ui.add(
                            egui::TextEdit::multiline(&mut preview)
                                .desired_rows(8)
                                .interactive(false),
                        );
                    });
                ui.separator();
                ui.label("New text path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I reviewed the redacted content and accept remaining-data risk",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export new text"))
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
        "TextRedactionReview",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([900., 760.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
