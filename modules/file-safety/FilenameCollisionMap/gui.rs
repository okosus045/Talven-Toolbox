use eframe::egui;
use filenamecollisionmap::*;
use std::path::PathBuf;
struct App {
    path: String,
    text: String,
    mode: String,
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
            mode: "nfc-fold".into(),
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
            ui.heading("FILENAME / COLLISION MAP");
            ui.label("Hypothetical matching rules · no file operations");
            ui.horizontal(|ui| {
                ui.text_edit_singleline(&mut self.path);
                if ui.button("Load selected list").clicked() {
                    match read(&PathBuf::from(&self.path)) {
                        Ok(s) => self.text = s,
                        Err(e) => self.status = e,
                    }
                }
            });
            ui.label("One name or relative path per line");
            ui.text_edit_multiline(&mut self.text);
            egui::ComboBox::from_id_salt("mode")
                .selected_text(&self.mode)
                .show_ui(ui, |ui| {
                    for s in ["exact", "casefold", "nfc", "nfc-fold", "windows-like"] {
                        ui.selectable_value(&mut self.mode, s.into(), s);
                    }
                });
            ui.checkbox(&mut self.names, "Reveal names in collision groups");
            if ui.button("Map collisions").clicked() {
                match Mode::parse(&self.mode).and_then(|m| inspect(&self.text, m, self.names)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Groups calculated".into()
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
                    "{} rows · {} collision groups · {} grouped rows",
                    r.rows,
                    r.groups.len(),
                    r.colliding_rows
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for (i, g) in r.groups.iter().enumerate() {
                            ui.collapsing(
                                format!("Group {} ({} rows)", i + 1, g.entries.len()),
                                |ui| {
                                    for x in &g.entries {
                                        ui.label(format!(
                                            "Line {} · {}",
                                            x.line,
                                            x.name.as_deref().unwrap_or("(hidden)")
                                        ));
                                    }
                                },
                            );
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
        "FilenameCollisionMap",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
