use csvrownumberer::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    header: String,
    start: u64,
    step: u64,
    front: bool,
    out: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            header: "row_number".into(),
            start: 1,
            step: 1,
            front: false,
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
            ui.heading("CSV / ROW NUMBERER");
            ui.label("Number parsed records, not physical lines");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.label("New index header");
            ui.text_edit_singleline(&mut self.header);
            ui.horizontal(|ui| {
                ui.label("Start");
                ui.add(egui::DragValue::new(&mut self.start));
                ui.label("Step");
                ui.add(egui::DragValue::new(&mut self.step).range(1..=u64::MAX));
            });
            ui.checkbox(&mut self.front, "Insert as first column");
            if ui.button("Preview numbering").clicked() {
                self.confirm = false;
                match plan(
                    &PathBuf::from(&self.path),
                    &Options {
                        header: self.header.clone(),
                        start: self.start,
                        step: self.step,
                        front: self.front,
                    },
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Numbering snapshot prepared".into()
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
                    "{} rows · {} columns · first {:?} · last {:?} · {} formula-like fields",
                    s.rows, s.columns, s.first, s.last, s.formula_like_fields
                ));
                ui.colored_label(egui::Color32::LIGHT_RED, s.notice);
                ui.label("New CSV path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this numbering and formula warning",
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
        "CsvRowNumberer",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
