use eframe::egui;
use photodatemap::{Item, Scan};
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver},
        Arc,
    },
};
#[derive(Default)]
struct App {
    folder: Option<PathBuf>,
    recursive: bool,
    fallback: bool,
    result: Option<Scan>,
    job: Option<Receiver<Result<Scan, String>>>,
    cancel: Arc<AtomicBool>,
    status: String,
    month: Option<String>,
    preview: Option<egui::TextureHandle>,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        if let Some(j) = &self.job {
            if let Ok(r) = j.try_recv() {
                match r {
                    Ok(s) => {
                        self.status = format!(
                            "{} photos • {} skipped{}",
                            s.items.len(),
                            s.skipped,
                            if s.cancelled {
                                " • cancelled"
                            } else if s.truncated {
                                " • truncated"
                            } else {
                                ""
                            }
                        );
                        self.result = Some(s)
                    }
                    Err(e) => self.status = e,
                }
                self.job = None;
            }
        }
        egui::TopBottomPanel::top("top").show(ctx, |ui| {
            ui.heading("PhotoDateMap");
            ui.label("Local capture-month timeline • Camera metadata is a hint, not proof");
            ui.separator();
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(self.job.is_none(), egui::Button::new("Choose folder…"))
                    .clicked()
                {
                    if let Some(p) = rfd::FileDialog::new().pick_folder() {
                        self.folder = Some(p);
                        self.result = None;
                        self.preview = None;
                        self.month = None;
                    }
                }
                ui.label(
                    self.folder
                        .as_ref()
                        .map(|p| p.display().to_string())
                        .unwrap_or("No folder selected".into()),
                );
            });
            ui.horizontal(|ui| {
                ui.checkbox(&mut self.recursive, "Include subfolders");
                ui.checkbox(&mut self.fallback, "Use modified UTC fallback");
                if ui
                    .add_enabled(
                        self.folder.is_some() && self.job.is_none(),
                        egui::Button::new("Scan"),
                    )
                    .clicked()
                {
                    let p = self.folder.clone().unwrap();
                    let (rec, fall) = (self.recursive, self.fallback);
                    let c = Arc::new(AtomicBool::new(false));
                    self.cancel = c.clone();
                    let (tx, rx) = mpsc::channel();
                    self.job = Some(rx);
                    self.status = "Scanning locally…".into();
                    self.result = None;
                    self.preview = None;
                    self.month = None;
                    let ctx = ctx.clone();
                    std::thread::spawn(move || {
                        let _ = tx.send(photodatemap::scan(&p, rec, fall, 2000, &c));
                        ctx.request_repaint();
                    });
                }
                if ui
                    .add_enabled(self.job.is_some(), egui::Button::new("Cancel"))
                    .clicked()
                {
                    self.cancel.store(true, Ordering::Relaxed);
                }
                if ui
                    .add_enabled(
                        self.result.is_some(),
                        egui::Button::new("Export aggregate JSON…"),
                    )
                    .clicked()
                {
                    if let Some(p) = rfd::FileDialog::new()
                        .add_filter("JSON", &["json"])
                        .save_file()
                    {
                        self.status = photodatemap::export(self.result.as_ref().unwrap(), &p)
                            .map(|_| "Saved new report".into())
                            .unwrap_or_else(|e| e);
                    }
                }
            });
            ui.label(&self.status);
        });
        egui::SidePanel::left("months")
            .default_width(330.)
            .show(ctx, |ui| {
                ui.heading("Capture months");
                if let Some(s) = &self.result {
                    egui::ScrollArea::vertical().show(ui, |ui| {
                        for m in s.report().months {
                            if ui
                                .selectable_label(
                                    self.month.as_deref() == Some(&m.month),
                                    format!("{} • {}  ({})", m.month, m.count, m.date_source),
                                )
                                .clicked()
                            {
                                self.month = Some(m.month);
                                self.preview = None;
                            }
                        }
                    });
                }
            });
        let mut selected: Option<Item> = None;
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("Local photos");if let Some(t)=&self.preview{ui.image(t);}ui.label("Click a photo to preview it locally. No filenames or capture times in aggregate export.");if let Some(s)=&self.result{egui::ScrollArea::vertical().show(ui,|ui|{for i in &s.items{if self.month.as_ref().is_none_or(|m|m==&i.month)&&ui.button(format!("{} • {}",i.path.file_name().unwrap_or_default().to_string_lossy(),i.source)).clicked(){selected=Some(i.clone());}}});}});
        if let Some(i) = selected {
            match photodatemap::thumbnail_scoped(self.folder.as_ref().unwrap(), &i) {
                Ok(im) => {
                    self.preview = Some(ctx.load_texture(
                        "photo",
                        egui::ColorImage::from_rgb(
                            [im.width() as usize, im.height() as usize],
                            im.as_raw(),
                        ),
                        Default::default(),
                    ))
                }
                Err(e) => self.status = e,
            }
        }
        if self.job.is_some() {
            ctx.request_repaint_after(std::time::Duration::from_millis(100));
        }
    }
}
pub fn run() -> Result<(), String> {
    eframe::run_native(
        "PhotoDateMap",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1040., 740.])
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
