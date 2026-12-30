use clap::{Args, Parser, Subcommand};
use imagebudget::*;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
    time::Duration,
};
#[derive(Parser)]
#[command(version, about = "Local verified image budget conversion")]
struct Cli {
    #[command(subcommand)]
    operation: Option<Operation>,
    #[arg(long)]
    gui: bool,
}
#[derive(Subcommand)]
enum Operation {
    Preview(Common),
    Convert {
        #[command(flatten)]
        common: Common,
        #[arg(long)]
        output: PathBuf,
    },
    #[command(name = "__worker", hide = true)]
    Worker {
        input: PathBuf,
        options: PathBuf,
        dir: PathBuf,
    },
}
#[derive(Args)]
struct Common {
    #[arg(long)]
    input: PathBuf,
    #[arg(long, default_value = "jpeg")]
    format: String,
    #[arg(long, group = "budget", required_unless_present = "target_bytes")]
    target_kib: Option<f64>,
    #[arg(long, group = "budget")]
    target_bytes: Option<u64>,
    #[arg(long, default_value_t = 8192)]
    max_width: u32,
    #[arg(long, default_value_t = 8192)]
    max_height: u32,
    #[arg(long, default_value_t = 35)]
    quality_min: u8,
    #[arg(long, default_value_t = 95)]
    quality_max: u8,
    #[arg(long)]
    matte: Option<String>,
    #[arg(long)]
    keep_dimensions: bool,
    #[arg(long)]
    keep_metadata: bool,
}
impl Common {
    fn options(&self) -> Result<Options> {
        let target_bytes = if let Some(n) = self.target_bytes {
            n
        } else {
            let n = self.target_kib.ok_or("Choose byte target")? * 1024.;
            if !n.is_finite() || n < 1. || n > u64::MAX as f64 {
                return Err("Invalid target".into());
            }
            n as u64
        };
        Ok(Options {
            format: self.format.clone(),
            target_bytes,
            max_width: self.max_width,
            max_height: self.max_height,
            quality_min: self.quality_min,
            quality_max: self.quality_max,
            matte: self.matte.clone(),
            keep_dimensions: self.keep_dimensions,
            keep_metadata: self.keep_metadata,
        })
    }
}
fn run(a: Cli, c: &AtomicBool) -> Result<()> {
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
    let executable = std::env::current_exe().map_err(|_| "Cannot locate native worker")?;
    let (common, dest) = match a.operation.unwrap() {
        Operation::Worker {
            input,
            options,
            dir,
        } => return worker(&input, &options, &dir),
        Operation::Preview(common) => (common, None),
        Operation::Convert { common, output } => (common, Some(output)),
    };
    let o = common.options()?;
    if o.keep_metadata {
        eprintln!("Warning: supported source metadata may contain GPS or personal information.");
    }
    let preview = run_worker(
        &executable,
        &common.input,
        &o,
        Some(c),
        Duration::from_secs(45),
    )?;
    if let Some(dest) = dest {
        save_new(&common.input, &dest, &preview)?;
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&preview.report).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    let a = Cli::parse();
    let cancel = Arc::new(AtomicBool::new(false));
    let handler = cancel.clone();
    let _ = ctrlc::set_handler(move || handler.store(true, Ordering::Relaxed));
    if let Err(e) = run(a, &cancel) {
        eprintln!("ImageBudget: {e}");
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
    struct App {
        source: Option<PathBuf>,
        o: Options,
        kib: u64,
        matte: String,
        use_matte: bool,
        preview: Option<Preview>,
        texture: Option<egui::TextureHandle>,
        status: String,
        work: Option<mpsc::Receiver<Result<Preview>>>,
        cancel: Option<Arc<AtomicBool>>,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                source: None,
                o: Options::default(),
                kib: 500,
                matte: "#ffffff".into(),
                use_matte: false,
                preview: None,
                texture: None,
                status: "Choose a local raster image.".into(),
                work: None,
                cancel: None,
            }
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            if let Some(done) = self.work.as_ref().and_then(|r| r.try_recv().ok()) {
                self.work = None;
                self.cancel = None;
                match done {
                    Ok(p) => {
                        match image::load_from_memory(&p.data) {
                            Ok(im) => {
                                let im = im.thumbnail(1000, 1000).into_rgba8();
                                self.texture = Some(ctx.load_texture(
                                    "verified",
                                    egui::ColorImage::from_rgba_unmultiplied(
                                        [im.width() as usize, im.height() as usize],
                                        im.as_raw(),
                                    ),
                                    egui::TextureOptions::LINEAR,
                                ));
                                self.preview = Some(p);
                                self.status="Verified result decoded for review. Save exact bytes when ready.".into()
                            }
                            Err(_) => self.status = "Verified preview could not be decoded.".into(),
                        }
                    }
                    Err(e) => self.status = e,
                }
            }
            if self.work.is_some() {
                ctx.request_repaint_after(Duration::from_millis(80));
            }
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("ImageBudget");
                ui.label("Real encoded-byte budget • Local only • No input changes");
                ui.separator();
                ui.add_enabled_ui(self.work.is_none(), |ui| {
                    let mut changed = false;
                    ui.horizontal(|ui| {
                        if ui.button("Choose local image…").clicked() {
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
                        egui::ComboBox::from_label("Format")
                            .selected_text(&self.o.format)
                            .show_ui(ui, |ui| {
                                for n in ["jpeg", "png"] {
                                    changed |= ui
                                        .selectable_value(&mut self.o.format, n.into(), n)
                                        .changed();
                                }
                            });
                        ui.label("Target KiB");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.kib).range(1..=32768))
                            .changed();
                        ui.label("Max width");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.max_width).range(1..=8192))
                            .changed();
                        ui.label("Max height");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.max_height).range(1..=8192))
                            .changed();
                    });
                    ui.horizontal(|ui| {
                        ui.label("JPEG quality min/max");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.quality_min).range(1..=95))
                            .changed();
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.o.quality_max).range(1..=95))
                            .changed();
                        changed |= ui
                            .checkbox(&mut self.o.keep_dimensions, "Keep dimensions")
                            .changed();
                    });
                    ui.horizontal(|ui| {
                        changed |= ui
                            .checkbox(&mut self.use_matte, "Explicit JPEG matte")
                            .changed();
                        changed |= ui.text_edit_singleline(&mut self.matte).changed();
                        changed |= ui
                            .checkbox(
                                &mut self.o.keep_metadata,
                                "Keep supported metadata (may retain GPS/private data)",
                            )
                            .changed();
                    });
                    if changed {
                        self.preview = None;
                        self.texture = None;
                    }
                    ui.horizontal(|ui| {
                        if ui.button("Calculate verified preview").clicked() {
                            self.preview = None;
                            self.texture = None;
                            if let Some(p) = self.source.clone() {
                                self.o.target_bytes = self.kib * 1024;
                                self.o.matte = if self.use_matte {
                                    Some(self.matte.clone())
                                } else {
                                    None
                                };
                                let o = self.o.clone();
                                if let Err(e) = validate(&o) {
                                    self.status = e;
                                } else if let Ok(exe) = std::env::current_exe() {
                                    let (tx, rx) = mpsc::channel();
                                    let cancel = Arc::new(AtomicBool::new(false));
                                    self.cancel = Some(cancel.clone());
                                    self.work = Some(rx);
                                    self.status = "Calculating in bounded worker process…".into();
                                    thread::spawn(move || {
                                        let _ = tx.send(run_worker(
                                            &exe,
                                            &p,
                                            &o,
                                            Some(&cancel),
                                            Duration::from_secs(45),
                                        ));
                                    });
                                }
                            }
                        }
                        if ui
                            .add_enabled(
                                self.preview.is_some(),
                                egui::Button::new("Save exact verified bytes…"),
                            )
                            .clicked()
                        {
                            if let (Some(p), Some(v)) = (&self.source, &self.preview) {
                                let ext = if v.report.format == "jpeg" {
                                    "jpg"
                                } else {
                                    "png"
                                };
                                if let Some(dest) = rfd::FileDialog::new()
                                    .set_file_name(format!("result.{ext}"))
                                    .save_file()
                                {
                                    self.status = save_new(p, &dest, v)
                                        .map(|_| "New image saved.".into())
                                        .unwrap_or_else(|e| e);
                                }
                            }
                        }
                    });
                });
                if self.work.is_some() && ui.button("Cancel").clicked() {
                    if let Some(c) = &self.cancel {
                        c.store(true, Ordering::Relaxed);
                    }
                }
                ui.columns(2, |cols| {
                    if let Some(t) = &self.texture {
                        let size = t.size_vec2();
                        let factor = (cols[0].available_width() / size.x)
                            .min(350. / size.y)
                            .min(1.);
                        cols[0].add(egui::Image::new((t.id(), size * factor)));
                    }
                    if let Some(p) = &self.preview {
                        egui::ScrollArea::vertical()
                            .max_height(380.)
                            .show(&mut cols[1], |ui| {
                                ui.monospace(
                                    serde_json::to_string_pretty(&p.report).unwrap_or_default(),
                                );
                            });
                    }
                });
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "ImageBudget",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([1000., 740.]),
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
