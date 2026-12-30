use eframe::egui;
use timezonedesk::*;
struct App {
    source: String,
    date: String,
    time: String,
    choice: String,
    targets: String,
    rules: String,
    weekdays: bool,
    min: u32,
    overlap_mode: bool,
    text: Option<String>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            source: "Europe/London".into(),
            date: chrono::Local::now().date_naive().to_string(),
            time: "10:00".into(),
            choice: "".into(),
            targets: "America/New_York\nAsia/Tokyo".into(),
            rules: "Europe/London=09:00-17:00\nAmerica/New_York=09:00-17:00".into(),
            weekdays: true,
            min: 30,
            overlap_mode: false,
            text: None,
            status: String::new(),
        }
    }
}
impl App {
    fn compute(&mut self) {
        let v = if self.overlap_mode {
            self.rules
                .lines()
                .map(str::trim)
                .filter(|x| !x.is_empty())
                .map(|x| parse_rule(x, self.weekdays))
                .collect::<Result<Vec<_>, _>>()
                .and_then(|r| overlap(&self.source, &self.date, &r, self.min))
        } else {
            let targets = self
                .targets
                .lines()
                .map(str::trim)
                .filter(|x| !x.is_empty())
                .map(str::to_string)
                .collect::<Vec<_>>();
            convert(
                &self.source,
                &self.date,
                &self.time,
                &targets,
                if self.choice.is_empty() {
                    None
                } else {
                    Some(&self.choice)
                },
            )
        };
        match v {
            Ok(r) => {
                self.text = Some(if self.overlap_mode {
                    overlap_text(&r)
                } else {
                    conversion_text(&r)
                });
                self.status = if self.overlap_mode && r["coverage_complete"] != true {
                    "Incomplete boundary coverage"
                } else if !self.overlap_mode && r["status"] != "resolved" {
                    "Select a valid instant"
                } else {
                    "Calculated locally"
                }
                .into()
            }
            Err(e) => {
                self.text = None;
                self.status = e
            }
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::TopBottomPanel::top("head").show(ctx, |ui| {
            ui.heading(
                egui::RichText::new("TimeZoneDesk")
                    .size(30.0)
                    .color(egui::Color32::from_rgb(100, 216, 198)),
            );
            ui.label(
                "Offline timezone conversion · work-hour overlap, not availability or scheduling",
            );
        });
        egui::TopBottomPanel::bottom("footer").show(ctx, |ui| {
            ui.label(&self.status);
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(self.text.is_some(), egui::Button::new("Copy"))
                    .clicked()
                {
                    ctx.copy_text(self.text.clone().unwrap());
                }
                if ui
                    .add_enabled(self.text.is_some(), egui::Button::new("Export new text…"))
                    .clicked()
                {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("Text", &["txt"])
                        .save_file()
                    {
                        self.status = match write_text(self.text.as_ref().unwrap(), &p) {
                            Ok(()) => "New text file saved.".into(),
                            Err(e) => e,
                        }
                    }
                }
            });
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.columns(2, |cols| {
                cols[0].horizontal(|ui| {
                    let old = self.overlap_mode;
                    ui.selectable_value(&mut self.overlap_mode, false, "Convert time");
                    ui.selectable_value(&mut self.overlap_mode, true, "Work overlap");
                    if old != self.overlap_mode {
                        self.text = None;
                    }
                });
                let mut changed = false;
                cols[0].label("IANA source");
                changed |= cols[0].text_edit_singleline(&mut self.source).changed();
                cols[0].label("Local date YYYY-MM-DD");
                changed |= cols[0].text_edit_singleline(&mut self.date).changed();
                if self.overlap_mode {
                    cols[0].label("Work rules (Zone=HH:MM-HH:MM), one per line");
                    changed |= cols[0]
                        .add(
                            egui::TextEdit::multiline(&mut self.rules)
                                .desired_rows(6)
                                .desired_width(f32::INFINITY),
                        )
                        .changed();
                    changed |= cols[0]
                        .checkbox(&mut self.weekdays, "Weekdays for shift start only")
                        .changed();
                    cols[0].horizontal(|ui| {
                        ui.label("Minimum minutes");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.min).range(1..=1440))
                            .changed();
                    });
                } else {
                    cols[0].label("Local time HH:MM");
                    changed |= cols[0].text_edit_singleline(&mut self.time).changed();
                    cols[0].label("Target IANA zones, one per line");
                    changed |= cols[0]
                        .add(
                            egui::TextEdit::multiline(&mut self.targets)
                                .desired_rows(5)
                                .desired_width(f32::INFINITY),
                        )
                        .changed();
                    let old = self.choice.clone();
                    egui::ComboBox::from_label("Ambiguous time")
                        .selected_text(if self.choice.is_empty() {
                            "Show both"
                        } else {
                            &self.choice
                        })
                        .show_ui(&mut cols[0], |ui| {
                            ui.selectable_value(&mut self.choice, "".into(), "Show both");
                            ui.selectable_value(&mut self.choice, "earlier".into(), "Earlier");
                            ui.selectable_value(&mut self.choice, "later".into(), "Later");
                        });
                    changed |= old != self.choice;
                }
                if changed {
                    self.text = None;
                }
                if cols[0]
                    .button(if self.overlap_mode {
                        "Find overlap"
                    } else {
                        "Convert"
                    })
                    .clicked()
                {
                    self.compute()
                }
                cols[0].collapsing("IANA names (bundled table)", |ui| {
                    egui::ScrollArea::vertical()
                        .max_height(110.0)
                        .show(ui, |ui| {
                            for n in zones() {
                                if ui.selectable_label(self.source == n, n).clicked() {
                                    self.source = n.into();
                                    self.text = None
                                }
                            }
                        });
                });
                cols[1].heading("Results");
                egui::ScrollArea::vertical().show(&mut cols[1], |ui| {
                    if let Some(t) = &mut self.text {
                        ui.add(
                            egui::TextEdit::multiline(t)
                                .font(egui::TextStyle::Monospace)
                                .interactive(false)
                                .desired_width(f32::INFINITY)
                                .desired_rows(22),
                        );
                    } else {
                        ui.label("No calculation yet.");
                    }
                });
            });
        });
    }
}
pub fn launch() -> Result<(), String> {
    eframe::run_native(
        "TimeZoneDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([900.0, 690.0])
                .with_min_inner_size([650.0, 550.0]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App::default()))
        }),
    )
    .map_err(|e| e.to_string())
}
