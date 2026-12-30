use clap::{Args, Parser, Subcommand};
use printproof::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about = "Computed paper layout preview")]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Command>,
}
#[derive(Subcommand)]
enum Command {
    Gui,
    Layout {
        width: u32,
        height: u32,
        #[command(flatten)]
        settings: Settings,
    },
    Preview {
        image: PathBuf,
        #[arg(long)]
        output: Option<PathBuf>,
        #[arg(long, default_value_t = 96)]
        preview_dpi: u32,
        #[arg(long)]
        no_guides: bool,
        #[command(flatten)]
        settings: Settings,
    },
}
#[derive(Args)]
struct Settings {
    #[arg(long, default_value = "A4")]
    paper: String,
    #[arg(long, default_value = "portrait")]
    orientation: String,
    #[arg(long, default_value = "fit")]
    mode: String,
    #[arg(long,num_args=4,default_values_t=[5.,5.,5.,5.])]
    margins: Vec<f64>,
    #[arg(long, default_value_t = 300.)]
    source_dpi: f64,
    #[arg(long)]
    json: bool,
}
impl Settings {
    fn options(&self) -> Options {
        Options {
            paper: self.paper.clone(),
            orientation: self.orientation.clone(),
            mode: self.mode.clone(),
            margins: self.margins.clone().try_into().unwrap_or([5.; 4]),
            source_dpi: self.source_dpi,
        }
    }
}
fn show(l: &Layout, json: bool) -> Result<()> {
    if json {
        println!(
            "{}",
            serde_json::to_string_pretty(l).map_err(|e| e.to_string())?
        );
    } else {
        print!("{}", describe(l));
    }
    Ok(())
}
fn run(a: Cli) -> Result<()> {
    match a.cmd.unwrap_or(Command::Gui) {
        Command::Gui => {
            #[cfg(feature = "gui")]
            {
                ui::run()
            }
            #[cfg(not(feature = "gui"))]
            {
                Err("GUI feature not built".into())
            }
        }
        Command::Layout {
            width,
            height,
            settings,
        } => show(&compute(width, height, &settings.options())?, settings.json),
        Command::Preview {
            image,
            output,
            preview_dpi,
            no_guides,
            settings,
        } => {
            let im = open_image(&image)?;
            let l = compute(im.width(), im.height(), &settings.options())?;
            if let Some(path) = output {
                export_png(&im, &l, &path, preview_dpi, !no_guides)?;
            }
            show(&l, settings.json)
        }
    }
}
fn main() {
    if let Err(e) = run(Cli::parse()) {
        eprintln!("PrintProof: {e}");
        std::process::exit(1);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    use image::{DynamicImage, RgbImage, RgbaImage};
    struct App {
        image: Option<RgbaImage>,
        path: Option<PathBuf>,
        o: Options,
        dpi: u32,
        guides: bool,
        plan: Option<Layout>,
        page: Option<RgbImage>,
        original_tex: Option<egui::TextureHandle>,
        page_tex: Option<egui::TextureHandle>,
        status: String,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                image: None,
                path: None,
                o: Options::default(),
                dpi: 96,
                guides: true,
                plan: None,
                page: None,
                original_tex: None,
                page_tex: None,
                status: "Choose a local raster image.".into(),
            }
        }
    }
    fn texture(ctx: &egui::Context, id: &str, image: DynamicImage) -> egui::TextureHandle {
        let im = image.thumbnail(1000, 1000).into_rgba8();
        ctx.load_texture(
            id,
            egui::ColorImage::from_rgba_unmultiplied(
                [im.width() as usize, im.height() as usize],
                im.as_raw(),
            ),
            egui::TextureOptions::LINEAR,
        )
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("PrintProof");
                ui.label("Computed printing preview • No printing • No settings changes");
                ui.separator();
                ui.horizontal(|ui| {
                    if ui.button("Choose local image…").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            match open_image(&p) {
                                Ok(im) => {
                                    self.original_tex = Some(texture(
                                        ctx,
                                        "source",
                                        DynamicImage::ImageRgba8({
                                            let scale = 1f64
                                                .min(1000. / im.width() as f64)
                                                .min(1000. / im.height() as f64);
                                            image::imageops::thumbnail(
                                                &im,
                                                (im.width() as f64 * scale).max(1.) as u32,
                                                (im.height() as f64 * scale).max(1.) as u32,
                                            )
                                        }),
                                    ));
                                    self.image = Some(im);
                                    self.path = Some(p);
                                    self.plan = None;
                                    self.page = None;
                                    self.page_tex = None;
                                    self.status = "Image decoded; calculate preview.".into()
                                }
                                Err(e) => self.status = e,
                            }
                        }
                    }
                    if let Some(p) = &self.path {
                        ui.label(p.file_name().unwrap_or_default().to_string_lossy());
                    }
                });
                let mut changed = false;
                ui.horizontal(|ui| {
                    egui::ComboBox::from_label("Paper")
                        .selected_text(&self.o.paper)
                        .show_ui(ui, |ui| {
                            for (p, _, _) in PAPERS {
                                changed |= ui
                                    .selectable_value(&mut self.o.paper, p.into(), p)
                                    .changed();
                            }
                        });
                    egui::ComboBox::from_label("Orientation")
                        .selected_text(&self.o.orientation)
                        .show_ui(ui, |ui| {
                            for p in ["portrait", "landscape"] {
                                changed |= ui
                                    .selectable_value(&mut self.o.orientation, p.into(), p)
                                    .changed();
                            }
                        });
                    egui::ComboBox::from_label("Mode")
                        .selected_text(&self.o.mode)
                        .show_ui(ui, |ui| {
                            for p in ["fit", "fill", "actual"] {
                                changed |=
                                    ui.selectable_value(&mut self.o.mode, p.into(), p).changed();
                            }
                        });
                });
                ui.horizontal(|ui| {
                    for (i, name) in ["Top", "Right", "Bottom", "Left"].iter().enumerate() {
                        ui.label(*name);
                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.o.margins[i])
                                    .speed(0.1)
                                    .range(0.0..=500.),
                            )
                            .changed();
                    }
                });
                ui.horizontal(|ui| {
                    ui.label("Source DPI assumption");
                    changed |= ui
                        .add(egui::DragValue::new(&mut self.o.source_dpi).range(1.0..=10000.))
                        .changed();
                    ui.label("Preview DPI");
                    changed |= ui
                        .add(egui::DragValue::new(&mut self.dpi).range(36..=144))
                        .changed();
                    changed |= ui.checkbox(&mut self.guides, "Margin guides").changed();
                });
                if changed {
                    self.plan = None;
                    self.page = None;
                    self.page_tex = None;
                }
                ui.horizontal(|ui| {
                    if ui.button("Compute page preview").clicked() {
                        if let Some(im) = &self.image {
                            match compute(im.width(), im.height(), &self.o).and_then(|l| {
                                render_page(im, &l, self.dpi, self.guides).map(|p| (l, p))
                            }) {
                                Ok((l, p)) => {
                                    self.page_tex = Some(texture(
                                        ctx,
                                        "page",
                                        DynamicImage::ImageRgb8(p.clone()),
                                    ));
                                    self.plan = Some(l);
                                    self.page = Some(p);
                                    self.status =
                                        "Computed preview ready. Physical printer not calibrated."
                                            .into();
                                }
                                Err(e) => self.status = e,
                            }
                        }
                    }
                    if ui.button("Export new PNG preview…").clicked() {
                        if let (Some(im), Some(l), Some(path)) = (
                            &self.image,
                            &self.plan,
                            rfd::FileDialog::new()
                                .set_file_name("print-preview.png")
                                .save_file(),
                        ) {
                            self.status = export_png(im, l, &path, self.dpi, self.guides)
                                .map(|_| "New PNG created.".into())
                                .unwrap_or_else(|e| e);
                        }
                    }
                });
                ui.columns(2, |cols| {
                    for (i, tex) in [self.original_tex.as_ref(), self.page_tex.as_ref()]
                        .iter()
                        .enumerate()
                    {
                        let u = &mut cols[i];
                        u.label(if i == 0 {
                            "SELECTED IMAGE"
                        } else {
                            "COMPUTED PAGE"
                        });
                        if let Some(t) = tex {
                            let sz = t.size_vec2();
                            let factor = (u.available_width() / sz.x).min(300. / sz.y).min(1.);
                            u.add(egui::Image::new((t.id(), sz * factor)));
                        }
                    }
                });
                if let Some(l) = &self.plan {
                    ui.monospace(describe(l));
                }
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "PrintProof",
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
