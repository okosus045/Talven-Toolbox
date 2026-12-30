use batchhashverifier::*;
use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
};
enum Event {
    Progress(usize, usize),
    Done(Result<Report, String>),
}
#[derive(Default)]
struct App {
    root: String,
    manifest: String,
    names: bool,
    out: String,
    status: String,
    r: Option<Report>,
    worker: Option<(Arc<AtomicBool>, mpsc::Receiver<Event>)>,
    progress: f32,
}
impl Drop for App {
    fn drop(&mut self) {
        if let Some((c, _)) = &self.worker {
            c.store(true, Ordering::Relaxed)
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        let mut done = false;
        if let Some((_, rx)) = &self.worker {
            while let Ok(ev) = rx.try_recv() {
                match ev {
                    Event::Progress(a, b) => self.progress = a as f32 / b.max(1) as f32,
                    Event::Done(r) => {
                        done = true;
                        match r {
                            Ok(r) => {
                                self.r = Some(r);
                                self.status = "Verification finished".into()
                            }
                            Err(e) => self.status = e,
                        }
                    }
                }
            }
        }
        if done {
            self.worker = None;
        }
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("BATCH / HASH VERIFIER");
            ui.label("SHA-256 · manifest-listed files only · no original changes");
            ui.separator();
            ui.add_enabled_ui(self.worker.is_none(), |ui| {
                ui.label("Selected local root");
                ui.text_edit_singleline(&mut self.root);
                ui.label("Selected SHA256SUMS file");
                ui.text_edit_singleline(&mut self.manifest);
                ui.checkbox(&mut self.names, "Reveal relative names in report");
                if ui.button("Verify entries").clicked() {
                    let root = PathBuf::from(&self.root);
                    let manifest = PathBuf::from(&self.manifest);
                    let names = self.names;
                    let c = Arc::new(AtomicBool::new(false));
                    let cc = c.clone();
                    let (tx, rx) = mpsc::channel();
                    std::thread::spawn(move || {
                        let r = verify(&root, &manifest, names, &cc, |a, b| {
                            let _ = tx.send(Event::Progress(a, b));
                        });
                        let _ = tx.send(Event::Done(r));
                    });
                    self.worker = Some((c, rx));
                    self.r = None;
                    self.progress = 0.;
                    self.status = "Reading selected files…".into();
                }
            });
            if let Some((c, _)) = &self.worker {
                ui.add(egui::ProgressBar::new(self.progress));
                if ui.button("Cancel").clicked() {
                    c.store(true, Ordering::Relaxed);
                }
                ctx.request_repaint_after(std::time::Duration::from_millis(80));
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                ui.label(format!(
                    "{} match · {} mismatch · {} unavailable · {} bytes · cancelled {}",
                    r.matched, r.mismatch, r.unavailable, r.total_bytes, r.cancelled
                ));
                ui.label(r.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for row in &r.rows {
                            ui.label(format!(
                                "#{} {} — {}",
                                row.entry,
                                row.name.as_deref().unwrap_or("(hidden)"),
                                row.status
                            ));
                        }
                    });
                ui.separator();
                ui.label("New report path");
                ui.text_edit_singleline(&mut self.out);
                if ui.button("Save JSON report").clicked() {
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
        "BatchHashVerifier",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 650.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
