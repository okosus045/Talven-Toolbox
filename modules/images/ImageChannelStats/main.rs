use clap::Parser;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about = "Local PNG RGBA8 histograms and alpha counts")]
struct Cli {
    file: Option<PathBuf>,
}
fn main() {
    let a = Cli::parse();
    let r = if let Some(p) = a.file {
        imagechannelstats::load(&p).map(|im| {
            println!(
                "{}",
                serde_json::to_string_pretty(&imagechannelstats::stats(&im)).unwrap()
            )
        })
    } else {
        gui()
    };
    if let Err(e) = r {
        eprintln!("{e}");
        std::process::exit(2)
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Specify local PNG file".into())
}
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    use eframe::egui;
    struct App {
        stats: Option<imagechannelstats::Stats>,
        status: String,
        channels: [bool; 4],
    }
    impl eframe::App for App {
        fn update(&mut self, c: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(c, |u| {
                u.heading("Image Channel Stats");
                u.label("PNG decoded to RGBA8 • no OCR, uploads, metadata output or changes");
                if u.button("Open PNG…").clicked() {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("PNG", &["png"])
                        .pick_file()
                    {
                        match imagechannelstats::load(&p) {
                            Ok(im) => {
                                self.stats = Some(imagechannelstats::stats(&im));
                                self.status.clear();
                            }
                            Err(e) => self.status = e,
                        }
                    }
                }
                u.label(&self.status);
                if let Some(r) = &self.stats {
                    u.label(format!("{}×{} • {} pixels", r.width, r.height, r.pixels));
                    u.label(format!(
                        "Alpha: {} clear, {} partial, {} opaque",
                        r.transparent, r.translucent, r.opaque
                    ));
                    u.horizontal(|u| {
                        for (i, v) in self.channels.iter_mut().enumerate() {
                            u.checkbox(v, ["R", "G", "B", "A"][i]);
                        }
                    });
                    let max = r
                        .histogram_rgba
                        .iter()
                        .flatten()
                        .copied()
                        .max()
                        .unwrap_or(1)
                        .max(1);
                    let (rect, _) = u.allocate_exact_size(
                        egui::vec2(u.available_width(), 300.),
                        egui::Sense::hover(),
                    );
                    u.painter().rect_filled(rect, 1., egui::Color32::DARK_GRAY);
                    let colors = [
                        egui::Color32::LIGHT_RED,
                        egui::Color32::LIGHT_GREEN,
                        egui::Color32::LIGHT_BLUE,
                        egui::Color32::WHITE,
                    ];
                    for (i, h) in r.histogram_rgba.iter().enumerate() {
                        if !self.channels[i] {
                            continue;
                        }
                        let pts = h
                            .iter()
                            .enumerate()
                            .map(|(x, n)| {
                                egui::pos2(
                                    rect.left() + rect.width() * x as f32 / 255.,
                                    rect.bottom() - rect.height() * (*n as f64 / max as f64) as f32,
                                )
                            })
                            .collect();
                        u.painter()
                            .add(egui::Shape::line(pts, egui::Stroke::new(1_f32, colors[i])));
                    }
                    u.label(format!("Mean RGBA {:?}", r.mean_rgba));
                    if u.button("Copy numeric report JSON").clicked() {
                        u.ctx().copy_text(serde_json::to_string_pretty(r).unwrap());
                    }
                }
            });
        }
    }
    eframe::run_native(
        "ImageChannelStats",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([950., 640.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App {
                stats: None,
                status: String::new(),
                channels: [true, true, true, true],
            }))
        }),
    )
    .map_err(|e| format!("GUI unavailable: {e}"))
}
