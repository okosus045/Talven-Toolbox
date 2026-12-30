use chapterdesk::*;
use eframe::egui;
#[derive(Default)]
struct App {
    text: String,
    duration: String,
    zero: bool,
    result: Option<Review>,
    selected: Option<usize>,
    jump_line: Option<usize>,
    time: String,
    title: String,
    status: String,
}
impl App {
    fn validate(&mut self) {
        self.selected = None;
        let duration = if self.duration.trim().is_empty() {
            Ok(None)
        } else {
            parse_time(&self.duration).map(Some)
        };
        match duration.and_then(|d| review(&self.text, d, self.zero)) {
            Ok(r) => {
                self.status = format!(
                    "{} chapters · {} issues",
                    r.chapters.len(),
                    r.problems.len()
                );
                self.result = Some(r)
            }
            Err(e) => {
                self.result = None;
                self.status = e
            }
        }
    }
    fn edit(&mut self, mode: u8) {
        let mut text: Vec<String> = normalize(&self.text)
            .split('\n')
            .map(str::to_owned)
            .collect();
        let line = if mode != 2 {
            match parse_time(&self.time) {
                Ok(t) => format!("{} {}", format_time(t), self.title.trim()),
                Err(e) => {
                    self.status = e;
                    return;
                }
            }
        } else {
            String::new()
        };
        if mode != 2 {
            match review(&line, None, false) {
                Ok(r) if r.valid() && r.chapters.len() == 1 && !line.contains(['\n', '\r']) => {}
                _ => {
                    self.status = "Enter one valid timestamp and title.".into();
                    return;
                }
            }
        }
        match mode {
            0 => {
                if text.len() == 1 && text[0].is_empty() {
                    text[0] = line
                } else {
                    text.push(line)
                }
            }
            1 => {
                if let Some(i) = self.selected.filter(|i| *i > 0 && *i <= text.len()) {
                    text[i - 1] = line
                } else {
                    return;
                }
            }
            _ => {
                if let Some(i) = self.selected.filter(|i| *i > 0 && *i <= text.len()) {
                    text.remove(i - 1);
                } else {
                    return;
                }
            }
        }
        self.text = text.join("\n");
        self.validate();
    }
    fn save(&mut self, kind: &str) {
        if let Some(r) = &self.result {
            if let Some(p) = rfd::FileDialog::new()
                .add_filter(kind, &[if kind == "text" { "txt" } else { "json" }])
                .save_file()
            {
                self.status = match export(r, &p, kind) {
                    Ok(()) => "New chapter file exported.".into(),
                    Err(e) => e,
                }
            }
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::TopBottomPanel::top("head").show(ctx, |ui| {
            ui.heading(
                egui::RichText::new("ChapterDesk")
                    .size(30.0)
                    .color(egui::Color32::from_rgb(100, 216, 198)),
            );
            ui.label("Local authored chapter timestamps · no audiovisual media access");
            ui.horizontal_wrapped(|ui| {
                if ui.button("Open text…").clicked() {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("Text", &["txt", "md"])
                        .pick_file()
                    {
                        match read_text(&p) {
                            Ok(t) => {
                                self.text = normalize(&t);
                                self.validate()
                            }
                            Err(e) => self.status = e,
                        }
                    }
                }
                if ui.button("Clear").clicked() {
                    self.text.clear();
                    self.validate()
                }
                ui.label("Duration");
                if ui
                    .add(egui::TextEdit::singleline(&mut self.duration).desired_width(95.0))
                    .changed()
                {
                    self.result = None;
                    self.selected = None
                }
                if ui.checkbox(&mut self.zero, "Require zero").changed() {
                    self.result = None;
                    self.selected = None
                }
                if ui.button("Validate").clicked() {
                    self.validate()
                }
                let valid = self.result.as_ref().is_some_and(Review::valid);
                if ui
                    .add_enabled(valid, egui::Button::new("Export TXT…"))
                    .clicked()
                {
                    self.save("text")
                }
                if ui
                    .add_enabled(valid, egui::Button::new("Export JSON…"))
                    .clicked()
                {
                    self.save("json")
                }
            });
        });
        egui::TopBottomPanel::bottom("status").show(ctx, |ui| {
            ui.label(&self.status);
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.columns(2, |cols| {
                cols[0].label("CHAPTER TEXT · one timestamp and title per line");
                let bad: std::collections::HashSet<usize> = self
                    .result
                    .as_ref()
                    .map(|r| r.problems.iter().map(|p| p.line).collect())
                    .unwrap_or_default();
                let selected = self.selected;
                let jump = self.jump_line.take();
                egui::ScrollArea::vertical()
                    .id_salt("input")
                    .show(&mut cols[0], |ui| {
                        let mut layouter = |ui: &egui::Ui, text: &str, width: f32| {
                            let mut job = egui::text::LayoutJob::default();
                            job.wrap.max_width = width;
                            for (i, line) in text.split_inclusive('\n').enumerate() {
                                let n = i + 1;
                                let mut fmt = egui::TextFormat {
                                    font_id: egui::FontId::monospace(14.0),
                                    color: ui.visuals().text_color(),
                                    ..Default::default()
                                };
                                if bad.contains(&n) {
                                    fmt.background = egui::Color32::from_rgb(113, 65, 74);
                                    fmt.color = egui::Color32::WHITE;
                                } else if selected == Some(n) {
                                    fmt.background = egui::Color32::from_rgb(36, 86, 79);
                                }
                                job.append(line, 0.0, fmt);
                            }
                            ui.fonts(|f| f.layout_job(job))
                        };
                        let mut out = egui::TextEdit::multiline(&mut self.text)
                            .font(egui::TextStyle::Monospace)
                            .desired_width(f32::INFINITY)
                            .desired_rows(25)
                            .layouter(&mut layouter)
                            .show(ui);
                        if out.response.changed() {
                            self.result = None;
                            self.selected = None;
                            self.status = "Input changed. Validate again.".into();
                        }
                        if let Some(line) = jump.filter(|n| *n > 0) {
                            let index = self
                                .text
                                .split_inclusive('\n')
                                .take(line - 1)
                                .map(|s| s.chars().count())
                                .sum::<usize>();
                            let cursor = egui::text::CCursor::new(index);
                            out.state
                                .cursor
                                .set_char_range(Some(egui::text::CCursorRange::one(cursor)));
                            out.state.store(ui.ctx(), out.response.id);
                            out.response.request_focus();
                            ui.scroll_to_rect(
                                out.galley
                                    .pos_from_ccursor(cursor)
                                    .translate(out.galley_pos.to_vec2()),
                                Some(egui::Align::Center),
                            );
                        }
                    });
                cols[1].label("VALIDATED CHAPTER LIST · select to edit");
                egui::ScrollArea::vertical()
                    .id_salt("chapters")
                    .max_height(240.0)
                    .show(&mut cols[1], |ui| {
                        if let Some(r) = &self.result {
                            for c in &r.chapters {
                                let error = r.problems.iter().any(|p| p.line == c.line);
                                let label =
                                    format!("{} · {}  {}", c.line, format_time(c.seconds), c.title);
                                let rich = if error {
                                    egui::RichText::new(label).color(egui::Color32::LIGHT_RED)
                                } else {
                                    egui::RichText::new(label)
                                };
                                if ui
                                    .selectable_label(self.selected == Some(c.line), rich)
                                    .clicked()
                                {
                                    self.selected = Some(c.line);
                                    self.jump_line = Some(c.line);
                                    self.time = format_time(c.seconds);
                                    self.title = c.title.clone();
                                }
                            }
                        }
                    });
                cols[1].separator();
                cols[1].horizontal(|ui| {
                    ui.label("Time");
                    ui.add(egui::TextEdit::singleline(&mut self.time).desired_width(90.0));
                    ui.label("Title");
                    ui.text_edit_singleline(&mut self.title);
                });
                cols[1].horizontal_wrapped(|ui| {
                    if ui.button("Add").clicked() {
                        self.edit(0)
                    }
                    if ui
                        .add_enabled(
                            self.selected.is_some(),
                            egui::Button::new("Replace selected"),
                        )
                        .clicked()
                    {
                        self.edit(1)
                    }
                    if ui
                        .add_enabled(
                            self.selected.is_some(),
                            egui::Button::new("Remove selected"),
                        )
                        .clicked()
                    {
                        self.edit(2)
                    }
                });
                cols[1].separator();
                cols[1].label("VALIDATION ISSUES · original line numbers");
                egui::ScrollArea::vertical()
                    .id_salt("issues")
                    .show(&mut cols[1], |ui| {
                        if let Some(r) = &self.result {
                            for p in &r.problems {
                                if ui
                                    .selectable_label(
                                        false,
                                        egui::RichText::new(format!(
                                            "Line {} · {}: {}",
                                            p.line, p.code, p.message
                                        ))
                                        .color(egui::Color32::LIGHT_RED),
                                    )
                                    .clicked()
                                {
                                    self.jump_line = Some(p.line);
                                }
                            }
                        }
                    });
            });
        });
    }
}
pub fn launch() -> Result<(), String> {
    eframe::run_native(
        "ChapterDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1120.0, 735.0])
                .with_min_inner_size([890.0, 600.0]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App {
                zero: true,
                status: "Enter your own chapters and validate.".into(),
                ..Default::default()
            }))
        }),
    )
    .map_err(|e| e.to_string())
}
