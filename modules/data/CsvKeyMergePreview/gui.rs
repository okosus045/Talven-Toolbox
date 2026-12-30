use csvkeymergepreview::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    left: String,
    right: String,
    lkey: usize,
    rkey: usize,
    trim: bool,
    fold: bool,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            left: String::new(),
            right: String::new(),
            lkey: 1,
            rkey: 1,
            trim: false,
            fold: false,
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
            ui.heading("CSV / KEY MERGE PREVIEW");
            ui.label("Cardinality validation · one-to-one inner join only");
            ui.label("Left CSV");
            ui.text_edit_singleline(&mut self.left);
            ui.label("Right CSV");
            ui.text_edit_singleline(&mut self.right);
            ui.horizontal(|ui| {
                ui.label("Key indices");
                ui.add(egui::DragValue::new(&mut self.lkey).range(1..=128));
                ui.add(egui::DragValue::new(&mut self.rkey).range(1..=128));
            });
            ui.checkbox(&mut self.trim, "Trim key");
            ui.checkbox(&mut self.fold, "Unicode lowercase key");
            if ui.button("Review cardinality").clicked() {
                self.confirm = false;
                match plan(
                    &PathBuf::from(&self.left),
                    &PathBuf::from(&self.right),
                    &Options {
                        left_key: self.lkey,
                        right_key: self.rkey,
                        trim: self.trim,
                        ignore_case: self.fold,
                    },
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Join snapshot prepared".into()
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
                    "{} / {} rows, duplicate groups {} / {}, blank keys {} / {}",
                    s.left_rows,
                    s.right_rows,
                    s.left_duplicate_groups,
                    s.right_duplicate_groups,
                    s.left_blank_keys,
                    s.right_blank_keys
                ));
                ui.label(format!(
                    "{} common keys · {} left-only · {} right-only · {} potential pairs",
                    s.common_keys, s.left_only_keys, s.right_only_keys, s.potential_pairs
                ));
                ui.label(s.notice);
                ui.label("New CSV path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this snapshot and omission of unmatched rows.",
                );
                if ui
                    .add_enabled(
                        self.confirm && s.exportable,
                        egui::Button::new("Export one-to-one join"),
                    )
                    .clicked()
                {
                    self.status = export(&PathBuf::from(&self.out), r, true)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                    self.confirm = false;
                }
                if !s.exportable {
                    ui.colored_label(
                        egui::Color32::LIGHT_RED,
                        "Export blocked: duplicate/blank keys or output limit.",
                    );
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "CsvKeyMergePreview",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
