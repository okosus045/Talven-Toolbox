use csvrowfilter::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    column: usize,
    op: String,
    value: String,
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
            path: String::new(),
            column: 1,
            op: "eq".into(),
            value: String::new(),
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
            ui.heading("CSV / ROW FILTER");
            ui.label("Explicit field predicate · preview counts · new copy only");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.horizontal(|ui| {
                ui.label("Column");
                ui.add(egui::DragValue::new(&mut self.column).range(1..=256));
                egui::ComboBox::from_id_salt("op")
                    .selected_text(&self.op)
                    .show_ui(ui, |ui| {
                        for s in ["eq", "ne", "contains", "empty", "nonempty"] {
                            ui.selectable_value(&mut self.op, s.into(), s);
                        }
                    });
            });
            ui.label("Comparison value (ignored for empty/nonempty)");
            ui.text_edit_singleline(&mut self.value);
            ui.checkbox(&mut self.trim, "Trim");
            ui.checkbox(&mut self.fold, "Unicode lowercase");
            if ui.button("Preview filter").clicked() {
                self.confirm = false;
                match Op::parse(&self.op).and_then(|op| {
                    plan(
                        &PathBuf::from(&self.path),
                        &Predicate {
                            column: self.column,
                            op,
                            value: self.value.clone(),
                            ignore_case: self.fold,
                            trim: self.trim,
                        },
                    )
                }) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Filter snapshot prepared".into()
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
                    "{} source rows · {} selected · {} excluded · {} formula-like fields",
                    r.summary.source_rows,
                    r.summary.selected_rows,
                    r.summary.excluded_rows,
                    r.summary.formula_like_fields
                ));
                ui.colored_label(egui::Color32::LIGHT_RED, r.summary.notice);
                ui.label("New CSV path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this prepared filter and formula warning",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export selected rows"))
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
        "CsvRowFilter",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
