use eframe::egui;
use jsonobjectkeysort::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    compact: bool,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("JSON / OBJECT KEY SORT");
            ui.label("Strict duplicate rejection · deterministic key order · new copy only");
            ui.label("Selected local JSON");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(&mut self.compact, "Compact output (otherwise pretty)");
            if ui.button("Prepare key sort").clicked() {
                self.confirm = false;
                match plan(&PathBuf::from(&self.path), self.compact) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Snapshot sorted".into()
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
                    "{} nodes · {} objects · {} → {} bytes · differs {}",
                    s.nodes, s.objects, s.input_bytes, s.output_bytes, s.changed
                ));
                ui.label(s.notice);
                ui.label("New JSON path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this new sorted copy, including original values.",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export sorted JSON"))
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
        "JsonObjectKeySort",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
