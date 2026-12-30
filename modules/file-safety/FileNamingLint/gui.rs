use eframe::egui;
use filenaminglint::*;
use std::path::PathBuf;
struct App {
    path: String,
    text: String,
    style: String,
    max: usize,
    names: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            text: String::new(),
            style: "snake".into(),
            max: 80,
            names: false,
            out: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("FILE / NAMING LINT");
            ui.label("Naming convention test · pasted list · no renames");
            ui.horizontal(|ui| {
                ui.text_edit_singleline(&mut self.path);
                if ui.button("Load selected list").clicked() {
                    match read(&PathBuf::from(&self.path)) {
                        Ok(s) => self.text = s,
                        Err(e) => self.status = e,
                    }
                }
            });
            ui.label("One relative filename/path per line");
            ui.text_edit_multiline(&mut self.text);
            ui.horizontal(|ui| {
                egui::ComboBox::from_id_salt("style")
                    .selected_text(&self.style)
                    .show_ui(ui, |ui| {
                        for s in ["snake", "kebab", "pascal"] {
                            ui.selectable_value(&mut self.style, s.into(), s);
                        }
                    });
                ui.label("Max basename chars");
                ui.add(egui::DragValue::new(&mut self.max).range(1..=255));
            });
            ui.checkbox(&mut self.names, "Reveal names in findings");
            if ui.button("Lint list").clicked() {
                match Style::parse(&self.style)
                    .and_then(|s| lint(&self.text, s, self.max, self.names))
                {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "List checked".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!("{} / {} entries flagged", r.flagged, r.entries));
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for x in &r.rows {
                            ui.label(format!(
                                "line {} · {} · {}",
                                x.line,
                                x.name.as_deref().unwrap_or("(hidden)"),
                                x.issues.join(", ")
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
        "FileNamingLint",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
