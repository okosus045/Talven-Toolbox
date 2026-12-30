use delimiterconvertdesk::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    from: String,
    to: String,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            from: "comma".into(),
            to: "tab".into(),
            out: String::new(),
            confirm: false,
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DELIMITER / CONVERT DESK");
            ui.label("Strict quote grammar · field-preserving new copy");
            ui.label("Selected local UTF-8 delimited text");
            ui.text_edit_singleline(&mut self.path);
            ui.horizontal(|ui| {
                for (id, value) in [("from", &mut self.from), ("to", &mut self.to)] {
                    ui.label(id);
                    egui::ComboBox::from_id_salt(id)
                        .selected_text(value.as_str())
                        .show_ui(ui, |ui| {
                            for s in ["comma", "semicolon", "tab", "pipe"] {
                                ui.selectable_value(value, s.into(), s);
                            }
                        });
                }
            });
            if ui.button("Preview conversion").clicked() {
                self.confirm = false;
                match delimiter(&self.from).and_then(|f| {
                    delimiter(&self.to).and_then(|t| plan(&PathBuf::from(&self.path), f, t))
                }) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Fields validated and prepared".into()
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
                    "{} records · {} fields · {} output bytes · {} formula-like values",
                    s.records, s.cells, s.output_bytes, s.formula_like_fields
                ));
                ui.colored_label(egui::Color32::LIGHT_RED, s.notice);
                ui.label("New output path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this conversion and formula warning",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export new copy"))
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
        "DelimiterConvertDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
