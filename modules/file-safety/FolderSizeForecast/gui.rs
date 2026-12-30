use eframe::egui;
use foldersizeforecast::*;
struct App {
    cap: u64,
    free: u64,
    reserve: u64,
    horizon: u32,
    scenarios: String,
    results: Vec<Forecast>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            cap: 256 * 1024,
            free: 45 * 1024,
            reserve: 20 * 1024,
            horizon: 90,
            scenarios: "Normal:512:1024\nHeavy:2048:2048\nLight:128:1024".into(),
            results: vec![],
            status: "Illustrative input only; edit to your own estimates.".into(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("FOLDER / SIZE FORECAST");
            ui.label("Scenario planner · MiB · no actual drive inspection");
            ui.separator();
            egui::Grid::new("inputs").show(ui, |ui| {
                for (name, value) in [
                    ("Disk capacity", &mut self.cap),
                    ("Currently free", &mut self.free),
                    ("Reserve threshold", &mut self.reserve),
                ] {
                    ui.label(name);
                    ui.add(
                        egui::DragValue::new(value)
                            .speed(256)
                            .range(0u64..=1_000_000_000_000u64),
                    );
                    ui.end_row();
                }
                ui.label("Forecast days");
                ui.add(egui::DragValue::new(&mut self.horizon).range(1..=3650));
                ui.end_row();
            });
            ui.label("One scenario per line: label:growth MiB/day:weekly reclaim MiB");
            ui.text_edit_multiline(&mut self.scenarios);
            if ui.button("Compare scenarios").clicked() {
                let r = self
                    .scenarios
                    .lines()
                    .filter(|x| !x.trim().is_empty())
                    .take(21)
                    .map(|s| {
                        predict(
                            self.cap,
                            self.free,
                            self.reserve,
                            self.horizon,
                            scenario(s)?,
                        )
                    })
                    .collect::<Result<Vec<_>, _>>();
                match r {
                    Ok(x) if !x.is_empty() && x.len() <= 20 => {
                        self.results = x;
                        self.status = "Forecast computed; not a guarantee.".into()
                    }
                    Ok(_) => {
                        self.results.clear();
                        self.status = "Choose 1–20 scenarios".into()
                    }
                    Err(e) => {
                        self.results.clear();
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            egui::ScrollArea::vertical().show(ui, |ui| {
                for f in &self.results {
                    ui.group(|ui| {
                        ui.heading(&f.scenario.label);
                        ui.label(format!(
                            "Reserve breach: {:?} · first full: {:?}",
                            f.first_below_reserve, f.first_full
                        ));
                        let last = f.days.last().unwrap();
                        ui.label(format!(
                            "Day {}: {} MiB free, {} MiB deficit",
                            last.day, last.remaining_mib, last.shortfall_mib
                        ));
                        let width = ui.available_width();
                        let (rect, _) =
                            ui.allocate_exact_size(egui::vec2(width, 85.), egui::Sense::hover());
                        let capacity = f.capacity_mib.max(1) as f32;
                        let pts: Vec<_> = f
                            .days
                            .iter()
                            .map(|p| {
                                egui::pos2(
                                    rect.left()
                                        + rect.width() * p.day as f32 / last.day.max(1) as f32,
                                    rect.bottom()
                                        - rect.height()
                                            * (p.remaining_mib as f32 / capacity).min(1.),
                                )
                            })
                            .collect();
                        ui.painter().add(egui::Shape::line(
                            pts,
                            egui::Stroke::new(2_f32, egui::Color32::LIGHT_BLUE),
                        ));
                    });
                }
            });
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "FolderSizeForecast",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([800., 670.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
