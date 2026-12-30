use clap::Parser;
use colorvisionpreview::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    image: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
    #[arg(long, default_value = "deutan")]
    mode: String,
    #[arg(long, default_value_t = 100)]
    amount: u8,
    #[arg(long, default_value = "auto")]
    backend: String,
    #[arg(long)]
    output: Option<PathBuf>,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("ColorVisionPreview: {e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    matrix(&a.mode, a.amount)?;
    if !matches!(a.backend.as_str(), "auto" | "scalar") {
        return Err("Native Rust scalar backend: use auto or scalar".into());
    }
    if a.gui || a.image.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let p = a.output.ok_or("Specify --output or --gui")?;
    let im = simulate(&load(&a.image.unwrap())?, &a.mode, a.amount, &|| false)?;
    export(&im, &p)?;
    println!(
        "Created approximate {} preview at amount {}% ({}×{}). Original unchanged.\n{WARNING}",
        a.mode,
        a.amount,
        im.width(),
        im.height()
    );
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    use image::RgbImage;
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    };
    type Job = (
        mpsc::Receiver<Result<(RgbImage, RgbImage)>>,
        Arc<AtomicBool>,
    );
    struct App {
        path: Option<PathBuf>,
        mode: String,
        amount: u8,
        job: Option<Job>,
        tex: Option<(e::TextureHandle, e::TextureHandle)>,
        out: Option<RgbImage>,
        msg: String,
    }
    impl App {
        fn clear(&mut self) {
            self.tex = None;
            self.out = None
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some((rx, _)) = &self.job {
                match rx.try_recv() {
                    Ok(result) => {
                        match result {
                            Ok((a, b)) => {
                                let tex = |im: &RgbImage, name: &str| {
                                    let s = image::imageops::thumbnail(im, 960, 960);
                                    ctx.load_texture(
                                        name,
                                        e::ColorImage::from_rgb(
                                            [s.width() as usize, s.height() as usize],
                                            s.as_raw(),
                                        ),
                                        Default::default(),
                                    )
                                };
                                self.tex = Some((tex(&a, "original"), tex(&b, "simulation")));
                                self.msg = format!("{} × {} px • preview", b.width(), b.height());
                                self.out = Some(b)
                            }
                            Err(err) => self.msg = err.to_string(),
                        }
                        self.job = None
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        self.msg = "Worker stopped".into();
                        self.job = None
                    }
                    _ => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
                }
            }
            e::TopBottomPanel::top("options").show(ctx, |ui| {
                ui.heading("ColorVisionPreview");
                ui.label(WARNING);
                ui.separator();
                ui.add_enabled_ui(self.job.is_none(), |ui| {
                    ui.horizontal(|ui| {
                        if ui.button("Choose image").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                self.path = Some(p);
                                self.clear()
                            }
                        }
                        ui.label(
                            self.path
                                .as_ref()
                                .and_then(|p| p.file_name())
                                .map(|s| s.to_string_lossy())
                                .unwrap_or_default(),
                        );
                    });
                    let old = (self.mode.clone(), self.amount);
                    ui.horizontal(|ui| {
                        for m in MODES {
                            ui.selectable_value(&mut self.mode, m.into(), m);
                        }
                        ui.add(
                            e::Slider::new(&mut self.amount, 0..=100).text("Simulation amount %"),
                        );
                    });
                    if old != (self.mode.clone(), self.amount) {
                        self.clear()
                    }
                    ui.horizontal(|ui| {
                        if ui.button("Render preview").clicked() {
                            if let Some(p) = self.path.clone() {
                                self.clear();
                                let (m, a) = (self.mode.clone(), self.amount);
                                let (tx, rx) = mpsc::channel();
                                let cancel = Arc::new(AtomicBool::new(false));
                                self.job = Some((rx, cancel.clone()));
                                self.msg = "Processing local image…".into();
                                std::thread::spawn(move || {
                                    let _ = tx.send((|| {
                                        let im = load(&p)?;
                                        let out = simulate(&im, &m, a, &|| {
                                            cancel.load(Ordering::Relaxed)
                                        })?;
                                        Ok((im, out))
                                    })());
                                });
                            }
                        }
                        if let Some(im) = &self.out {
                            if ui.button("Export full-size PNG").clicked() {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("simulation.png")
                                    .save_file()
                                {
                                    self.msg = export(im, &p)
                                        .map(|_| "New PNG saved".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                        }
                    });
                });
                if let Some((_, c)) = &self.job {
                    if ui.button("Cancel").clicked() {
                        c.store(true, Ordering::Relaxed)
                    }
                }
                ui.label(&self.msg);
            });
            e::CentralPanel::default().show(ctx, |ui| {
                if let Some((a, b)) = &self.tex {
                    ui.columns(2, |cols| {
                        for (i, t) in [a, b].into_iter().enumerate() {
                            cols[i].heading(if i == 0 {
                                "Original visible RGB"
                            } else {
                                "Approximate simulation"
                            });
                            let v = t.size_vec2();
                            let av = cols[i].available_size();
                            let f = (av.x / v.x).min(av.y / v.y).min(1.);
                            cols[i].add(e::Image::new(t).fit_to_exact_size(v * f));
                        }
                    });
                } else {
                    ui.label("Choose a local image, select a model, and render.");
                }
            });
        }
    }
    eframe::run_native(
        "ColorVisionPreview",
        eframe::NativeOptions {
            viewport: e::ViewportBuilder::default().with_inner_size([1100., 780.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.image,
                mode: a.mode,
                amount: a.amount,
                job: None,
                tex: None,
                out: None,
                msg: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
