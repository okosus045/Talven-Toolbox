use csvaggregatelens::*;
use eframe::egui;
use std::path::PathBuf;
struct App {
    path: String,
    group: usize,
    sum_on: bool,
    sum: usize,
    scale: u32,
    labels: bool,
    sums: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            group: 1,
            sum_on: false,
            sum: 2,
            scale: 2,
            labels: false,
            sums: false,
            out: String::new(),
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("CSV / AGGREGATE LENS");
            ui.label("Manual grouping/count · exact fixed-point sums");
            ui.label("Selected local CSV with header");
            ui.text_edit_singleline(&mut self.path);
            ui.horizontal(|ui| {
                ui.label("Group column");
                ui.add(egui::DragValue::new(&mut self.group).range(1..=256));
                ui.checkbox(&mut self.sum_on, "Sum column");
                ui.add(egui::DragValue::new(&mut self.sum).range(1..=256));
                ui.label("Scale");
                ui.add(egui::DragValue::new(&mut self.scale).range(0..=6));
            });
            ui.checkbox(&mut self.labels, "Reveal group labels");
            ui.checkbox(&mut self.sums, "Reveal aggregate sums");
            if ui.button("Aggregate").clicked() {
                match inspect(
                    &PathBuf::from(&self.path),
                    &Options {
                        group: self.group,
                        sum: self.sum_on.then_some(self.sum),
                        scale: self.scale,
                        include_labels: self.labels,
                        include_sums: self.sums,
                    },
                ) {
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
                    "{} rows · {} groups · {} invalid · {} missing sum cells",
                    r.rows,
                    r.groups.len(),
                    r.invalid_sum_cells,
                    r.missing_sum_cells
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for g in &r.groups {
                            ui.label(format!(
                                "#{} {} · {} rows · sum {} · valid {} / missing {} / invalid {}",
                                g.index,
                                g.label.as_deref().unwrap_or("(hidden)"),
                                g.count,
                                g.sum.as_deref().unwrap_or("(hidden/unavailable)"),
                                g.valid_sum_cells,
                                g.missing_sum_cells,
                                g.invalid_sum_cells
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
        "CsvAggregateLens",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
