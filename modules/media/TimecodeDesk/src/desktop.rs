use eframe::egui;
use timecodedesk::*;
struct App {
    rate: String,
    drop: bool,
    mode: usize,
    first: String,
    second: String,
    round: String,
    inclusive: bool,
    output: Option<Output>,
    error: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            rate: "29.97".into(),
            drop: true,
            mode: 0,
            first: "00:00:00;00".into(),
            second: "1800".into(),
            round: "exact".into(),
            inclusive: false,
            output: None,
            error: String::new(),
        }
    }
}
impl App {
    fn reset_fields(&mut self) {
        let sep = if self.drop { ';' } else { ':' };
        self.first = match self.mode {
            1 => "1800".into(),
            2 => "60".into(),
            _ => format!("00:00:00{sep}00"),
        };
        self.second = if self.mode == 4 {
            format!("00:00:10{sep}00")
        } else {
            "1800".into()
        };
        self.output = None;
        self.error.clear()
    }
    fn calc(&self) -> Result<Output, String> {
        let r = &self.rate;
        let d = self.drop;
        let a = &self.first;
        let b = &self.second;
        match self.mode {
            0 => result(parse(a, r, d)?, r, d),
            1 => result(a.parse().map_err(|_| "Frame integer required")?, r, d),
            2 => result(from_seconds(a, r, &self.round)?, r, d),
            3 => offset(a, b.parse().map_err(|_| "Signed integer required")?, r, d),
            _ => duration(a, b, r, d, self.inclusive),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading(
                egui::RichText::new("TimecodeDesk")
                    .size(30.0)
                    .color(egui::Color32::from_rgb(100, 216, 198)),
            );
            ui.label("Exact rational frame arithmetic · no media access");
            ui.separator();
            let oldrate = self.rate.clone();
            let olddrop = self.drop;
            let oldmode = self.mode;
            ui.horizontal(|ui| {
                egui::ComboBox::from_label("Frame rate")
                    .selected_text(&self.rate)
                    .show_ui(ui, |ui| {
                        for r in RATES {
                            ui.selectable_value(&mut self.rate, r.into(), r);
                        }
                    });
                if rate(&self.rate, true).is_err() {
                    self.drop = false
                }
                ui.add_enabled(
                    rate(&self.rate, true).is_ok(),
                    egui::Checkbox::new(&mut self.drop, "Drop-frame"),
                );
                let r = rate(&self.rate, self.drop).unwrap();
                ui.label(format!("{}/{} fps · nominal {}", r.num, r.den, r.nominal));
            });
            let modes = [
                "Timecode → frame",
                "Frame → timecode",
                "Seconds → timecode",
                "Frame offset",
                "Duration",
            ];
            egui::ComboBox::from_label("Operation")
                .selected_text(modes[self.mode])
                .show_ui(ui, |ui| {
                    for (i, x) in modes.iter().enumerate() {
                        ui.selectable_value(&mut self.mode, i, *x);
                    }
                });
            if oldrate != self.rate || olddrop != self.drop || oldmode != self.mode {
                self.reset_fields()
            }
            ui.label(match self.mode {
                1 => "Frame integer",
                2 => "Exact seconds",
                4 => "Start timecode",
                _ => "Timecode",
            });
            ui.add(
                egui::TextEdit::singleline(&mut self.first)
                    .font(egui::TextStyle::Monospace)
                    .desired_width(320.0),
            );
            if self.mode >= 3 {
                ui.label(if self.mode == 4 {
                    "End timecode"
                } else {
                    "Signed offset"
                });
                ui.text_edit_singleline(&mut self.second);
            }
            if self.mode == 2 {
                egui::ComboBox::from_label("Rounding")
                    .selected_text(&self.round)
                    .show_ui(ui, |ui| {
                        for x in ["exact", "floor", "ceil", "nearest"] {
                            ui.selectable_value(&mut self.round, x.into(), x);
                        }
                    });
            }
            if self.mode == 4 {
                ui.checkbox(&mut self.inclusive, "Inclusive both endpoints");
            }
            if ui.button("Calculate").clicked() || ctx.input(|i| i.key_pressed(egui::Key::Enter)) {
                match self.calc() {
                    Ok(r) => {
                        self.output = Some(r);
                        self.error.clear()
                    }
                    Err(e) => {
                        self.output = None;
                        self.error = e
                    }
                }
            }
            ui.separator();
            if !self.error.is_empty() {
                ui.colored_label(egui::Color32::LIGHT_RED, &self.error);
            }
            if let Some(r) = &self.output {
                egui::Frame::group(ui.style()).show(ui, |ui| {
                    for (label, value) in [
                        ("TIMECODE", r.timecode.clone()),
                        ("FRAME NUMBER / COUNT", r.frame.to_string()),
                        ("EXACT SECONDS", r.seconds_exact.clone()),
                        ("DECIMAL SECONDS (APPROX.)", r.seconds_decimal.clone()),
                    ] {
                        ui.label(label);
                        ui.monospace(egui::RichText::new(value).size(22.0));
                    }
                    if let Some(m) = r.range_method {
                        ui.label(m);
                    }
                });
            }
            ui.separator();
            ui.label(
                "Elapsed timecode, no 24-hour wrap. Drop-frame skips labels, never actual frames.",
            );
        });
    }
}
pub fn launch() -> Result<(), String> {
    eframe::run_native(
        "TimecodeDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([840.0, 640.0])
                .with_min_inner_size([630.0, 550.0]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App::default()))
        }),
    )
    .map_err(|e| e.to_string())
}
