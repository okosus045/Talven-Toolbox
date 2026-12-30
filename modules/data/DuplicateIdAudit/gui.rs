use duplicateidaudit::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    columns: String,
    trim: bool,
    fold: bool,
    out: String,
    r: Option<Audit>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DUPLICATE / ID AUDIT");
            ui.label("CSV composite key groups · no raw IDs");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("Key column numbers, comma separated, e.g. 1,3");
            ui.text_edit_singleline(&mut self.columns);
            ui.checkbox(&mut self.trim, "Trim whitespace");
            ui.checkbox(&mut self.fold, "Unicode lowercase comparison");
            if ui.button("Audit IDs").clicked() {
                let cols = self
                    .columns
                    .split(',')
                    .map(|s| {
                        s.trim()
                            .parse::<usize>()
                            .map_err(|_| "Invalid column index".to_owned())
                    })
                    .collect::<Result<Vec<_>, _>>();
                match cols.and_then(|c| audit(&PathBuf::from(&self.path), &c, self.trim, self.fold))
                {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Completed".into()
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
                    "{} records · {} duplicate groups · {} duplicate rows · {} missing keys",
                    r.data_records,
                    r.duplicate_groups,
                    r.duplicate_records,
                    r.missing_records.len()
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for (i, g) in r.groups.iter().enumerate() {
                            ui.label(format!("Group {}: records {:?}", i + 1, g.records));
                        }
                        ui.label(format!("Missing key records: {:?}", r.missing_records));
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
        "DuplicateIdAudit",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
