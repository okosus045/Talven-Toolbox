use clap::{Args, Parser, Subcommand};
use dataslice::*;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
};
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV/TSV slicing with exact byte-budget previews"
)]
struct Cli {
    #[command(subcommand)]
    operation: Option<Operation>,
    #[arg(long)]
    gui: bool,
}
#[derive(Subcommand)]
enum Operation {
    Preview(Common),
    Split {
        #[command(flatten)]
        common: Common,
        #[arg(long)]
        output_dir: PathBuf,
    },
}
#[derive(Args)]
struct Common {
    #[arg(long)]
    file: PathBuf,
    #[arg(long,group="criterion",required_unless_present_any=["target_bytes","target_kib"])]
    rows: Option<usize>,
    #[arg(long, group = "criterion")]
    target_bytes: Option<u64>,
    #[arg(long, group = "criterion")]
    target_kib: Option<f64>,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long, default_value = "auto")]
    delimiter: String,
    #[arg(long, default_value = "same")]
    out_delimiter: String,
    #[arg(long)]
    no_header: bool,
    #[arg(long)]
    no_bom: bool,
    #[arg(long)]
    escape_formulas: bool,
    #[arg(long, default_value_t = 200_000)]
    max_rows: usize,
    #[arg(long, default_value_t = 4096)]
    max_parts: usize,
}
impl Common {
    fn options(&self) -> Result<Options> {
        let budget = if let Some(x) = self.target_kib {
            let n = x * 1024.;
            if !n.is_finite() || n < 1. || n > u64::MAX as f64 {
                return Err("Invalid byte budget".into());
            }
            Some(n as u64)
        } else {
            self.target_bytes
        };
        Ok(Options {
            rows_per_part: self.rows,
            byte_budget: budget,
            encoding: self.encoding.clone(),
            delimiter: self.delimiter.clone(),
            output_delimiter: self.out_delimiter.clone(),
            header: !self.no_header,
            bom: !self.no_bom,
            escape_formulas: self.escape_formulas,
            max_rows: self.max_rows,
            max_parts: self.max_parts,
        })
    }
}
fn run(a: Cli, cancel: &AtomicBool) -> Result<()> {
    if a.gui || a.operation.is_none() {
        #[cfg(feature = "gui")]
        {
            return ui::run();
        }
        #[cfg(not(feature = "gui"))]
        {
            return Err("GUI feature not built".into());
        }
    }
    let report = match a.operation.unwrap() {
        Operation::Preview(common) => {
            preview(&common.file, &common.options()?, Some(cancel))?.report
        }
        Operation::Split { common, output_dir } => split(
            &common.file,
            &output_dir,
            &common.options()?,
            None,
            Some(cancel),
        )?,
    };
    if report.formula_like_source_cells > 0 && report.formula_policy == "preserve" {
        eprintln!("Warning: formula-like cells preserved; treat spreadsheet data cautiously.");
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    let a = Cli::parse();
    let cancel = Arc::new(AtomicBool::new(false));
    let handler = cancel.clone();
    let _ = ctrlc::set_handler(move || handler.store(true, Ordering::Relaxed));
    if let Err(e) = run(a, &cancel) {
        eprintln!("DataSlice: {e}");
        std::process::exit(if cancel.load(Ordering::Relaxed) {
            130
        } else {
            2
        });
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    use std::{sync::mpsc, thread};
    enum Done {
        Preview(Result<Plan>),
        Export(Result<Report>),
    }
    struct App {
        source: Option<PathBuf>,
        parent: Option<PathBuf>,
        name: String,
        mode: String,
        amount: String,
        o: Options,
        plan: Option<Plan>,
        work: Option<mpsc::Receiver<Done>>,
        cancel: Option<Arc<AtomicBool>>,
        status: String,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                source: None,
                parent: None,
                name: "sliced-parts".into(),
                mode: "rows".into(),
                amount: "1000".into(),
                o: Options::default(),
                plan: None,
                work: None,
                cancel: None,
                status: "Choose a local CSV or TSV.".into(),
            }
        }
    }
    impl App {
        fn options(&self) -> Result<Options> {
            let mut o = self.o.clone();
            if self.mode == "rows" {
                o.rows_per_part = Some(self.amount.parse().map_err(|_| "Invalid rows")?);
                o.byte_budget = None;
            } else {
                let n = self.amount.parse::<u64>().map_err(|_| "Invalid bytes")?;
                o.byte_budget = Some(if self.mode == "KiB" {
                    n.checked_mul(1024).ok_or("Budget overflow")?
                } else {
                    n
                });
                o.rows_per_part = None;
            }
            Ok(o)
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            if let Some(done) = self.work.as_ref().and_then(|r| r.try_recv().ok()) {
                self.work = None;
                self.cancel = None;
                match done {
                    Done::Preview(Ok(p)) => {
                        self.plan = Some(p);
                        self.status = "Review exact parts preview.".into()
                    }
                    Done::Export(Ok(_)) => {
                        self.status = "Verified output directory complete.".into();
                    }
                    Done::Preview(Err(e)) | Done::Export(Err(e)) => self.status = e,
                }
            }
            if self.work.is_some() {
                ctx.request_repaint_after(std::time::Duration::from_millis(80));
            }
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("DataSlice");
                ui.label("Logical records • Exact byte budgets • New-only verified output");
                ui.separator();
                ui.add_enabled_ui(self.work.is_none(), |ui| {
                    let mut changed = false;
                    ui.horizontal(|ui| {
                        if ui.button("Choose table…").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                self.source = Some(p);
                                changed = true;
                            }
                        }
                        if let Some(p) = &self.source {
                            ui.label(p.file_name().unwrap_or_default().to_string_lossy());
                        }
                    });
                    ui.horizontal(|ui| {
                        egui::ComboBox::from_label("Mode")
                            .selected_text(&self.mode)
                            .show_ui(ui, |ui| {
                                for n in ["rows", "bytes", "KiB"] {
                                    changed |=
                                        ui.selectable_value(&mut self.mode, n.into(), n).changed();
                                }
                            });
                        changed |= ui.text_edit_singleline(&mut self.amount).changed();
                    });
                    ui.horizontal(|ui| {
                        egui::ComboBox::from_label("Input delimiter")
                            .selected_text(&self.o.delimiter)
                            .show_ui(ui, |ui| {
                                for n in
                                    std::iter::once("auto").chain(DELIMITERS.iter().map(|x| x.0))
                                {
                                    changed |= ui
                                        .selectable_value(&mut self.o.delimiter, n.into(), n)
                                        .changed();
                                }
                            });
                        egui::ComboBox::from_label("Output delimiter")
                            .selected_text(&self.o.output_delimiter)
                            .show_ui(ui, |ui| {
                                for n in
                                    std::iter::once("same").chain(DELIMITERS.iter().map(|x| x.0))
                                {
                                    changed |= ui
                                        .selectable_value(&mut self.o.output_delimiter, n.into(), n)
                                        .changed();
                                }
                            });
                        egui::ComboBox::from_label("Encoding")
                            .selected_text(&self.o.encoding)
                            .show_ui(ui, |ui| {
                                for n in ENCODINGS {
                                    changed |= ui
                                        .selectable_value(&mut self.o.encoding, n.into(), n)
                                        .changed();
                                }
                            });
                    });
                    ui.horizontal(|ui| {
                        changed |= ui.checkbox(&mut self.o.header, "Repeat header").changed();
                        changed |= ui.checkbox(&mut self.o.bom, "UTF-8 BOM").changed();
                        changed |= ui
                            .checkbox(&mut self.o.escape_formulas, "Escape formula-like cells")
                            .changed();
                    });
                    ui.horizontal(|ui| {
                        ui.label("Max records");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.max_rows).range(1..=1_000_000))
                            .changed();
                        ui.label("Max parts");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.max_parts).range(1..=10_000))
                            .changed();
                    });
                    if changed {
                        self.plan = None;
                    }
                    if ui.button("Preview exact sizes").clicked() {
                        self.plan = None;
                        if let Some(p) = self.source.clone() {
                            match self.options() {
                                Ok(o) => {
                                    let cancel = Arc::new(AtomicBool::new(false));
                                    self.cancel = Some(cancel.clone());
                                    let (tx, rx) = mpsc::channel();
                                    self.work = Some(rx);
                                    self.status = "Previewing locally…".into();
                                    thread::spawn(move || {
                                        let _ =
                                            tx.send(Done::Preview(preview(&p, &o, Some(&cancel))));
                                    });
                                }
                                Err(e) => self.status = e,
                            }
                        }
                    }
                    ui.separator();
                    ui.horizontal(|ui| {
                        if ui.button("Choose existing parent…").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_folder() {
                                self.parent = Some(p);
                            }
                        }
                        if let Some(p) = &self.parent {
                            ui.label(p.file_name().unwrap_or_default().to_string_lossy());
                        }
                    });
                    ui.horizontal(|ui| {
                        ui.label("New directory name");
                        ui.text_edit_singleline(&mut self.name);
                        if ui
                            .add_enabled(
                                self.plan.is_some(),
                                egui::Button::new("Export verified parts"),
                            )
                            .clicked()
                        {
                            if let (Some(p), Some(parent), Some(plan)) =
                                (self.source.clone(), self.parent.clone(), self.plan.clone())
                            {
                                if self.name.is_empty()
                                    || PathBuf::from(&self.name)
                                        .file_name()
                                        .and_then(|x| x.to_str())
                                        != Some(self.name.as_str())
                                    || self.name == "."
                                    || self.name == ".."
                                {
                                    self.status = "Choose safe new directory name.".into();
                                } else {
                                    let out = parent.join(&self.name);
                                    let cancel = Arc::new(AtomicBool::new(false));
                                    self.cancel = Some(cancel.clone());
                                    let (tx, rx) = mpsc::channel();
                                    self.work = Some(rx);
                                    self.status = "Staging and verifying…".into();
                                    thread::spawn(move || {
                                        let _ = tx.send(Done::Export(split(
                                            &p,
                                            &out,
                                            &plan.options,
                                            Some(&plan),
                                            Some(&cancel),
                                        )));
                                    });
                                }
                            } else {
                                self.status = "Choose parent and preview first.".into();
                            }
                        }
                    });
                });
                if self.work.is_some() && ui.button("Cancel").clicked() {
                    if let Some(c) = &self.cancel {
                        c.store(true, Ordering::Relaxed);
                    }
                }
                egui::ScrollArea::vertical()
                    .max_height((ui.available_height() - 32.).max(60.))
                    .show(ui, |ui| {
                        if let Some(p) = &self.plan {
                            ui.monospace(
                                serde_json::to_string_pretty(&p.report).unwrap_or_default(),
                            );
                        }
                    });
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "DataSlice",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([900., 680.]),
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
