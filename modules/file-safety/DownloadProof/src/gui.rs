use downloadproof::{Reference, Report};
use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    thread,
    time::{Duration, Instant},
};
pub fn run() -> eframe::Result {
    eframe::run_native(
        "DownloadProof",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1000., 740.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
enum Event {
    Progress(usize, u64, u64),
    Done(Result<Report, String>),
}
struct App {
    paths: String,
    digest: String,
    manifest: String,
    expected: String,
    algorithm: String,
    mode: bool,
    names: bool,
    output: String,
    status: String,
    result: Option<Report>,
    worker: Option<mpsc::Receiver<Event>>,
    cancel: Arc<AtomicBool>,
    progress: f32,
}
impl Default for App {
    fn default() -> Self {
        Self {
            paths: String::new(),
            digest: String::new(),
            manifest: String::new(),
            expected: String::new(),
            algorithm: "auto".into(),
            mode: false,
            names: false,
            output: String::new(),
            status: "Ready".into(),
            result: None,
            worker: None,
            cancel: Arc::new(AtomicBool::new(false)),
            progress: 0.,
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        let mut done = None;
        if let Some(rx) = &self.worker {
            while let Ok(event) = rx.try_recv() {
                match event {
                    Event::Progress(i, n, total) => {
                        self.progress = if total > 0 {
                            n as f32 / total as f32
                        } else {
                            0.
                        };
                        self.status = format!("File {i}: {n} / {total} bytes")
                    }
                    Event::Done(r) => done = Some(r),
                }
            }
            ctx.request_repaint_after(Duration::from_millis(100));
        }
        if let Some(r) = done {
            self.worker = None;
            match r {
                Ok(r) => {
                    self.status = format!("{} verified result(s)", r.files.len());
                    self.progress = 1.;
                    self.result = Some(r)
                }
                Err(e) => {
                    self.status = e;
                    self.progress = 0.
                }
            }
        }
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DownloadProof");
            ui.label("LOCAL CHECKSUM REVIEW  /  SHA-256 + SHA-512");
            ui.separator();
            ui.add_enabled_ui(self.worker.is_none(), |ui| {
                ui.label("Selected local file paths (one per line)");
                ui.add(
                    egui::TextEdit::multiline(&mut self.paths)
                        .desired_rows(3)
                        .desired_width(f32::INFINITY),
                );
                ui.horizontal(|ui| {
                    ui.radio_value(&mut self.mode, false, "Pasted checksum");
                    ui.radio_value(&mut self.mode, true, "Checksum manifest");
                    egui::ComboBox::from_label("Algorithm")
                        .selected_text(&self.algorithm)
                        .show_ui(ui, |ui| {
                            for a in ["auto", "sha256", "sha512"] {
                                ui.selectable_value(&mut self.algorithm, a.to_owned(), a);
                            }
                        });
                });
                if self.mode {
                    ui.horizontal(|ui| {
                        ui.label("Manifest path");
                        ui.add(egui::TextEdit::singleline(&mut self.manifest).desired_width(500.))
                    });
                } else {
                    ui.horizontal(|ui| {
                        ui.label("Expected digest");
                        ui.add(egui::TextEdit::singleline(&mut self.digest).desired_width(630.))
                    });
                    ui.horizontal(|ui| {
                        ui.label("Expected bytes (optional)");
                        ui.text_edit_singleline(&mut self.expected);
                    });
                }
                ui.checkbox(
                    &mut self.names,
                    "Include basenames in report (explicit disclosure)",
                );
                if ui.button("Verify").clicked() {
                    let paths: Vec<_> = self
                        .paths
                        .lines()
                        .filter(|s| !s.trim().is_empty())
                        .map(|s| PathBuf::from(s.trim()))
                        .collect();
                    let (tx, rx) = mpsc::channel();
                    self.worker = Some(rx);
                    self.cancel = Arc::new(AtomicBool::new(false));
                    self.result = None;
                    self.progress = 0.;
                    self.status = "Verifying…".into();
                    let (mode, digest, manifest, expected, algorithm, names, cancel) = (
                        self.mode,
                        self.digest.clone(),
                        self.manifest.clone(),
                        self.expected.clone(),
                        self.algorithm.clone(),
                        self.names,
                        self.cancel.clone(),
                    );
                    thread::spawn(move || {
                        let r = (|| {
                            let reference = if mode {
                                Reference::Manifest(
                                    downloadproof::parse_manifest(&PathBuf::from(manifest))?,
                                    algorithm,
                                )
                            } else {
                                let size = if expected.trim().is_empty() {
                                    None
                                } else {
                                    Some(
                                        expected
                                            .trim()
                                            .parse::<u64>()
                                            .map_err(|_| "Invalid expected byte count")?,
                                    )
                                };
                                Reference::Digest(downloadproof::expected(
                                    &digest, &algorithm, size,
                                )?)
                            };
                            let mut last = Instant::now() - Duration::from_secs(1);
                            downloadproof::report_files(
                                &paths,
                                &reference,
                                names,
                                |i, n, t| {
                                    if last.elapsed() >= Duration::from_millis(100) || n == t {
                                        last = Instant::now();
                                        let _ = tx.send(Event::Progress(i, n, t));
                                    }
                                },
                                &cancel,
                            )
                        })();
                        let _ = tx.send(Event::Done(r));
                    });
                }
            });
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(self.worker.is_some(), egui::Button::new("Cancel"))
                    .clicked()
                {
                    self.cancel.store(true, Ordering::Relaxed);
                    self.status = "Cancelling…".into();
                }
                ui.add(egui::ProgressBar::new(self.progress).desired_width(350.));
                ui.label(&self.status);
            });
            ui.horizontal(|ui| {
                ui.label("New report path");
                ui.text_edit_singleline(&mut self.output);
                if ui
                    .add_enabled(
                        self.result.is_some() && !self.output.is_empty(),
                        egui::Button::new("Save JSON"),
                    )
                    .clicked()
                {
                    self.status = match downloadproof::export(
                        self.result.as_ref().unwrap(),
                        &PathBuf::from(&self.output),
                    ) {
                        Ok(()) => "Saved new report".into(),
                        Err(e) => e,
                    }
                }
            });
            ui.separator();
            if let Some(r) = &self.result {
                egui::ScrollArea::vertical().show(ui, |ui| {
                    for f in &r.files {
                        ui.group(|ui| {
                            ui.strong(format!("File {} • {}", f.file_number, f.status));
                            if let Some(n) = &f.basename {
                                ui.label(n);
                            }
                            if let Some(n) = f.bytes {
                                ui.label(format!("{n} bytes"));
                            }
                            if let Some(a) = &f.actual_sha {
                                ui.monospace(format!("Actual: {a}"));
                            }
                            if let Some(e) = &f.expected_sha {
                                ui.monospace(format!("Expected: {e}"));
                            }
                        });
                    }
                });
            }
            ui.separator();
            ui.label(downloadproof::NOTICE);
        });
    }
}
