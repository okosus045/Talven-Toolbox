use clap::Parser;
use markdownfrontmatterlint::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    require: Vec<String>,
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
    let r = lint(
        &common::read(&a.file.unwrap(), 4 * 1024 * 1024)?,
        &a.require,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Valid {} • {} keys • {} issues",
            r.valid,
            r.key_count,
            r.issues.len()
        );
        for i in r.issues {
            println!("{:?} {:?} {}", i.line, i.key, i.code)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        required: String,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("MarkdownFrontMatterLint");
                ui.small("Flat metadata subset • never evaluates YAML");
                ui.horizontal(|ui| {
                    if ui.button("Select Markdown").clicked() {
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
                ui.horizontal(|ui| {
                    ui.label("Required keys (comma-separated)");
                    if ui.text_edit_singleline(&mut self.required).changed() {
                        self.r = None
                    }
                });
                if ui.button("Lint front matter").clicked() {
                    self.r = None;
                    match (|| {
                        let keys = self
                            .required
                            .split(',')
                            .map(str::trim)
                            .filter(|s| !s.is_empty())
                            .map(str::to_owned)
                            .collect::<Vec<_>>();
                        lint(
                            &common::read(
                                self.path.as_ref().ok_or("Select file")?,
                                4 * 1024 * 1024,
                            )?,
                            &keys,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} • {} keys • {} issues",
                                if r.valid {
                                    "Valid subset"
                                } else {
                                    "Invalid/unsupported"
                                },
                                r.key_count,
                                r.issues.len()
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.horizontal(|ui| {
                        ui.label("Filter issues");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("metadata-lint.json")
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
                        for i in r.issues.iter().filter(|i| {
                            format!("{:?} {}", i.key, i.code)
                                .to_lowercase()
                                .contains(&self.filter.to_lowercase())
                        }) {
                            ui.label(format!("{:?} {:?} • {}", i.line, i.key, i.code));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "MarkdownFrontMatterLint",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                required: a.require.join(","),
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
