use crondesk::*;
use eframe::egui;
use serde_json::Value;
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{self, Receiver},
    Arc,
};
enum Event {
    Progress(usize, usize),
    Done(Result<Value, String>),
}
struct App {
    lang: String,
    expression: String,
    zone: String,
    start: String,
    fold: Option<u8>,
    count: usize,
    horizon: i64,
    inclusive: bool,
    description: String,
    result: Option<Value>,
    status: String,
    cancel: Arc<AtomicBool>,
    rx: Option<Receiver<Event>>,
}
impl App {
    fn new(lang: &str) -> Self {
        Self {
            lang: lang.into(),
            expression: "0 9 * * MON-FRI".into(),
            zone: "UTC".into(),
            start: chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string(),
            fold: None,
            count: 10,
            horizon: 366,
            inclusive: false,
            description: String::new(),
            result: None,
            status: String::new(),
            cancel: Arc::new(AtomicBool::new(false)),
            rx: None,
        }
    }
    fn calculate(&mut self) {
        let setup = || -> Result<_, String> {
            let c = parse_cron(&self.expression)?;
            let z = load_zone(&self.zone)?;
            let s = parse_start(&self.start, z, self.fold)?;
            Ok((c, z, s))
        };
        match setup() {
            Err(e) => {
                self.status = e;
                self.result = None
            }
            Ok((c, z, s)) => {
                self.cancel = Arc::new(AtomicBool::new(false));
                let flag = self.cancel.clone();
                let (tx, rx) = mpsc::channel();
                self.rx = Some(rx);
                self.description = describe(&c, &self.lang);
                self.status = "Calculating…".into();
                self.result = None;
                let (n, h, inc) = (self.count, self.horizon, self.inclusive);
                std::thread::spawn(move || {
                    let p = tx.clone();
                    let result = find_next(
                        &c,
                        z,
                        s,
                        n,
                        h,
                        inc,
                        || flag.load(Ordering::Relaxed),
                        |a, b| {
                            let _ = p.send(Event::Progress(a, b));
                        },
                    );
                    let _ = tx.send(Event::Done(result));
                });
            }
        }
    }
    fn poll(&mut self) {
        let mut done = false;
        if let Some(rx) = &self.rx {
            while let Ok(ev) = rx.try_recv() {
                match ev {
                    Event::Progress(a, b) => self.status = format!("Examined {a}/{b} local dates"),
                    Event::Done(r) => {
                        done = true;
                        match r {
                            Ok(v) => {
                                self.status = if v["search_exhausted"] == true {
                                    "Bounded search exhausted"
                                } else {
                                    "Calculated locally"
                                }
                                .into();
                                self.result = Some(v)
                            }
                            Err(e) => self.status = e,
                        }
                    }
                }
            }
        }
        if done {
            self.rx = None
        }
    }
}
impl Drop for App {
    fn drop(&mut self) {
        self.cancel.store(true, Ordering::Relaxed);
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.poll();
        let busy = self.rx.is_some();
        if busy {
            ctx.request_repaint_after(std::time::Duration::from_millis(80));
        }
        let ru = self.lang == "ru";
        let t = |a, b| if ru { b } else { a };
        egui::TopBottomPanel::top("head").show(ctx, |ui| {
            ui.heading(
                egui::RichText::new("CronDesk")
                    .size(30.0)
                    .color(egui::Color32::from_rgb(100, 216, 198)),
            );
            ui.label(t(
                "Exact five-field wall-clock preview · no scheduling or execution",
                "Точный предпросмотр пяти полей · ничего не планируется и не выполняется",
            ));
            ui.add_enabled_ui(!busy, |ui| {
                let mut changed = false;
                ui.label(t("Cron expression", "Выражение cron"));
                changed |= ui
                    .add(
                        egui::TextEdit::singleline(&mut self.expression)
                            .font(egui::TextStyle::Monospace)
                            .desired_width(500.0),
                    )
                    .changed();
                ui.horizontal_wrapped(|ui| {
                    ui.label("IANA");
                    changed |= ui.text_edit_singleline(&mut self.zone).changed();
                    ui.label(t("ISO start", "Начало ISO"));
                    changed |= ui
                        .add(egui::TextEdit::singleline(&mut self.start).desired_width(230.0))
                        .changed();
                    let old = self.fold;
                    egui::ComboBox::from_label("Fold")
                        .selected_text(match self.fold {
                            None => "Explicit / unique",
                            Some(0) => "Earlier (0)",
                            _ => "Later (1)",
                        })
                        .show_ui(ui, |ui| {
                            ui.selectable_value(&mut self.fold, None, "Explicit / unique");
                            ui.selectable_value(&mut self.fold, Some(0), "Earlier (0)");
                            ui.selectable_value(&mut self.fold, Some(1), "Later (1)");
                        });
                    changed |= old != self.fold;
                });
                ui.horizontal(|ui| {
                    ui.label(t("Count", "Количество"));
                    changed |= ui
                        .add(egui::DragValue::new(&mut self.count).range(1..=1000))
                        .changed();
                    ui.label(t("Horizon days", "Горизонт дней"));
                    changed |= ui
                        .add(egui::DragValue::new(&mut self.horizon).range(1..=3660))
                        .changed();
                    changed |= ui
                        .checkbox(
                            &mut self.inclusive,
                            t("Include exact start", "Включить точное начало"),
                        )
                        .changed();
                });
                if changed {
                    self.result = None;
                    self.description.clear();
                }
                ui.horizontal(|ui| {
                    if ui.button(t("Explain", "Объяснить")).clicked() {
                        match parse_cron(&self.expression) {
                            Ok(c) => {
                                self.description = describe(&c, &self.lang);
                                self.status.clear()
                            }
                            Err(e) => {
                                self.description.clear();
                                self.status = e
                            }
                        }
                    }
                    if ui.button(t("Calculate next", "Рассчитать")).clicked() {
                        self.calculate()
                    }
                });
            });
            if ui
                .add_enabled(busy, egui::Button::new(t("Cancel", "Отмена")))
                .clicked()
            {
                self.cancel.store(true, Ordering::Relaxed);
            }
        });
        egui::TopBottomPanel::bottom("footer").show(ctx, |ui| {
            ui.label(&self.status);
            ui.label(t(
                "Daemon DST behavior may differ. No task scheduled or executed.",
                "Реальное поведение cron может отличаться. Ничего не запланировано.",
            ));
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(
                        !busy && self.result.is_some(),
                        egui::Button::new(t("Copy report", "Копировать")),
                    )
                    .clicked()
                {
                    if let Ok(c) = parse_cron(&self.expression) {
                        ctx.copy_text(result_text(&c, self.result.as_ref().unwrap(), &self.lang));
                    }
                }
                if ui
                    .add_enabled(
                        !busy && self.result.is_some(),
                        egui::Button::new("Export JSON…"),
                    )
                    .clicked()
                {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("JSON", &["json"])
                        .save_file()
                    {
                        self.status = match export_new(&p, self.result.as_ref().unwrap()) {
                            Ok(()) => "New report saved.".into(),
                            Err(e) => e,
                        }
                    }
                }
            });
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.columns(2, |cols| {
                cols[0].heading(t("Interpretation", "Интерпретация"));
                egui::ScrollArea::vertical()
                    .id_salt("interpretation")
                    .show(&mut cols[0], |ui| {
                        ui.label(&self.description);
                    });
                cols[1].heading(t("Exact occurrences", "Точные моменты"));
                egui::ScrollArea::both()
                    .id_salt("times")
                    .show(&mut cols[1], |ui| {
                        if let Some(v) = &self.result {
                            ui.label(format!(
                                "{} / {} · skipped {} · repeated {}",
                                v["occurrences"].as_array().unwrap().len(),
                                v["requested_count"],
                                v["skipped_wall_minutes_checked"],
                                v["ambiguous_wall_minutes_checked"]
                            ));
                            egui::Grid::new("occurrences").striped(true).show(ui, |ui| {
                                ui.strong("Local + offset");
                                ui.strong("UTC");
                                ui.strong("Fold");
                                ui.end_row();
                                for o in v["occurrences"].as_array().unwrap() {
                                    ui.monospace(o["local"].as_str().unwrap());
                                    ui.monospace(o["utc"].as_str().unwrap());
                                    ui.label(o["fold"].to_string());
                                    ui.end_row();
                                }
                            });
                        }
                    });
            });
        });
    }
}
pub fn launch(lang: &str) -> Result<(), String> {
    let app = App::new(lang);
    eframe::run_native(
        "CronDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1060.0, 770.0])
                .with_min_inner_size([850.0, 650.0]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(app))
        }),
    )
    .map_err(|e| e.to_string())
}
