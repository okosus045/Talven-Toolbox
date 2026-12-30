use clap::{Parser, Subcommand};
use safebulkedit::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(
    version,
    about = "Preview literal replacements in explicitly chosen UTF-8 files"
)]
struct Args {
    #[command(subcommand)]
    action: Option<Action>,
}
#[derive(Subcommand)]
enum Action {
    Preview {
        #[arg(required = true)]
        files: Vec<PathBuf>,
        #[arg(long)]
        find: String,
        #[arg(long)]
        replace: String,
        #[arg(long)]
        diff: Option<usize>,
    },
    Export {
        #[arg(required = true)]
        files: Vec<PathBuf>,
        #[arg(long)]
        find: String,
        #[arg(long)]
        replace: String,
        #[arg(long)]
        directory: PathBuf,
        #[arg(long)]
        confirm_export: bool,
    },
}
fn run(a: Args) -> Result<()> {
    match a.action {
        Some(Action::Preview {
            files,
            find,
            replace,
            diff,
        }) => {
            let edits = preview(&files, &find, &replace, None)?;
            let mut r = serde_json::to_value(counts(&edits)).map_err(|e| e.to_string())?;
            if let Some(i) = diff {
                if i == 0 || i > edits.len() {
                    return Err("Invalid diff file number".into());
                }
                r["local_diff"] = serde_json::Value::String(local_diff(&edits[i - 1]));
            }
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        Some(Action::Export {
            files,
            find,
            replace,
            directory,
            confirm_export,
        }) => {
            if !confirm_export {
                return Err("--confirm-export is required".into());
            }
            let edits = preview(&files, &find, &replace, None)?;
            let r = export(&edits, &directory, None)?;
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        None => {
            #[cfg(feature = "gui")]
            {
                ui::run()
            }
            #[cfg(not(feature = "gui"))]
            {
                Err("GUI feature not built; use preview or export".into())
            }
        }
    }
}
fn main() {
    if let Err(e) = run(Args::parse()) {
        eprintln!("SafeBulkEdit: {e}");
        std::process::exit(2);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    use std::{
        sync::{
            atomic::{AtomicBool, Ordering},
            mpsc, Arc,
        },
        thread,
    };
    enum Done {
        Preview(Result<Vec<Edit>>),
        Export(Result<Counts>),
    }
    #[derive(Default)]
    struct App {
        paths: Vec<PathBuf>,
        find: String,
        replace: String,
        edits: Vec<Edit>,
        selected: usize,
        diff: bool,
        confirm: bool,
        status: String,
        work: Option<mpsc::Receiver<Done>>,
        cancel: Option<Arc<AtomicBool>>,
    }
    impl App {
        fn clear(&mut self) {
            self.edits.clear();
            self.diff = false;
            self.confirm = false;
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            let done = self.work.as_ref().and_then(|r| r.try_recv().ok());
            if let Some(done) = done {
                self.work = None;
                self.cancel = None;
                match done {
                    Done::Preview(Ok(e)) => {
                        self.edits = e;
                        self.selected = 0;
                        self.status = "Review preview before export.".into()
                    }
                    Done::Export(Ok(_)) => {
                        self.status = "New output files created.".into();
                    }
                    Done::Preview(Err(e)) | Done::Export(Err(e)) => self.status = e,
                }
            }
            if self.work.is_some() {
                ctx.request_repaint_after(std::time::Duration::from_millis(80));
            }
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("SafeBulkEdit");
                ui.label("Literal UTF-8 replacement • Preview first • Originals never changed");
                ui.separator();
                ui.add_enabled_ui(self.work.is_none(), |ui| {
                    if ui.button("Select local files…").clicked() {
                        if let Some(paths) = rfd::FileDialog::new().pick_files() {
                            self.paths = paths;
                            self.clear();
                        }
                    }
                    ui.label(format!("{} selected files", self.paths.len()));
                    ui.columns(2, |cols| {
                        cols[0].label("Find literal");
                        let changed = cols[0]
                            .add(egui::TextEdit::multiline(&mut self.find).desired_rows(3))
                            .changed();
                        cols[1].label("Replace with (may be empty)");
                        if cols[1]
                            .add(egui::TextEdit::multiline(&mut self.replace).desired_rows(3))
                            .changed()
                            || changed
                        {
                            self.clear();
                        }
                    });
                    if ui.button("Preview counts").clicked() {
                        self.clear();
                        let paths = self.paths.clone();
                        let find = self.find.clone();
                        let replace = self.replace.clone();
                        let (tx, rx) = mpsc::channel();
                        let cancel = Arc::new(AtomicBool::new(false));
                        self.cancel = Some(cancel.clone());
                        self.work = Some(rx);
                        thread::spawn(move || {
                            let _ = tx.send(Done::Preview(preview(
                                &paths,
                                &find,
                                &replace,
                                Some(&cancel),
                            )));
                        });
                    }
                    if !self.edits.is_empty() {
                        let c = counts(&self.edits);
                        ui.label(format!("{} files • {} matches", c.files, c.total_matches));
                        egui::ComboBox::from_label("File")
                            .selected_text(&self.edits[self.selected].filename)
                            .show_ui(ui, |ui| {
                                for (i, e) in self.edits.iter().enumerate() {
                                    if ui
                                        .selectable_value(&mut self.selected, i, &e.filename)
                                        .changed()
                                    {
                                        self.diff = false;
                                    }
                                }
                            });
                        ui.checkbox(&mut self.diff, "Reveal selected local diff");
                        ui.checkbox(
                            &mut self.confirm,
                            "I reviewed preview; export copies to a new empty folder",
                        );
                        if ui
                            .add_enabled(self.confirm, egui::Button::new("Export copies…"))
                            .clicked()
                        {
                            if let Some(p) = rfd::FileDialog::new().pick_folder() {
                                let edits = self.edits.clone();
                                let (tx, rx) = mpsc::channel();
                                let cancel = Arc::new(AtomicBool::new(false));
                                self.cancel = Some(cancel.clone());
                                self.work = Some(rx);
                                thread::spawn(move || {
                                    let _ =
                                        tx.send(Done::Export(export(&edits, &p, Some(&cancel))));
                                });
                            }
                        }
                    }
                });
                if self.work.is_some() && ui.button("Cancel").clicked() {
                    if let Some(c) = &self.cancel {
                        c.store(true, Ordering::Relaxed);
                    }
                }
                ui.separator();
                egui::ScrollArea::vertical()
                    .max_height((ui.available_height() - 44.0).max(100.0))
                    .show(ui, |ui| {
                        if self.diff && !self.edits.is_empty() {
                            ui.monospace(local_diff(&self.edits[self.selected]));
                        } else if !self.edits.is_empty() {
                            for e in &self.edits {
                                ui.label(format!(
                                    "{} • {} matches • {} → {} bytes",
                                    e.filename,
                                    e.count,
                                    e.old.len(),
                                    e.new.len()
                                ));
                            }
                        }
                    });
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "SafeBulkEdit",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([900., 650.]),
                ..Default::default()
            },
            Box::new(|cc| {
                cc.egui_ctx.set_visuals(egui::Visuals::dark());
                Ok(Box::<App>::default())
            }),
        )
        .map_err(|e| e.to_string())
    }
}
