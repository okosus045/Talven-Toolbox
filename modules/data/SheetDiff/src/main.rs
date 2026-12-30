use clap::Parser;
use sheetdiff::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(
    version,
    about = "Local CSV/TSV comparison by selected unique key columns"
)]
struct Args {
    left: Option<PathBuf>,
    right: Option<PathBuf>,
    #[arg(long)]
    key: Vec<String>,
    #[arg(long, default_value = "auto")]
    left_separator: String,
    #[arg(long, default_value = "auto")]
    right_separator: String,
    #[arg(long, default_value = "auto")]
    left_encoding: String,
    #[arg(long, default_value = "auto")]
    right_encoding: String,
    #[arg(long)]
    preview: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn run(a: Args) -> Result<()> {
    if a.gui || a.left.is_none() && a.right.is_none() {
        #[cfg(feature = "gui")]
        {
            return ui::run();
        }
        #[cfg(not(feature = "gui"))]
        {
            return Err("GUI feature not built".into());
        }
    }
    let l = load(
        &a.left.ok_or("Choose left file")?,
        &a.left_separator,
        &a.left_encoding,
    )?;
    let r = load(
        &a.right.ok_or("Choose right file")?,
        &a.right_separator,
        &a.right_encoding,
    )?;
    let (report, details) = compare(&l, &r, &a.key, a.preview)?;
    if let Some(p) = a.report {
        save_report(&p, &report)?;
    }
    let value = if a.preview {
        serde_json::json!({"report":report,"local_preview":details})
    } else {
        serde_json::to_value(report).map_err(|e| e.to_string())?
    };
    println!(
        "{}",
        serde_json::to_string_pretty(&value).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    if let Err(e) = run(Args::parse()) {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    struct App {
        paths: [Option<PathBuf>; 2],
        sep: [String; 2],
        enc: [String; 2],
        tables: Option<(Table, Table)>,
        keys: Vec<(String, bool)>,
        preview: bool,
        report: Option<Report>,
        details: Vec<Detail>,
        status: String,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                paths: [None, None],
                sep: ["auto".into(), "auto".into()],
                enc: ["auto".into(), "auto".into()],
                tables: None,
                keys: vec![],
                preview: false,
                report: None,
                details: vec![],
                status: "Choose two local tables.".into(),
            }
        }
    }
    impl App {
        fn clear(&mut self) {
            self.report = None;
            self.details.clear();
        }
        fn invalidate(&mut self) {
            self.tables = None;
            self.keys.clear();
            self.clear();
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("SheetDiff");
                ui.label("Unique row keys • Local comparison • Read-only originals");
                ui.separator();
                let mut changed = false;
                ui.columns(2, |cols| {
                    for i in 0..2 {
                        let u = &mut cols[i];
                        u.label(if i == 0 {
                            "01   Original / left"
                        } else {
                            "02   Updated / right"
                        });
                        if u.button("Choose file…").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                self.paths[i] = Some(p);
                                changed = true;
                            }
                        }
                        if let Some(p) = &self.paths[i] {
                            u.label(p.file_name().unwrap_or_default().to_string_lossy());
                        }
                        egui::ComboBox::from_id_salt(("separator", i))
                            .selected_text(&self.sep[i])
                            .show_ui(u, |ui| {
                                for n in
                                    std::iter::once("auto").chain(DELIMITERS.iter().map(|x| x.0))
                                {
                                    changed |= ui
                                        .selectable_value(&mut self.sep[i], n.into(), n)
                                        .changed();
                                }
                            });
                        egui::ComboBox::from_id_salt(("encoding", i))
                            .selected_text(&self.enc[i])
                            .show_ui(u, |ui| {
                                for n in ENCODINGS {
                                    changed |= ui
                                        .selectable_value(&mut self.enc[i], n.into(), n)
                                        .changed();
                                }
                            });
                    }
                });
                if changed {
                    self.invalidate();
                }
                if ui.button("Load both headers").clicked() {
                    self.invalidate();
                    match (&self.paths[0], &self.paths[1]) {
                        (Some(l), Some(r)) => match load(l, &self.sep[0], &self.enc[0])
                            .and_then(|l| load(r, &self.sep[1], &self.enc[1]).map(|r| (l, r)))
                        {
                            Ok((l, r)) => {
                                self.keys = l
                                    .headers
                                    .iter()
                                    .filter(|h| r.headers.contains(h))
                                    .map(|h| (h.clone(), false))
                                    .collect();
                                self.status =
                                    format!("Loaded {} / {} rows.", l.rows.len(), r.rows.len());
                                self.tables = Some((l, r));
                            }
                            Err(e) => self.status = e,
                        },
                        _ => self.status = "Choose both tables.".into(),
                    }
                }
                ui.separator();
                ui.label("Matching key columns");
                let mut changed = false;
                egui::ScrollArea::vertical()
                    .max_height(130.)
                    .show(ui, |ui| {
                        for (k, on) in &mut self.keys {
                            changed |= ui.checkbox(on, k.as_str()).changed();
                        }
                    });
                changed |= ui
                    .checkbox(&mut self.preview, "Reveal up to 100 affected keys locally")
                    .changed();
                if changed {
                    self.clear();
                }
                ui.horizontal(|ui| {
                    if ui.button("Compare").clicked() {
                        if let Some((l, r)) = &self.tables {
                            let keys = self
                                .keys
                                .iter()
                                .filter(|(_, on)| *on)
                                .map(|(k, _)| k.clone())
                                .collect::<Vec<_>>();
                            match compare(l, r, &keys, self.preview) {
                                Ok((r, d)) => {
                                    self.report = Some(r);
                                    self.details = d;
                                    self.status = "Comparison complete.".into();
                                }
                                Err(e) => {
                                    self.clear();
                                    self.status = e
                                }
                            }
                        }
                    }
                    if ui.button("Save counts report…").clicked() {
                        if let Some(r) = &self.report {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("comparison.json")
                                .save_file()
                            {
                                self.status = save_report(&p, r)
                                    .map(|_| "New report saved.".into())
                                    .unwrap_or_else(|e| e);
                            }
                        }
                    }
                });
                egui::ScrollArea::vertical()
                    .max_height((ui.available_height() - 32.).max(60.))
                    .show(ui, |ui| {
                        if let Some(r) = &self.report {
                            ui.monospace(serde_json::to_string_pretty(r).unwrap_or_default());
                            if self.preview {
                                ui.monospace(
                                    serde_json::to_string_pretty(&self.details).unwrap_or_default(),
                                );
                            }
                        }
                    });
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "SheetDiff",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([900., 680.]),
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
