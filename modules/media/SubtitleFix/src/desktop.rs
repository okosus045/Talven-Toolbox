use eframe::egui;
use subtitlefix::*;
struct App {
    source: Option<Document>,
    preview: Option<Document>,
    issues: Vec<Issue>,
    shift: i64,
    stretch: String,
    reading: f64,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            source: None,
            preview: None,
            issues: vec![],
            shift: 0,
            stretch: "1".into(),
            reading: 20.0,
            status: "Open your local subtitle file; no payload appears in this window.".into(),
        }
    }
}
impl App {
    fn open(&mut self) {
        if let Some(p) = rfd::FileDialog::new()
            .add_filter("Subtitles", &["srt", "vtt"])
            .pick_file()
        {
            match load_document(&p) {
                Ok(d) => {
                    self.issues = inspect(&d, self.reading).unwrap_or_default();
                    self.source = Some(d);
                    self.preview = None;
                    self.status = "Source inspected. Preview before export.".into()
                }
                Err(e) => self.status = e,
            }
        }
    }
    fn transform(&mut self) {
        if let Some(d) = &self.source {
            match retime(d, self.shift, &self.stretch)
                .and_then(|v| Ok((inspect(&v, self.reading)?, v)))
            {
                Ok((i, d)) => {
                    self.status = format!(
                        "{} blocking / {} warnings",
                        i.iter().filter(|x| x.level == "error").count(),
                        i.iter().filter(|x| x.level == "warning").count()
                    );
                    self.issues = i;
                    self.preview = Some(d)
                }
                Err(e) => {
                    self.preview = None;
                    self.status = e
                }
            }
        }
    }
    fn invalidate(&mut self) {
        self.preview = None;
        self.issues = self
            .source
            .as_ref()
            .and_then(|d| inspect(d, self.reading).ok())
            .unwrap_or_default();
        self.status = "Parameters changed. Preview again before export.".into()
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::TopBottomPanel::top("head").show(ctx, |ui| {
            ui.heading(
                egui::RichText::new("SubtitleFix")
                    .size(30.0)
                    .color(egui::Color32::from_rgb(100, 216, 198)),
            );
            ui.label("Timing-only preview of your SRT/WebVTT · no external media access");
            ui.horizontal_wrapped(|ui| {
                if ui.button("Open subtitle…").clicked() {
                    self.open()
                }
                ui.label("Shift ms");
                let mut changed = ui
                    .add(egui::DragValue::new(&mut self.shift).range(-86400000..=86400000))
                    .changed();
                ui.label("Stretch");
                changed |= ui
                    .add(egui::TextEdit::singleline(&mut self.stretch).desired_width(80.0))
                    .changed();
                ui.label("Advisory chars/sec");
                changed |= ui
                    .add(egui::DragValue::new(&mut self.reading).range(1.0..=100.0))
                    .changed();
                if changed {
                    self.invalidate()
                }
                if ui
                    .add_enabled(self.source.is_some(), egui::Button::new("Preview"))
                    .clicked()
                {
                    self.transform()
                }
                if ui
                    .add_enabled(
                        self.preview.is_some() && !self.issues.iter().any(|i| i.level == "error"),
                        egui::Button::new("Export new subtitle…"),
                    )
                    .clicked()
                {
                    let d = self.preview.as_ref().unwrap();
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("Subtitle", &[&d.kind])
                        .save_file()
                    {
                        self.status = match export(d, &p) {
                            Ok(()) => "New subtitle exported; original untouched.".into(),
                            Err(e) => e,
                        }
                    }
                }
            });
        });
        egui::TopBottomPanel::bottom("footer").show(ctx, |ui| {
            ui.label(&self.status);
            ui.label("Uniform zero-anchored retiming. Overlaps/reading speed are advisory.");
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.columns(2, |cols| {
                cols[0].heading("Cue timings (up to 2000)");
                egui::ScrollArea::both()
                    .id_salt("cues")
                    .show(&mut cols[0], |ui| {
                        if let Some(d) = &self.source {
                            let v = self.preview.as_ref().unwrap_or(d);
                            egui::Grid::new("timings").striped(true).show(ui, |ui| {
                                for x in ["Block", "Original start / end", "Preview start / end"] {
                                    ui.strong(x);
                                }
                                ui.end_row();
                                for (a, b) in d.cues().into_iter().zip(v.cues()).take(2000) {
                                    ui.label(a.block.to_string());
                                    ui.monospace(format!(
                                        "{}\n{}",
                                        format_time(a.start, &d.kind),
                                        format_time(a.end, &d.kind)
                                    ));
                                    ui.monospace(format!(
                                        "{}\n{}",
                                        format_time(b.start, &v.kind),
                                        format_time(b.end, &v.kind)
                                    ));
                                    ui.end_row();
                                }
                            });
                        }
                    });
                cols[1].heading("Issues (timing only)");
                egui::ScrollArea::vertical()
                    .id_salt("issues")
                    .show(&mut cols[1], |ui| {
                        for i in self.issues.iter().take(2000) {
                            ui.colored_label(
                                if i.level == "error" {
                                    egui::Color32::LIGHT_RED
                                } else {
                                    egui::Color32::YELLOW
                                },
                                format!("{} · #{} · {}", i.level, i.block, i.message),
                            );
                        }
                    });
            });
        });
    }
}
pub fn launch() -> Result<(), String> {
    eframe::run_native(
        "SubtitleFix",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1000.0, 720.0])
                .with_min_inner_size([690.0, 550.0]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App::default()))
        }),
    )
    .map_err(|e| e.to_string())
}
