use eframe::egui;
use jsonbooleanprofile::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    paths: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("JSON / BOOLEAN PROFILE");
            ui.label("Structural frequency groups · array items aggregated");
            ui.label("Selected local JSON");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(
                &mut self.paths,
                "Reveal structural paths (may contain private keys)",
            );
            if ui.button("Profile booleans and nulls").clicked() {
                match inspect(&PathBuf::from(&self.path), self.paths) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Counts prepared".into()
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
                    "{} nodes · {} true · {} false · {} null",
                    r.nodes, r.true_count, r.false_count, r.null_count
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for g in &r.groups {
                            let c = &g.counts;
                            ui.group(|ui| {
                                ui.label(format!("Group {} · {:?}", g.index, g.path));
                                ui.label(format!(
                                    "True {} / false {} / null {} / other {}",
                                    c.true_count, c.false_count, c.null_count, c.other_count
                                ));
                            });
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
        "JsonBooleanProfile",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
