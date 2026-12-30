use clap::Parser;
#[derive(Parser)]
#[command(
    version,
    about = "Physical photo print size and effective pixels per inch"
)]
struct Cli {
    #[arg(num_args = 2)]
    pixels: Vec<u32>,
    #[arg(long, num_args = 2)]
    mm: Vec<f64>,
    #[arg(long, default_value_t = 300.)]
    ppi: f64,
}
fn main() {
    let a = Cli::parse();
    let r = if a.pixels.is_empty() {
        gui()
    } else if a.mm.len() != 2 {
        Err("Specify --mm width height".into())
    } else {
        photoprintmath::calculate(a.pixels[0], a.pixels[1], a.mm[0], a.mm[1], a.ppi)
            .map(|r| println!("{}", serde_json::to_string_pretty(&r).unwrap()))
    };
    if let Err(e) = r {
        eprintln!("{e}");
        std::process::exit(2)
    }
}
#[cfg(not(feature = "gui"))]
fn gui() -> Result<(), String> {
    Err("Specify image pixels and --mm width height".into())
}
#[cfg(feature = "gui")]
fn gui() -> Result<(), String> {
    use eframe::egui;
    struct App {
        w: u32,
        h: u32,
        pw: f64,
        ph: f64,
        p: f64,
    }
    impl eframe::App for App {
        fn update(&mut self, c: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(c, |u| {
                u.heading("Photo Print Math");
                u.label("Effective image PPI, not printer hardware DPI. No image loaded.");
                u.horizontal(|u| {
                    u.add(
                        egui::DragValue::new(&mut self.w)
                            .range(1..=100000)
                            .prefix("Pixels W "),
                    );
                    u.add(
                        egui::DragValue::new(&mut self.h)
                            .range(1..=100000)
                            .prefix("H "),
                    );
                });
                u.horizontal(|u| {
                    for (name, w, h) in [
                        ("10×15 cm", 100., 150.),
                        ("A4", 210., 297.),
                        ("4×6 in", 101.6, 152.4),
                    ] {
                        if u.button(name).clicked() {
                            self.pw = w;
                            self.ph = h;
                        }
                    }
                });
                u.horizontal(|u| {
                    u.add(
                        egui::DragValue::new(&mut self.pw)
                            .range(0.01..=10000.)
                            .prefix("Print W mm "),
                    );
                    u.add(
                        egui::DragValue::new(&mut self.ph)
                            .range(0.01..=10000.)
                            .prefix("H mm "),
                    );
                });
                u.add(
                    egui::DragValue::new(&mut self.p)
                        .range(0.01..=10000.)
                        .prefix("Target PPI "),
                );
                if let Ok(r) = photoprintmath::calculate(self.w, self.h, self.pw, self.ph, self.p) {
                    u.separator();
                    u.heading(format!(
                        "{:.1} × {:.1} effective PPI",
                        r.effective_ppi[0], r.effective_ppi[1]
                    ));
                    u.label(format!(
                        "Required: {} × {} px",
                        r.required_pixels[0], r.required_pixels[1]
                    ));
                    u.label(format!(
                        "At target: {:.1} × {:.1} mm",
                        r.print_at_target_mm[0], r.print_at_target_mm[1]
                    ));
                    u.label(format!(
                        "Aspect difference: {:.2}% (crop/fit may be needed)",
                        r.aspect_difference_percent
                    ));
                    u.add(
                        egui::ProgressBar::new(
                            (r.effective_ppi[0].min(r.effective_ppi[1]) / self.p).min(1.) as f32,
                        )
                        .text("Minimum sampling vs target"),
                    );
                }
            });
        }
    }
    eframe::run_native(
        "PhotoPrintMath",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 550.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App {
                w: 1200,
                h: 1800,
                pw: 101.6,
                ph: 152.4,
                p: 300.,
            }))
        }),
    )
    .map_err(|e| format!("GUI unavailable: {e}"))
}
