use delimitedfieldcounter::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    text: String,
    delim: String,
    expected_on: bool,
    expected: usize,
    out: String,
    r: Option<Summary>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            text: String::new(),
            delim: "comma".into(),
            expected_on: false,
            expected: 2,
            out: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DELIMITED / FIELD COUNTER");
            ui.label("Strict quote grammar · record field histogram");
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
            ui.horizontal(|ui| {
                egui::ComboBox::from_id_salt("separator")
                    .selected_text(&self.delim)
                    .show_ui(ui, |ui| {
                        for s in ["comma", "semicolon", "tab", "pipe"] {
                            ui.selectable_value(&mut self.delim, s.into(), s);
                        }
                    });
                ui.checkbox(&mut self.expected_on, "Check expected width");
                ui.add(egui::DragValue::new(&mut self.expected).range(1..=1024));
            });
            if ui.button("Count fields").clicked() {
                match delimiter(&self.delim)
                    .and_then(|d| count(&self.text, d, self.expected_on.then_some(self.expected)))
                {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Record grammar validated".into()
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
                    "{} records · {} width mismatches",
                    r.records, r.mismatch_count
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for (k, v) in &r.histogram {
                            ui.horizontal(|ui| {
                                ui.label(format!("{k} fields"));
                                ui.add(
                                    egui::ProgressBar::new(*v as f32 / r.records.max(1) as f32)
                                        .text(v.to_string()),
                                );
                            });
                        }
                        ui.label(format!(
                            "Mismatched record numbers: {:?}",
                            r.mismatched_records
                        ));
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
        "DelimitedFieldCounter",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
