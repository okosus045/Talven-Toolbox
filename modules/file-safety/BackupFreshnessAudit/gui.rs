use backupfreshnessaudit::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    date: String,
    labels: bool,
    out: String,
    r: Option<Audit>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("BACKUP / FRESHNESS AUDIT");
            ui.label("Declared dates only · no backup reads");
            ui.separator();
            ui.label("JSON backup manifest");
            ui.text_edit_singleline(&mut self.path);
            ui.label("Assessment date YYYY-MM-DD");
            ui.text_edit_singleline(&mut self.date);
            ui.checkbox(&mut self.labels, "Include labels in results");
            if ui.button("Check freshness").clicked() {
                match audit(&PathBuf::from(&self.path), &self.date, self.labels) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Compared to selected date".into()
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
                    "{} fresh · {} stale · {} unknown · {} future",
                    r.fresh, r.stale, r.unknown, r.future
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for x in &r.rows {
                            ui.label(format!(
                                "#{} {} — {} · age {:?} / {} days",
                                x.entry,
                                x.label.as_deref().unwrap_or("(hidden)"),
                                x.state,
                                x.age_days,
                                x.policy_days
                            ));
                        }
                    });
                ui.separator();
                ui.label("New JSON report");
                ui.text_edit_singleline(&mut self.out);
                if ui.button("Save").clicked() {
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
        "BackupFreshnessAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
