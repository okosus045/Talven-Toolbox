use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    thread,
};
use textsearchdesk::{Limits, Report};
pub fn run(ru: bool) -> eframe::Result {
    eframe::run_native(
        "TextSearchDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1000., 700.]),
            ..Default::default()
        },
        Box::new(move |_| Ok(Box::new(App::new(ru)))),
    )
}
struct App {
    ru: bool,
    folder: String,
    query: String,
    ignore: bool,
    snippets: bool,
    out: String,
    status: String,
    result: Option<Report>,
    worker: Option<mpsc::Receiver<Result<Report, String>>>,
    cancel: Arc<AtomicBool>,
}
impl App {
    fn new(ru: bool) -> Self {
        Self {
            ru,
            folder: String::new(),
            query: String::new(),
            ignore: false,
            snippets: false,
            out: String::new(),
            status: "Ready".into(),
            result: None,
            worker: None,
            cancel: Arc::new(AtomicBool::new(false)),
        }
    }
}
fn tr(ru: bool, en: &'static str, r: &'static str) -> &'static str {
    if ru {
        r
    } else {
        en
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        let ru = self.ru;
        if let Some(rx) = &self.worker {
            match rx.try_recv() {
                Ok(r) => {
                    self.worker = None;
                    match r {
                        Ok(r) => {
                            self.status = format!(
                                "{} • {} results • {} files • {} bytes",
                                r.stop,
                                r.results.len(),
                                r.scanned,
                                r.bytes_read
                            );
                            self.result = Some(r)
                        }
                        Err(e) => self.status = e,
                    }
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.worker = None;
                    self.status = "Worker ended".into()
                }
                Err(_) => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
            }
        }
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("TextSearchDesk");
            ui.label(tr(
                ru,
                "LOCAL • LITERAL SEARCH • NO INDEX",
                "ЛОКАЛЬНЫЙ ПОИСК • БЕЗ ИНДЕКСА",
            ));
            ui.separator();
            ui.horizontal(|ui| {
                ui.label(tr(ru, "Folder path", "Путь к папке"));
                ui.add_enabled(
                    self.worker.is_none(),
                    egui::TextEdit::singleline(&mut self.folder).desired_width(500.),
                )
            });
            ui.horizontal(|ui| {
                ui.label(tr(ru, "Query", "Запрос"));
                ui.add_enabled(
                    self.worker.is_none(),
                    egui::TextEdit::singleline(&mut self.query).desired_width(500.),
                )
            });
            ui.horizontal(|ui| {
                ui.add_enabled(
                    self.worker.is_none(),
                    egui::Checkbox::new(
                        &mut self.ignore,
                        tr(ru, "Ignore case", "Без учёта регистра"),
                    ),
                );
                ui.add_enabled(
                    self.worker.is_none(),
                    egui::Checkbox::new(
                        &mut self.snippets,
                        tr(
                            ru,
                            "Show private local snippets",
                            "Показать локальные фрагменты",
                        ),
                    ),
                );
                if ui
                    .add_enabled(
                        self.worker.is_none() && !self.query.is_empty() && !self.folder.is_empty(),
                        egui::Button::new(tr(ru, "Search", "Искать")),
                    )
                    .clicked()
                {
                    let (tx, rx) = mpsc::channel();
                    self.worker = Some(rx);
                    self.result = None;
                    self.cancel = Arc::new(AtomicBool::new(false));
                    self.status = "Scanning…".into();
                    let c = self.cancel.clone();
                    let root = PathBuf::from(&self.folder);
                    let q = self.query.clone();
                    let (i, s) = (self.ignore, self.snippets);
                    thread::spawn(move || {
                        let _ = tx.send(textsearchdesk::search(
                            &root,
                            &q,
                            i,
                            s,
                            Limits::default(),
                            &c,
                        ));
                    });
                }
                if ui
                    .add_enabled(
                        self.worker.is_some(),
                        egui::Button::new(tr(ru, "Stop", "Стоп")),
                    )
                    .clicked()
                {
                    self.cancel.store(true, Ordering::Relaxed);
                    self.status = "Stopping…".into();
                }
            });
            ui.label(&self.status);
            ui.horizontal(|ui| {
                ui.label(tr(ru, "New report path", "Путь нового отчёта"));
                ui.text_edit_singleline(&mut self.out);
                if ui
                    .add_enabled(
                        self.result.is_some() && !self.out.is_empty(),
                        egui::Button::new(tr(ru, "Export metadata", "Экспорт метаданных")),
                    )
                    .clicked()
                {
                    self.status = match textsearchdesk::export(
                        self.result.as_ref().unwrap(),
                        &PathBuf::from(&self.out),
                    ) {
                        Ok(()) => "Saved new report".into(),
                        Err(e) => e,
                    }
                }
            });
            ui.separator();
            if let Some(r) = &self.result {
                ui.label(format!("Skipped: {:?}", r.skip));
                egui::ScrollArea::both().show_rows(ui, 22., r.results.len(), |ui, range| {
                    for i in range {
                        let m = &r.results[i];
                        ui.horizontal(|ui| {
                            ui.monospace(format!("{}:{}", m.path, m.line));
                            if let Some(s) = &m.snippet {
                                ui.label(s);
                            }
                        });
                    }
                });
            }
            ui.separator();
            ui.label(tr(
                ru,
                "Reports exclude queries and snippets; relative names can still be sensitive.",
                "Отчёт не содержит запрос или фрагменты; имена файлов могут быть чувствительными.",
            ));
        });
    }
}
