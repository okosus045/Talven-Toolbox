use csvrowlengthaudit::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    override_width: bool,
    width: usize,
    out: String,
    r: Option<Report>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            override_width: false,
            width: 2,
            out: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / ROW LENGTH AUDIT");
            ui.label("Logical width · physical line ranges · strict quote grammar");
            ui.label("Selected local comma CSV (header first)");
            ui.text_edit_singleline(&mut self.path);
            ui.horizontal(|ui| {
                ui.checkbox(&mut self.override_width, "Override expected data width");
                ui.add(egui::DragValue::new(&mut self.width).range(1..=1024));
            });
            if ui.button("Audit rows").clicked() {
                match inspect(
                    &PathBuf::from(&self.path),
                    self.override_width.then_some(self.width),
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Row evidence ready".into()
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
                    "{} records · header {:?} · expected {:?} · {} matched / {} short / {} long",
                    r.records,
                    r.header_fields,
                    r.expected_fields,
                    r.matched_rows,
                    r.short_rows,
                    r.long_rows
                ));
                if let Some(g) = &r.grammar_fault {
                    ui.colored_label(
                        egui::Color32::LIGHT_RED,
                        format!(
                            "Stopped at line {} byte {}: {}",
                            g.line, g.byte_offset, g.category
                        ),
                    );
                }
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for f in &r.faults {
                            ui.label(format!(
                                "Record {} · lines {}–{} · {} fields · {}",
                                f.record, f.first_line, f.last_line, f.fields, f.kind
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
        "CsvRowLengthAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
