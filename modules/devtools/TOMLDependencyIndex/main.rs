use clap::Parser;
use std::path::PathBuf;
use tomldependencyindex::*;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    if a.gui || a.file.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let r = index(&common::read(&a.file.unwrap(), 2 * 1024 * 1024)?)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} entries • {} invalid version requirements",
            r.count, r.invalid_versions
        );
        for d in r.dependencies {
            println!(
                "{} • {} • {:?} • {}",
                d.name, d.source_kind, d.version, d.scope
            )
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        r: Option<Report>,
        msg: String,
        filter: String,
        kind: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("TOMLDependencyIndex");
                ui.small("Local Cargo dependency declaration inventory • no Cargo execution");
                ui.horizontal(|ui| {
                    if ui.button("Select Cargo.toml").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            self.path = Some(p);
                            self.r = None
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
                if ui.button("Index declarations").clicked() {
                    self.r = None;
                    match self
                        .path
                        .as_ref()
                        .ok_or_else(|| -> Box<dyn std::error::Error + Send + Sync> {
                            "Select manifest".into()
                        })
                        .and_then(|p| common::read(p, 2 * 1024 * 1024))
                        .and_then(|s| index(&s))
                    {
                        Ok(r) => {
                            self.msg = format!(
                                "{} entries • {} invalid version requirements",
                                r.count, r.invalid_versions
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!("Source kinds: {:?}", r.source_counts));
                    ui.horizontal(|ui| {
                        ui.label("Filter names");
                        ui.text_edit_singleline(&mut self.filter);
                        e::ComboBox::from_label("Source kind")
                            .selected_text(&self.kind)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut self.kind, "all".into(), "all");
                                for k in r.source_counts.keys() {
                                    ui.selectable_value(&mut self.kind, k.clone(), k);
                                }
                            });
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("dependencies.json")
                                .save_file()
                            {
                                self.msg = serde_json::to_vec_pretty(r)
                                    .map_err(|e| e.into())
                                    .and_then(|b| common::write_new(&p, &b))
                                    .map(|_| "Saved new report".into())
                                    .unwrap_or_else(
                                        |e: Box<dyn std::error::Error + Send + Sync>| e.to_string(),
                                    );
                            }
                        }
                    });
                    e::ScrollArea::vertical().show(ui, |ui| {
                        for x in r.dependencies.iter().filter(|x| {
                            (self.kind == "all" || x.source_kind == self.kind)
                                && x.name.to_lowercase().contains(&self.filter.to_lowercase())
                        }) {
                            ui.label(format!(
                                "{} • {} • {} • {:?} • optional={} • {} features{}",
                                x.name,
                                x.scope,
                                x.source_kind,
                                x.version,
                                x.optional,
                                x.feature_count,
                                if x.invalid_version {
                                    " • invalid version"
                                } else {
                                    ""
                                }
                            ));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "TOMLDependencyIndex",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                r: None,
                msg: String::new(),
                filter: String::new(),
                kind: "all".into(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
