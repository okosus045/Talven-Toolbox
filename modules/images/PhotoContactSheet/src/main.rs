use clap::Parser;
use photocontactsheet::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    images: Vec<PathBuf>,
    #[arg(long)]
    folder: Option<PathBuf>,
    #[arg(long)]
    recursive: bool,
    #[arg(long)]
    gui: bool,
    #[arg(long, default_value = "A4 portrait")]
    preset: String,
    #[arg(long)]
    width: Option<u32>,
    #[arg(long)]
    height: Option<u32>,
    #[arg(long, default_value_t = 4)]
    rows: u32,
    #[arg(long, default_value_t = 3)]
    cols: u32,
    #[arg(long, default_value_t = 120)]
    margin: u32,
    #[arg(long, default_value_t = 36)]
    gap: u32,
    #[arg(long, default_value = "fit")]
    mode: String,
    #[arg(long)]
    labels: bool,
    #[arg(long, default_value_t = 1)]
    page: usize,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    allow_missing: bool,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("PhotoContactSheet: {e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    let mut paths = a.images;
    if let Some(p) = a.folder {
        let (list, limited) = collect_folder(&p, a.recursive)?;
        paths.extend(list);
        if limited {
            eprintln!("Folder selection may be incomplete")
        }
    }
    let paths = ordered_unique(paths)?;
    let (_, w, h) = PRESETS
        .iter()
        .find(|p| p.0 == a.preset)
        .ok_or("Unknown paper preset")?;
    let l = Layout {
        width: a.width.unwrap_or(*w),
        height: a.height.unwrap_or(*h),
        rows: a.rows,
        cols: a.cols,
        margin: a.margin,
        gap: a.gap,
        cover: match a.mode.as_str() {
            "cover" => true,
            "fit" => false,
            _ => return Err("Use fit or cover".into()),
        },
        labels: a.labels,
    };
    l.validate()?;
    if a.gui || paths.is_empty() {
        if a.output.is_some() {
            return Err("Choose images before export".into());
        }
        #[cfg(feature = "gui")]
        return gui(paths, l);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let p = a.output.ok_or("Specify --output or --gui")?;
    let s = render(&paths, &l, a.page, None, &|| false)?;
    for issue in &s.issues {
        eprintln!("Image #{}: {}", issue.slot, issue.reason)
    }
    export(&s, &p, a.allow_missing)?;
    println!("Created page {}/{}: {} selected images, {} placeholders, {}×{} px. Original files unchanged.",s.page,s.page_count,s.count,s.issues.len(),s.image.width(),s.image.height());
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(paths: Vec<PathBuf>, layout: Layout) -> Result<()> {
    use eframe::egui as e;
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    };
    struct App {
        paths: Vec<PathBuf>,
        layout: Layout,
        choice: usize,
        recursive: bool,
        page: usize,
        sheet: Option<Sheet>,
        tex: Option<e::TextureHandle>,
        allow: bool,
        msg: String,
        job: Option<(mpsc::Receiver<Result<Sheet>>, Arc<AtomicBool>)>,
    }
    impl App {
        fn invalidate(&mut self) {
            self.sheet = None;
            self.tex = None;
            self.allow = false
        }
        fn add(&mut self, mut items: Vec<PathBuf>) {
            let mut list = self.paths.clone();
            list.append(&mut items);
            match ordered_unique(list) {
                Ok(p) => {
                    self.paths = p;
                    self.page = 1;
                    self.invalidate()
                }
                Err(e) => self.msg = e.to_string(),
            }
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some((rx, _)) = &self.job {
                match rx.try_recv() {
                    Ok(res) => {
                        match res {
                            Ok(s) => {
                                let preview = image::DynamicImage::ImageRgb8(s.image.clone())
                                    .thumbnail(860, 860)
                                    .to_rgb8();
                                self.tex = Some(ctx.load_texture(
                                    "sheet",
                                    e::ColorImage::from_rgb(
                                        [preview.width() as usize, preview.height() as usize],
                                        preview.as_raw(),
                                    ),
                                    Default::default(),
                                ));
                                self.msg =
                                    format!("{} images, {} placeholders", s.count, s.issues.len());
                                self.sheet = Some(s)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                        self.job = None
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        self.msg = "Render worker stopped".into();
                        self.job = None
                    }
                    _ => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
                }
            }
            e::SidePanel::left("controls")
                .resizable(true)
                .default_width(345.)
                .show(ctx, |ui| {
                    ui.heading("PhotoContactSheet");
                    ui.small("Private local printable sheets");
                    ui.separator();
                    ui.add_enabled_ui(self.job.is_none(), |ui| {
                        ui.horizontal(|ui| {
                            if ui.button("Add files").clicked() {
                                if let Some(v) = rfd::FileDialog::new().pick_files() {
                                    self.add(v)
                                }
                            }
                            if ui.button("Add folder").clicked() {
                                if let Some(p) = rfd::FileDialog::new().pick_folder() {
                                    match collect_folder(&p, self.recursive) {
                                        Ok((v, limited)) => {
                                            self.add(v);
                                            if limited {
                                                self.msg =
                                                    "Folder selection may be incomplete".into()
                                            }
                                        }
                                        Err(e) => self.msg = e.to_string(),
                                    }
                                }
                            }
                        });
                        ui.checkbox(&mut self.recursive, "Include subfolders");
                        e::ScrollArea::vertical().max_height(190.).show(ui, |ui| {
                            for (i, p) in self.paths.iter().enumerate() {
                                if ui
                                    .selectable_label(i == self.choice, safe_basename(p))
                                    .clicked()
                                {
                                    self.choice = i
                                }
                            }
                        });
                        ui.horizontal(|ui| {
                            let i = self.choice;
                            if ui.button("Up").clicked() && i > 0 && i < self.paths.len() {
                                self.paths.swap(i, i - 1);
                                self.choice -= 1;
                                self.invalidate()
                            }
                            if ui.button("Down").clicked() && i + 1 < self.paths.len() {
                                self.paths.swap(i, i + 1);
                                self.choice += 1;
                                self.invalidate()
                            }
                            if ui.button("Remove").clicked() && i < self.paths.len() {
                                self.paths.remove(i);
                                self.choice = 0;
                                self.page = 1;
                                self.invalidate()
                            }
                            if ui.button("Clear").clicked() {
                                self.paths.clear();
                                self.page = 1;
                                self.invalidate()
                            }
                        });
                        let old = self.layout.clone();
                        e::ComboBox::from_label("Paper")
                            .selected_text("Presets / custom")
                            .show_ui(ui, |ui| {
                                for (n, w, h) in PRESETS {
                                    if ui.button(n).clicked() {
                                        self.layout.width = w;
                                        self.layout.height = h
                                    }
                                }
                            });
                        for (label, v, max) in [
                            ("Width", &mut self.layout.width, 12000),
                            ("Height", &mut self.layout.height, 12000),
                            ("Rows", &mut self.layout.rows, 10),
                            ("Columns", &mut self.layout.cols, 10),
                            ("Margin", &mut self.layout.margin, 1000),
                            ("Gap", &mut self.layout.gap, 500),
                        ] {
                            ui.horizontal(|ui| {
                                ui.label(label);
                                ui.add(e::DragValue::new(v).range(
                                    if label == "Rows" || label == "Columns" {
                                        1
                                    } else {
                                        0
                                    }..=max,
                                ));
                            });
                        }
                        ui.checkbox(&mut self.layout.cover, "Cover / crop");
                        ui.checkbox(&mut self.layout.labels, "Include private basenames");
                        if self.layout != old {
                            self.page = 1;
                            self.invalidate()
                        }
                        let pages = self.layout.pages(self.paths.len());
                        ui.horizontal(|ui| {
                            if ui.button("Prev").clicked() && self.page > 1 {
                                self.page -= 1;
                                self.invalidate()
                            }
                            ui.label(format!("{}/{}", self.page, pages));
                            if ui.button("Next").clicked() && self.page < pages {
                                self.page += 1;
                                self.invalidate()
                            }
                        });
                        if ui.button("Render preview").clicked() {
                            self.invalidate();
                            let (l, p, pg) = (self.layout.clone(), self.paths.clone(), self.page);
                            let (tx, rx) = mpsc::channel();
                            let cancel = Arc::new(AtomicBool::new(false));
                            let c = cancel.clone();
                            self.job = Some((rx, cancel));
                            self.msg = "Rendering…".into();
                            std::thread::spawn(move || {
                                let _ = tx
                                    .send(render(&p, &l, pg, None, &|| c.load(Ordering::Relaxed)));
                            });
                        }
                        if let Some(s) = &self.sheet {
                            if !s.issues.is_empty() {
                                ui.checkbox(&mut self.allow, "Allow placeholders in saved page");
                            }
                            if ui.button("Export this page PNG").clicked() {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("sheet.png")
                                    .save_file()
                                {
                                    self.msg = export(s, &p, self.allow)
                                        .map(|_| "Saved new PNG".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                        }
                    });
                    if let Some((_, c)) = &self.job {
                        if ui.button("Cancel").clicked() {
                            c.store(true, Ordering::Relaxed)
                        }
                    }
                    ui.label(&self.msg);
                    ui.small("PNG has no DPI metadata. Source files remain unchanged.");
                });
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("Page preview");
                if let Some(t) = &self.tex {
                    let v = t.size_vec2();
                    let a = ui.available_size();
                    let f = (a.x / v.x).min(a.y / v.y).min(1.);
                    ui.add(e::Image::new(t).fit_to_exact_size(v * f));
                } else {
                    ui.label("Choose images and render a page.");
                }
            });
        }
    }
    eframe::run_native(
        "PhotoContactSheet",
        eframe::NativeOptions {
            viewport: e::ViewportBuilder::default().with_inner_size([1150., 850.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                paths,
                layout,
                choice: 0,
                recursive: false,
                page: 1,
                sheet: None,
                tex: None,
                allow: false,
                msg: String::new(),
                job: None,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
