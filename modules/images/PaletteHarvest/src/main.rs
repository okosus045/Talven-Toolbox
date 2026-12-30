use clap::Parser;
use paletteharvest::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    image: Option<PathBuf>,
    #[arg(long, default_value_t = 8)]
    colors: usize,
    #[arg(long, default_value_t = 1)]
    alpha_min: u8,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("PaletteHarvest: {e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    if a.gui || a.image.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let p = harvest(&load(&a.image.unwrap())?, a.colors, a.alpha_min)?;
    if let Some(path) = a.output {
        save(&p, &path)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&p)?)
    } else {
        println!(
            "PaletteHarvest | {} × {} pixels\nSamples: {:?} | Included {} | Excluded {}",
            p.image_pixels.0,
            p.image_pixels.1,
            p.sample_pixels,
            p.included_samples,
            p.excluded_samples
        );
        for c in p.colors {
            println!("{}  {:.3}%", c.hex, c.percentage)
        }
        println!("{WARNING}")
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        colors: usize,
        alpha: u8,
        p: Option<Palette>,
        tex: Option<e::TextureHandle>,
        msg: String,
        selected: usize,
        edit: String,
        rx: Option<std::sync::mpsc::Receiver<Result<(Palette, image::RgbaImage)>>>,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some(r) = &self.rx {
                let result = match r.try_recv() {
                    Ok(v) => Some(v),
                    Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                        Some(Err("Image worker stopped".into()))
                    }
                    Err(std::sync::mpsc::TryRecvError::Empty) => None,
                };
                if let Some(result) = result {
                    match result {
                        Ok((p, img)) => {
                            self.selected = 0;
                            self.edit = p.colors[0].hex.clone();
                            self.p = Some(p);
                            self.tex = Some(ctx.load_texture(
                                "local",
                                e::ColorImage::from_rgba_unmultiplied(
                                    [img.width() as usize, img.height() as usize],
                                    img.as_raw(),
                                ),
                                Default::default(),
                            ));
                            self.msg = "Palette ready".into()
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                    self.rx = None
                } else {
                    ctx.request_repaint_after(std::time::Duration::from_millis(100));
                }
            }
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("PaletteHarvest");
                ui.label("Local color extraction • no uploads");
                ui.separator();
                ui.add_enabled_ui(self.rx.is_none(), |ui| {
                    ui.horizontal(|ui| {
                        if ui.button("Choose image").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                self.path = Some(p);
                                self.p = None;
                                self.tex = None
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
                    let changed = ui
                        .add(e::Slider::new(&mut self.colors, 1..=24).text("Colors"))
                        .changed()
                        | ui.add(e::Slider::new(&mut self.alpha, 1..=255).text("Alpha cutoff"))
                            .changed();
                    if changed {
                        self.p = None;
                    }
                    if ui.button("Extract palette").clicked() {
                        if let Some(path) = self.path.clone() {
                            let (c, a) = (self.colors, self.alpha);
                            let (tx, rx) = std::sync::mpsc::channel();
                            self.rx = Some(rx);
                            self.p = None;
                            self.msg = "Reading selected image…".into();
                            std::thread::spawn(move || {
                                let _ = tx.send((|| {
                                    let im = load(&path)?;
                                    let p = harvest(&im, c, a)?;
                                    Ok((p, im.thumbnail(700, 300).to_rgba8()))
                                })());
                            });
                        }
                    }
                });
                ui.label(&self.msg);
                if let Some(t) = &self.tex {
                    let size = t.size_vec2();
                    let (r, _) = ui.allocate_exact_size(size, e::Sense::hover());
                    let paint = ui.painter();
                    for y in 0..(size.y / 12.).ceil() as usize {
                        for x in 0..(size.x / 12.).ceil() as usize {
                            paint.rect_filled(
                                e::Rect::from_min_max(
                                    r.min + e::vec2(x as f32 * 12., y as f32 * 12.),
                                    r.min
                                        + e::vec2(
                                            ((x + 1) as f32 * 12.).min(size.x),
                                            ((y + 1) as f32 * 12.).min(size.y),
                                        ),
                                ),
                                0.,
                                if (x + y) % 2 == 0 {
                                    e::Color32::GRAY
                                } else {
                                    e::Color32::WHITE
                                },
                            );
                        }
                    }
                    paint.image(
                        t.id(),
                        r,
                        e::Rect::from_min_max(e::Pos2::ZERO, e::pos2(1., 1.)),
                        e::Color32::WHITE,
                    );
                }
                if let Some(p) = &mut self.p {
                    let (r, _) = ui
                        .allocate_exact_size(e::vec2(ui.available_width(), 30.), e::Sense::hover());
                    let mut x = r.left();
                    for c in &p.colors {
                        let w = r.width() * c.percentage as f32 / 100.;
                        ui.painter().rect_filled(
                            e::Rect::from_min_size(e::pos2(x, r.top()), e::vec2(w, r.height())),
                            0.,
                            hex(&c.hex),
                        );
                        x += w;
                    }
                    e::ScrollArea::vertical().max_height(240.).show(ui, |ui| {
                        for (i, c) in p.colors.iter().enumerate() {
                            ui.horizontal(|ui| {
                                let (r, _) =
                                    ui.allocate_exact_size(e::vec2(48., 24.), e::Sense::hover());
                                ui.painter().rect_filled(r, 2., hex(&c.hex));
                                if ui
                                    .selectable_label(
                                        i == self.selected,
                                        format!(
                                            "{}  {:.3}%{}",
                                            c.hex,
                                            c.percentage,
                                            if c.edited { " (edited)" } else { "" }
                                        ),
                                    )
                                    .clicked()
                                {
                                    self.selected = i;
                                    self.edit = c.hex.clone();
                                }
                            });
                        }
                    });
                    ui.horizontal(|ui| {
                        ui.text_edit_singleline(&mut self.edit);
                        if ui.button("Apply HEX").clicked() {
                            self.msg = p
                                .edit(self.selected, &self.edit)
                                .map(|_| "Swatch edited".into())
                                .unwrap_or_else(|e| e.to_string());
                        }
                        if ui.button("Copy HEX").clicked() {
                            ctx.copy_text(p.colors[self.selected].hex.clone());
                        }
                    });
                    ui.horizontal(|ui| {
                        for ext in ["json", "svg", "ase"] {
                            if ui.button(format!("Export {ext}")).clicked() {
                                if let Some(path) = rfd::FileDialog::new()
                                    .set_file_name(format!("palette.{ext}"))
                                    .save_file()
                                {
                                    self.msg = save(p, &path)
                                        .map(|_| "New palette saved".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                        }
                    });
                    ui.small(WARNING);
                }
            });
        }
    }
    fn hex(s: &str) -> e::Color32 {
        let v = u32::from_str_radix(&s[1..], 16).unwrap_or(0);
        e::Color32::from_rgb((v >> 16) as u8, (v >> 8) as u8, v as u8)
    }
    eframe::run_native(
        "PaletteHarvest",
        eframe::NativeOptions {
            viewport: e::ViewportBuilder::default().with_inner_size([850., 800.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.image,
                colors: a.colors,
                alpha: a.alpha_min,
                p: None,
                tex: None,
                msg: String::new(),
                selected: 0,
                edit: String::new(),
                rx: None,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
