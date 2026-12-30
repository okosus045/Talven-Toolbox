use clap::Parser;
use std::path::PathBuf;
use tablejoin::*;
#[derive(Parser)]
#[command(version, about = "Local CSV/TSV inner and left joins")]
struct Args {
    left: Option<PathBuf>,
    right: Option<PathBuf>,
    #[arg(long)]
    key: Vec<String>,
    #[arg(long)]
    right_key: Vec<String>,
    #[arg(long = "join", default_value = "inner")]
    mode: String,
    #[arg(long, default_value = "auto")]
    left_separator: String,
    #[arg(long, default_value = "auto")]
    right_separator: String,
    #[arg(long, default_value = "auto")]
    left_encoding: String,
    #[arg(long, default_value = "auto")]
    right_encoding: String,
    #[arg(long)]
    export: Option<PathBuf>,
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
    let p = plan(
        l,
        r,
        &a.key,
        if a.right_key.is_empty() {
            None
        } else {
            Some(&a.right_key)
        },
        &a.mode,
    )?;
    if let Some(out) = a.export {
        export(&p, &out)?;
        eprintln!(
            "Export includes joined values. Formula-like text escaped; review before sharing."
        );
    }
    if let Some(out) = a.report {
        save_report(&p, &out)?;
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&p.report).map_err(|e| e.to_string())?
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
        keys: [Vec<(String, bool)>; 2],
        mode: String,
        plan: Option<Plan>,
        confirm: bool,
        status: String,
    }
    impl Default for App {
        fn default() -> Self {
            Self {
                paths: [None, None],
                sep: ["auto".into(), "auto".into()],
                enc: ["auto".into(), "auto".into()],
                tables: None,
                keys: [vec![], vec![]],
                mode: "inner".into(),
                plan: None,
                confirm: false,
                status: "Choose two local tables.".into(),
            }
        }
    }
    impl App {
        fn clear(&mut self) {
            self.plan = None;
            self.confirm = false;
        }
        fn invalidate(&mut self) {
            self.tables = None;
            self.keys = [vec![], vec![]];
            self.clear();
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("TableJoin");
                ui.label("Unique paired keys • Local inner/left joins • Read-only originals");
                ui.separator();
                let mut changed = false;
                ui.columns(2, |cols| {
                    for i in 0..2 {
                        let u = &mut cols[i];
                        u.label(if i == 0 {
                            "01   LEFT TABLE"
                        } else {
                            "02   RIGHT TABLE"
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
                                self.keys = [
                                    l.headers.iter().map(|h| (h.clone(), false)).collect(),
                                    r.headers.iter().map(|h| (h.clone(), false)).collect(),
                                ];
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
                ui.label("Keys pair in displayed header order");
                let mut changed = false;
                ui.columns(2, |cols| {
                    for i in 0..2 {
                        egui::ScrollArea::vertical()
                            .id_salt(i)
                            .max_height(130.)
                            .show(&mut cols[i], |ui| {
                                for (k, on) in &mut self.keys[i] {
                                    changed |= ui.checkbox(on, k.as_str()).changed();
                                }
                            });
                    }
                });
                egui::ComboBox::from_label("Join mode")
                    .selected_text(&self.mode)
                    .show_ui(ui, |ui| {
                        for n in ["inner", "left"] {
                            changed |= ui.selectable_value(&mut self.mode, n.into(), n).changed();
                        }
                    });
                if changed {
                    self.clear();
                }
                ui.horizontal(|ui| {
                    if ui.button("Preview counts").clicked() {
                        if let Some((l, r)) = &self.tables {
                            let ks = self
                                .keys
                                .iter()
                                .map(|v| {
                                    v.iter()
                                        .filter(|(_, on)| *on)
                                        .map(|(k, _)| k.clone())
                                        .collect::<Vec<_>>()
                                })
                                .collect::<Vec<_>>();
                            match plan(l.clone(), r.clone(), &ks[0], Some(&ks[1]), &self.mode) {
                                Ok(p) => {
                                    self.plan = Some(p);
                                    self.status = "Preview complete.".into();
                                }
                                Err(e) => {
                                    self.clear();
                                    self.status = e
                                }
                            }
                        }
                    }
                    if ui.button("Save counts JSON…").clicked() {
                        if let Some(p) = &self.plan {
                            if let Some(out) = rfd::FileDialog::new()
                                .set_file_name("counts.json")
                                .save_file()
                            {
                                self.status = save_report(p, &out)
                                    .map(|_| "New report saved.".into())
                                    .unwrap_or_else(|e| e);
                            }
                        }
                    }
                });
                ui.horizontal(|ui| {
                    ui.checkbox(
                        &mut self.confirm,
                        "Export reveals joined values; formula-like text escaped.",
                    );
                    if ui
                        .add_enabled(
                            self.confirm && self.plan.is_some(),
                            egui::Button::new("Export CSV…"),
                        )
                        .clicked()
                    {
                        if let (Some(p), Some(out)) = (
                            &self.plan,
                            rfd::FileDialog::new()
                                .set_file_name("joined.csv")
                                .save_file(),
                        ) {
                            self.status = export(p, &out)
                                .map(|_| "New CSV created.".into())
                                .unwrap_or_else(|e| e);
                        }
                    }
                });
                egui::ScrollArea::vertical()
                    .max_height((ui.available_height() - 32.).max(60.))
                    .show(ui, |ui| {
                        if let Some(p) = &self.plan {
                            ui.monospace(
                                serde_json::to_string_pretty(&p.report).unwrap_or_default(),
                            );
                        }
                    });
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "TableJoin",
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
