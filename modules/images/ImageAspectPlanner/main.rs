use clap::Parser;
#[derive(Parser)]
#[command(
    version,
    about = "Integer fit/cover/padding and pixel-art scale calculator"
)]
struct Cli {
    #[arg(num_args = 4)]
    dimensions: Vec<u32>,
}
fn main() {
    let a = Cli::parse();
    let r = if a.dimensions.is_empty() {
        gui()
    } else {
        let x = a.dimensions;
        imageaspectplanner::plan(x[0], x[1], x[2], x[3])
            .map(|r| println!("{}", serde_json::to_string_pretty(&r).unwrap()))
    };
    if let Err(e) = r {
        eprintln!("{e}");
        std::process::exit(2)
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Specify source W H target W H".into())
}
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    use eframe::egui;
    struct App {
        d: [u32; 4],
    }
    impl eframe::App for App {
        fn update(&mut self, c: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(c, |u| {
                u.heading("Image Aspect Planner");
                u.label("Fit, cover, letterbox and integer pixel-art enlargement. No images read.");
                u.horizontal(|u| {
                    for (i, x) in self.d.iter_mut().enumerate() {
                        u.add(
                            egui::DragValue::new(x)
                                .range(1..=32768)
                                .prefix(["Source W ", "H ", "Target W ", "H "][i]),
                        );
                    }
                });
                let Ok(p) = imageaspectplanner::plan(self.d[0], self.d[1], self.d[2], self.d[3])
                else {
                    return;
                };
                u.label(format!(
                    "Exact ratio {}:{} • integer scale {:?}",
                    p.exact_ratio[0], p.exact_ratio[1], p.integer_scale
                ));
                u.columns(2, |cols| {
                    for (i, ui) in cols.iter_mut().enumerate() {
                        let scale = (ui.available_width() / p.target[0] as f32)
                            .min(300. / p.target[1] as f32);
                        let sz = egui::vec2(p.target[0] as f32 * scale, p.target[1] as f32 * scale);
                        let (r, _) = ui.allocate_exact_size(sz, egui::Sense::hover());
                        ui.painter().rect_filled(r, 2., egui::Color32::DARK_GRAY);
                        if i == 0 {
                            let a = egui::vec2(p.pad[0] as f32 * scale, p.pad[1] as f32 * scale);
                            let b = egui::vec2(
                                p.contain[0] as f32 * scale,
                                p.contain[1] as f32 * scale,
                            );
                            ui.painter().rect_filled(
                                egui::Rect::from_min_size(r.min + a, b),
                                1.,
                                egui::Color32::from_rgb(39, 125, 155),
                            );
                            ui.label(format!("Contain {:?}, padding {:?}", p.contain, p.pad));
                        } else {
                            ui.painter()
                                .rect_filled(r, 1., egui::Color32::from_rgb(125, 75, 155));
                            ui.label(format!("Cover {:?}, trim {:?}", p.cover, p.trim));
                        }
                    }
                });
            });
        }
    }
    eframe::run_native(
        "ImageAspectPlanner",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([900., 600.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App {
                d: [640, 480, 1920, 1080],
            }))
        }),
    )
    .map_err(|e| format!("GUI unavailable: {e}"))
}
