use eframe::egui;
use std::path::PathBuf;
use textlineindex::*;
struct App {
    path: String,
    out: String,
    line: usize,
    shown: String,
    r: Option<Index>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            out: String::new(),
            line: 1,
            shown: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("TEXT / LINE INDEX");
            ui.label("UTF-8 byte offsets · explicit line retrieval");
            ui.label("Selected local text");
            ui.text_edit_singleline(&mut self.path);
            if ui.button("Build line index").clicked() {
                self.shown.clear();
                match index(&PathBuf::from(&self.path)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Snapshot indexed".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                let s = &r.summary;
                ui.label(format!(
                    "{} bytes · {} lines · longest {} bytes",
                    s.bytes, s.lines, s.longest_bytes
                ));
                egui::ScrollArea::vertical().max_height(240.).show_rows(
                    ui,
                    20.,
                    s.index.len(),
                    |ui, range| {
                        for i in range {
                            let x = &s.index[i];
                            if ui
                                .selectable_label(
                                    self.line == x.line,
                                    format!(
                                        "#{} · offset {} · {} bytes / {} chars · {}",
                                        x.line, x.byte_offset, x.byte_length, x.chars, x.ending
                                    ),
                                )
                                .clicked()
                            {
                                self.line = x.line;
                                self.shown.clear();
                            }
                        }
                    },
                );
                ui.horizontal(|ui| {
                    ui.label("Line number");
                    if ui
                        .add(egui::DragValue::new(&mut self.line).range(1..=100_000))
                        .changed()
                    {
                        self.shown.clear();
                    }
                    if ui.button("Reveal selected line").clicked() {
                        match r.line(self.line) {
                            Ok(s) => self.shown = s.into(),
                            Err(e) => self.status = e,
                        }
                    }
                    if ui.button("Hide").clicked() {
                        self.shown.clear();
                    }
                });
                let mut shown = self.shown.as_str();
                ui.add(
                    egui::TextEdit::multiline(&mut shown)
                        .desired_rows(3)
                        .interactive(false),
                );
                ui.label("New index-only report");
                ui.text_edit_singleline(&mut self.out);
                if ui.button("Save JSON").clicked() {
                    self.status = save(&PathBuf::from(&self.out), s)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "TextLineIndex",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
