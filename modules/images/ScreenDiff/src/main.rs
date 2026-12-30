use clap::Parser;
use screendiff::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    first: Option<PathBuf>,
    second: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
    #[arg(long, default_value_t = 0)]
    threshold: u8,
    #[arg(long, default_value = "strict")]
    align: String,
    #[arg(long, default_value_t = 32)]
    tile: u32,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    heatmap: Option<PathBuf>,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("ScreenDiff: {e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    if a.gui || (a.first.is_none() && a.second.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let d = compare(
        load(&a.first.ok_or("Select two images")?)?,
        load(&a.second.ok_or("Select two images")?)?,
        a.threshold,
        &a.align,
        a.tile,
        &|| false,
    )?;
    if let Some(p) = a.report {
        export_report(&d, &p)?
    }
    if let Some(p) = a.heatmap {
        export_heatmap(&d, &p)?
    }
    let r = &d.report;
    println!(
        "Changed: {}/{} pixels ({:.4}%)\nRegions: {}; threshold: {}; max delta: {}\nAlignment: {}",
        r.changed_pixels,
        r.total_pixels,
        r.changed_percent,
        r.region_count,
        r.threshold,
        r.max_channel_delta,
        r.alignment
    );
    for (i, v) in r.regions.iter().take(20).enumerate() {
        println!(
            "{}. bounds={:?} changed={}",
            i + 1,
            v.bounds,
            v.changed_pixels
        )
    }
    if r.regions.len() > 20 {
        println!("More regions in JSON report.")
    }
    println!("{NOTE}");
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
    type Job = (mpsc::Receiver<Result<Diff>>, Arc<AtomicBool>);
    struct App {
        first: Option<PathBuf>,
        second: Option<PathBuf>,
        threshold: u8,
        tile: u32,
        approx: bool,
        job: Option<Job>,
        d: Option<Diff>,
        tex: Vec<e::TextureHandle>,
        view: usize,
        focus: bool,
        region: Option<usize>,
        msg: String,
    }
    impl App {
        fn clear(&mut self) {
            self.d = None;
            self.tex.clear();
            self.region = None
        }
        fn textures(&mut self, ctx: &e::Context) {
            self.tex.clear();
            if let Some(d) = &self.d {
                let rect = self
                    .region
                    .and_then(|i| d.report.regions.get(i))
                    .map(|r| r.bounds);
                for (im, name) in [(&d.first, "A"), (&d.second, "B"), (&d.heatmap, "Heatmap")] {
                    let mut source = None;
                    if self.focus {
                        if let Some([l, t, r, b]) = rect {
                            source =
                                Some(image::imageops::crop_imm(im, l, t, r - l, b - t).to_image());
                        }
                    }
                    let im: &RgbImage = source.as_ref().unwrap_or(im);
                    let thumb = image::imageops::thumbnail(im, 1000, 1000);
                    self.tex.push(ctx.load_texture(
                        name,
                        e::ColorImage::from_rgb(
                            [thumb.width() as usize, thumb.height() as usize],
                            thumb.as_raw(),
                        ),
                        Default::default(),
                    ));
                }
            }
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some((rx, _)) = &self.job {
                match rx.try_recv() {
                    Ok(result) => {
                        match result {
                            Ok(d) => {
                                self.msg = format!(
                                    "{} changed pixels • {:.4}% • {} regions",
                                    d.report.changed_pixels,
                                    d.report.changed_percent,
                                    d.report.region_count
                                );
                                self.d = Some(d);
                                self.textures(ctx)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                        self.job = None
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        self.job = None;
                        self.msg = "Worker stopped".into()
                    }
                    _ => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
                }
            }
            e::SidePanel::left("settings")
                .default_width(330.)
                .resizable(true)
                .show(ctx, |ui| {
                    ui.heading("ScreenDiff");
                    ui.small("Private local pixel comparison");
                    ui.separator();
                    ui.add_enabled_ui(self.job.is_none(), |ui| {
                        for i in 0..2 {
                            let choice = if i == 0 {
                                &mut self.first
                            } else {
                                &mut self.second
                            };
                            let mut changed = false;
                            if ui
                                .button(if i == 0 {
                                    "Choose reference A"
                                } else {
                                    "Choose compare B"
                                })
                                .clicked()
                            {
                                if let Some(p) = rfd::FileDialog::new().pick_file() {
                                    *choice = Some(p);
                                    changed = true
                                }
                            }
                            ui.label(
                                choice
                                    .as_ref()
                                    .and_then(|p| p.file_name())
                                    .map(|s| s.to_string_lossy())
                                    .unwrap_or_default(),
                            );
                            if changed {
                                self.clear()
                            }
                        }
                        let old = (self.threshold, self.tile, self.approx);
                        ui.add(e::Slider::new(&mut self.threshold, 0..=255).text("Threshold"));
                        ui.add(e::Slider::new(&mut self.tile, 8..=128).text("Tile size"));
                        ui.checkbox(&mut self.approx, "Resize B to A (approximate)");
                        if old != (self.threshold, self.tile, self.approx) {
                            self.clear()
                        }
                        if ui.button("Compare").clicked() {
                            if let (Some(a), Some(b)) = (self.first.clone(), self.second.clone()) {
                                self.clear();
                                let (t, sz, al) = (
                                    self.threshold,
                                    self.tile,
                                    if self.approx {
                                        "resize-second"
                                    } else {
                                        "strict"
                                    },
                                );
                                let (tx, rx) = mpsc::channel();
                                let c = Arc::new(AtomicBool::new(false));
                                self.job = Some((rx, c.clone()));
                                self.msg = "Processing selected images…".into();
                                std::thread::spawn(move || {
                                    let _ = tx.send((|| {
                                        compare(load(&a)?, load(&b)?, t, al, sz, &|| {
                                            c.load(Ordering::Relaxed)
                                        })
                                    })());
                                });
                            }
                        }
                    });
                    if let Some((_, c)) = &self.job {
                        if ui.button("Cancel").clicked() {
                            c.store(true, Ordering::Relaxed)
                        }
                    }
                    ui.label(&self.msg);
                    let mut refresh = false;
                    if let Some(d) = &self.d {
                        ui.separator();
                        ui.label(format!(
                            "Maximum channel delta: {}\nMean max delta: {:.6}\nAlignment: {}",
                            d.report.max_channel_delta,
                            d.report.mean_max_channel_delta,
                            d.report.alignment
                        ));
                        ui.horizontal(|ui| {
                            for (i, v) in ["All", "Side by side", "Heatmap"].iter().enumerate() {
                                ui.selectable_value(&mut self.view, i, *v);
                            }
                        });
                        refresh |= ui
                            .checkbox(&mut self.focus, "Focus selected region")
                            .changed();
                        if ui.button("Clear region").clicked() {
                            self.region = None;
                            refresh = true;
                        }
                        e::ScrollArea::vertical().max_height(240.).show(ui, |ui| {
                            for (i, r) in d.report.regions.iter().take(1500).enumerate() {
                                if ui
                                    .selectable_label(
                                        self.region == Some(i),
                                        format!(
                                            "#{} • {} px  {:?}",
                                            i + 1,
                                            r.changed_pixels,
                                            r.bounds
                                        ),
                                    )
                                    .clicked()
                                {
                                    self.region = Some(i);
                                    refresh = true
                                }
                            }
                        });
                        if d.report.regions.len() > 1500 {
                            ui.small("Showing first 1,500 regions; full JSON includes all.");
                        }
                        ui.horizontal(|ui| {
                            if ui.button("Export JSON").clicked() {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("diff.json")
                                    .save_file()
                                {
                                    self.msg = export_report(d, &p)
                                        .map(|_| "New report saved".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                            if ui.button("Export heatmap").clicked() {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("heatmap.png")
                                    .save_file()
                                {
                                    self.msg = export_heatmap(d, &p)
                                        .map(|_| "New heatmap saved".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                        });
                        ui.small("Heatmap includes dimmed reference pixels, not redaction.");
                    }
                    if refresh {
                        self.textures(ctx)
                    }
                    ui.separator();
                    ui.small(NOTE);
                });
            e::CentralPanel::default().show(ctx, |ui| {
                if let Some(d) = &self.d {
                    let ids: Vec<usize> = match self.view {
                        1 => vec![0, 1],
                        2 => vec![2],
                        _ => vec![0, 1, 2],
                    };
                    ui.columns(ids.len(), |cols| {
                        for (i, j) in ids.into_iter().enumerate() {
                            if let Some(t) = self.tex.get(j) {
                                cols[i].heading(["Reference A", "Compare B", "Heatmap"][j]);
                                let v = t.size_vec2();
                                let a = cols[i].available_size();
                                let f = (a.x / v.x).min(a.y / v.y).min(1.);
                                let response =
                                    cols[i].add(e::Image::new(t).fit_to_exact_size(v * f));
                                if !self.focus {
                                    if let Some(r) =
                                        self.region.and_then(|k| d.report.regions.get(k))
                                    {
                                        let q = response.rect;
                                        let xy = |x: u32, y: u32| {
                                            q.min
                                                + e::vec2(
                                                    x as f32 / d.first.width() as f32 * q.width(),
                                                    y as f32 / d.first.height() as f32 * q.height(),
                                                )
                                        };
                                        let [l, t, r, b] = r.bounds;
                                        cols[i].painter().rect_stroke(
                                            e::Rect::from_min_max(xy(l, t), xy(r, b)),
                                            0.,
                                            e::Stroke::new(2_f32, e::Color32::LIGHT_BLUE),
                                            e::StrokeKind::Inside,
                                        );
                                    }
                                }
                            }
                        }
                    });
                } else {
                    ui.heading("Before / after / heatmap");
                    ui.label("Choose two local images and compare.");
                }
            });
        }
    }
    eframe::run_native(
        "ScreenDiff",
        eframe::NativeOptions {
            viewport: e::ViewportBuilder::default().with_inner_size([1200., 800.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                first: a.first,
                second: a.second,
                threshold: a.threshold,
                tile: a.tile,
                approx: a.align == "resize-second",
                job: None,
                d: None,
                tex: vec![],
                view: 0,
                focus: false,
                region: None,
                msg: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
