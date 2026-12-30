use eframe::egui;
use videocropplanner::*;
struct App {
    w: u32,
    h: u32,
    ow: u32,
    oh: u32,
    fx: f64,
    fy: f64,
    mode: String,
    image: Option<image::RgbImage>,
    tex: Option<egui::TextureHandle>,
    preview: Option<egui::TextureHandle>,
    preview_plan: Option<Plan>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            w: 1920,
            h: 1080,
            ow: 1080,
            oh: 1920,
            fx: 0.5,
            fy: 0.5,
            mode: "crop".into(),
            image: None,
            tex: None,
            preview: None,
            preview_plan: None,
            status: String::new(),
        }
    }
}
fn tex(ctx: &egui::Context, id: &str, im: &image::RgbImage) -> egui::TextureHandle {
    let p = image::DynamicImage::ImageRgb8(im.clone())
        .thumbnail(900, 600)
        .to_rgb8();
    ctx.load_texture(
        id,
        egui::ColorImage::from_rgb([p.width() as usize, p.height() as usize], p.as_raw()),
        Default::default(),
    )
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::TopBottomPanel::top("top").show(ctx, |ui| {
            ui.heading("VideoCropPlanner");
            ui.label("Plan aspect ratio and focal point • Local still image only");
            ui.horizontal(|ui| {
                if ui.button("Open still…").clicked() {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter(
                            "Still image",
                            &["png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff"],
                        )
                        .pick_file()
                    {
                        match read_still(&p) {
                            Ok(im) => {
                                (self.w, self.h) = im.dimensions();
                                self.tex = Some(tex(ctx, "input", &im));
                                self.image = Some(im);
                                self.preview = None;
                                self.status = "Still loaded".into()
                            }
                            Err(e) => self.status = e,
                        }
                    }
                }
                if ui.button("Dimensions only").clicked() {
                    self.image = None;
                    self.tex = None;
                    self.preview = None;
                }
                ui.add_enabled(
                    self.image.is_none(),
                    egui::DragValue::new(&mut self.w)
                        .range(1..=16384)
                        .prefix("W "),
                );
                ui.add_enabled(
                    self.image.is_none(),
                    egui::DragValue::new(&mut self.h)
                        .range(1..=16384)
                        .prefix("H "),
                );
            });
            ui.horizontal(|ui| {
                for (label, w, h) in [
                    ("16:9", 1920, 1080),
                    ("9:16", 1080, 1920),
                    ("1:1", 1080, 1080),
                    ("4:3", 1440, 1080),
                ] {
                    if ui.button(label).clicked() {
                        self.ow = w;
                        self.oh = h;
                    }
                }
                ui.add(
                    egui::DragValue::new(&mut self.ow)
                        .range(1..=16384)
                        .prefix("Output W "),
                );
                ui.add(
                    egui::DragValue::new(&mut self.oh)
                        .range(1..=16384)
                        .prefix("H "),
                );
            });
            ui.horizontal(|ui| {
                ui.radio_value(&mut self.mode, "crop".into(), "Crop");
                ui.radio_value(&mut self.mode, "letterbox".into(), "Letterbox");
                ui.add(egui::Slider::new(&mut self.fx, 0. ..=1.).text("Focal X"));
                ui.add(egui::Slider::new(&mut self.fy, 0. ..=1.).text("Focal Y"));
            });
            ui.label(&self.status);
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            let p = match plan(
                self.w, self.h, self.ow, self.oh, &self.mode, self.fx, self.fy,
            ) {
                Ok(p) => p,
                Err(e) => {
                    ui.label(e);
                    return;
                }
            };
            if self.preview_plan.as_ref() != Some(&p) {
                self.preview = None;
            }
            ui.label(format!(
                "Crop {:?}  |  placement {:?}  |  scale {:.4} × {:.4}{}",
                p.crop,
                p.placement,
                p.scale_x,
                p.scale_y,
                if p.exact_aspect {
                    ""
                } else {
                    " • pixel rounding"
                }
            ));
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(self.image.is_some(), egui::Button::new("Render preview"))
                    .clicked()
                {
                    match render(self.image.as_ref().unwrap(), &p) {
                        Ok(im) => {
                            self.preview_plan = Some(p.clone());
                            self.preview = Some(tex(ctx, "preview", &im));
                        }
                        Err(e) => self.status = e,
                    }
                }
                if ui
                    .add_enabled(self.image.is_some(), egui::Button::new("Export new PNG…"))
                    .clicked()
                {
                    if let Some(path) = rfd::FileDialog::new()
                        .add_filter("PNG", &["png"])
                        .save_file()
                    {
                        self.status = export(self.image.as_ref().unwrap(), &p, &path)
                            .map(|_| "Saved new PNG".into())
                            .unwrap_or_else(|e| e)
                    }
                }
            });
            ui.columns(2, |cols| {
                let w = cols[0].available_width().min(500.);
                let h = (w * self.h as f32 / self.w as f32).min(450.);
                let w = h * self.w as f32 / self.h as f32;
                let (r, res) =
                    cols[0].allocate_exact_size(egui::vec2(w, h), egui::Sense::click_and_drag());
                let paint = cols[0].painter();
                if let Some(t) = &self.tex {
                    paint.image(
                        t.id(),
                        r,
                        egui::Rect::from_min_max(egui::pos2(0., 0.), egui::pos2(1., 1.)),
                        egui::Color32::WHITE,
                    );
                } else {
                    paint.rect_filled(r, 0., egui::Color32::DARK_GRAY);
                }
                let [l, t, a, b] = p.crop;
                let convert = |x: u32, y: u32| {
                    egui::pos2(
                        r.left() + r.width() * x as f32 / self.w as f32,
                        r.top() + r.height() * y as f32 / self.h as f32,
                    )
                };
                paint.rect_stroke(
                    egui::Rect::from_min_max(convert(l, t), convert(a, b)),
                    0.,
                    egui::Stroke::new(2_f32, egui::Color32::LIGHT_GREEN),
                    egui::StrokeKind::Inside,
                );
                paint.circle_filled(
                    egui::pos2(
                        r.left() + r.width() * self.fx as f32,
                        r.top() + r.height() * self.fy as f32,
                    ),
                    4.,
                    egui::Color32::YELLOW,
                );
                if let Some(pos) = res.interact_pointer_pos() {
                    self.fx = ((pos.x - r.left()) / r.width()).clamp(0., 1.) as f64;
                    self.fy = ((pos.y - r.top()) / r.height()).clamp(0., 1.) as f64;
                    self.preview = None;
                }
                cols[0].label("Drag on source to adjust focal point.");
                if let Some(t) = &self.preview {
                    cols[1].add(
                        egui::Image::new(t).max_size(egui::vec2(cols[1].available_width(), 450.)),
                    );
                } else {
                    cols[1].label("Render preview to see output.");
                }
            });
        });
    }
}
pub fn run() -> Result<()> {
    eframe::run_native(
        "VideoCropPlanner",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1100., 760.])
                .with_min_inner_size([760., 520.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::<App>::default())
        }),
    )
    .map_err(|e| format!("GUI unavailable: {e}"))
}
