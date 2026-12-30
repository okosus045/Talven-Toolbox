use eframe::egui;
use markdownheadinglint::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    titles: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("MARKDOWN / HEADING LINT");
            ui.label("Hierarchy · approximate anchor collisions · no link opening");
            ui.label("Selected local Markdown");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(&mut self.titles, "Reveal heading titles and anchor bases");
            if ui.button("Lint outline").clicked() {
                match inspect(&PathBuf::from(&self.path), self.titles) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Outline checked".into()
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
                    "{} headings · {} level skips · {} headings sharing anchor base",
                    r.headings.len(),
                    r.skipped_levels,
                    r.repeated_anchor_bases
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for h in &r.headings {
                            ui.label(format!(
                                "{}H{} · line {} · {}{}{}",
                                "  ".repeat(h.level - 1),
                                h.level,
                                h.line,
                                h.title.as_deref().unwrap_or("(hidden)"),
                                if h.skipped_level { " [jump]" } else { "" },
                                if h.duplicate_anchor {
                                    " [duplicate]"
                                } else {
                                    ""
                                }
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
        "MarkdownHeadingLint",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
