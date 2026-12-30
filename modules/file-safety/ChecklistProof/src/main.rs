use checklistproof::*;
use clap::Parser;
use std::path::PathBuf;
#[derive(Parser)]
#[command(
    version,
    about = "Review a selected folder against an explicit checklist"
)]
struct Args {
    #[arg(long)]
    gui: bool,
    #[arg(long)]
    checklist: Option<PathBuf>,
    #[arg(long)]
    folder: Option<PathBuf>,
    #[arg(long)]
    check_manual: Vec<usize>,
    #[arg(long)]
    uncheck_manual: Vec<usize>,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    save_checklist: Option<PathBuf>,
}
fn run(a: Args) -> Result<()> {
    if a.gui || a.checklist.is_none() && a.folder.is_none() {
        #[cfg(feature = "gui")]
        {
            return ui::run();
        }
        #[cfg(not(feature = "gui"))]
        {
            return Err("GUI feature not built; supply --checklist and --folder".into());
        }
    }
    let mut c = load(&a.checklist.ok_or("Provide --checklist")?)?;
    let folder = a.folder.ok_or("Provide --folder")?;
    for (items, value) in [(a.check_manual, true), (a.uncheck_manual, false)] {
        for i in items {
            if i == 0 || i > c.manual.len() {
                return Err("Manual item index out of range".into());
            }
            c.manual[i - 1].checked = value;
        }
    }
    let report = audit(&folder, &c)?;
    if let Some(p) = a.report {
        save_new(&p, &report)?;
    }
    if let Some(p) = a.save_checklist {
        save_new(&p, &c)?;
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    if let Err(e) = run(Args::parse()) {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    use std::{sync::mpsc, thread};
    #[derive(Default)]
    struct App {
        checklist_path: Option<PathBuf>,
        folder: Option<PathBuf>,
        c: Option<Checklist>,
        r: Option<Report>,
        status: String,
        manual: bool,
        work: Option<mpsc::Receiver<Result<Report>>>,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            let done = self.work.as_ref().and_then(|r| r.try_recv().ok());
            if let Some(done) = done {
                self.work = None;
                match done {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Evidence ready.".into()
                    }
                    Err(e) => self.status = e,
                }
            }
            if self.work.is_some() {
                ctx.request_repaint_after(std::time::Duration::from_millis(80));
            }
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("ChecklistProof");
                ui.label("Local folder evidence • No input changes");
                ui.separator();
                ui.add_enabled_ui(self.work.is_none(), |ui| {
                    ui.horizontal(|ui| {
                        if ui.button("Open checklist JSON…").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .add_filter("JSON", &["json"])
                                .pick_file()
                            {
                                match load(&p) {
                                    Ok(c) => {
                                        self.c = Some(c);
                                        self.checklist_path = Some(p);
                                        self.r = None;
                                        self.status = "Checklist loaded.".into();
                                    }
                                    Err(e) => self.status = e,
                                }
                            }
                        }
                        if let Some(p) = &self.checklist_path {
                            ui.label(p.file_name().unwrap_or_default().to_string_lossy());
                        }
                    });
                    ui.horizontal(|ui| {
                        if ui.button("Choose folder…").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_folder() {
                                self.folder = Some(p);
                                self.r = None;
                            }
                        }
                        if let Some(p) = &self.folder {
                            ui.label(p.file_name().unwrap_or_default().to_string_lossy());
                        }
                    });
                    ui.horizontal(|ui| {
                        if ui.button("Verify selected folder").clicked() {
                            if let (Some(c), Some(p)) = (&self.c, &self.folder) {
                                let c = c.clone();
                                let p = p.clone();
                                let (tx, rx) = mpsc::channel();
                                self.r = None;
                                self.work = Some(rx);
                                self.status = "Scanning locally…".into();
                                thread::spawn(move || {
                                    let _ = tx.send(audit(&p, &c));
                                });
                            } else {
                                self.status = "Choose both inputs.".into();
                            }
                        }
                        if ui.button("Save report…").clicked() {
                            if let Some(r) = &self.r {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("report.json")
                                    .save_file()
                                {
                                    self.status = save_new(&p, r)
                                        .map(|_| "New report saved.".into())
                                        .unwrap_or_else(|e| e);
                                }
                            }
                        }
                        if ui.button("Save checklist…").clicked() {
                            if let Some(c) = &self.c {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("checklist.json")
                                    .save_file()
                                {
                                    self.status = save_new(&p, c)
                                        .map(|_| "New checklist saved.".into())
                                        .unwrap_or_else(|e| e);
                                }
                            }
                        }
                    });
                    ui.separator();
                    ui.horizontal(|ui| {
                        ui.selectable_value(&mut self.manual, false, "File evidence");
                        ui.selectable_value(&mut self.manual, true, "Manual attestations");
                    });
                    egui::ScrollArea::vertical()
                        .max_height((ui.available_height() - 44.0).max(100.0))
                        .show(ui, |ui| {
                            if self.manual {
                                if let Some(c) = &mut self.c {
                                    let mut changed = false;
                                    for m in &mut c.manual {
                                        changed |= ui.checkbox(&mut m.checked, &m.text).changed();
                                    }
                                    if changed {
                                        if let Some(r) = &mut self.r {
                                            r.manual = c.manual.clone();
                                        }
                                    }
                                }
                            } else if let Some(r) = &self.r {
                                ui.label(format!("Complete inventory: {}", r.inventory_complete));
                                ui.label(format!("{:?}", r.counts));
                                for row in &r.files {
                                    ui.label(format!("{}  —  {}", row.status, row.path));
                                }
                                for i in &r.inventory_issues {
                                    ui.label(format!("Issue: {} — {}", i.path, i.reason));
                                }
                            }
                        });
                });
                ui.separator();
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "ChecklistProof",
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
