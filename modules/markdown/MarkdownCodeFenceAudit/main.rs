use clap::Parser;
use markdowncodefenceaudit::*;
use std::path::PathBuf;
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
    let r = check(&common::read(&a.file.unwrap(), 4 * 1024 * 1024)?)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} fences • {} closed • {} unclosed • {} unlabeled",
            r.fences, r.closed, r.unclosed, r.unlabeled
        );
        for (k, v) in r.language_counts {
            println!("{k}: {v}")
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
        open_only: bool,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("MarkdownCodeFenceAudit");
                ui.small("Inspect fence boundaries, never execute code");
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
                if ui.button("Audit fences").clicked() {
                    self.r = None;
                    match self
                        .path
                        .as_ref()
                        .ok_or_else(|| -> Box<dyn std::error::Error + Send + Sync> {
                            "Select file".into()
                        })
                        .and_then(|p| common::read(p, 4 * 1024 * 1024))
                        .and_then(|s| check(&s))
                    {
                        Ok(r) => {
                            self.msg = format!(
                                "{} fences • {} closed • {} unclosed • {} unlabeled",
                                r.fences, r.closed, r.unclosed, r.unlabeled
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.horizontal(|ui| {
                        ui.checkbox(&mut self.open_only, "Unclosed only");
                        ui.label("Filter language");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("fences.json")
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
                    ui.label(format!("Languages: {:?}", r.language_counts));
                    e::ScrollArea::vertical().show(ui, |ui| {
                        for b in r.blocks.iter().filter(|b| {
                            (!self.open_only || b.close_line.is_none())
                                && b.language.contains(&self.filter.to_lowercase())
                        }) {
                            ui.label(format!(
                                "Line {} → {:?} • {}×{} • {} • {} code lines",
                                b.open_line,
                                b.close_line,
                                b.marker,
                                b.length,
                                b.language,
                                b.code_lines
                            ));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "MarkdownCodeFenceAudit",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                r: None,
                msg: String::new(),
                open_only: false,
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
