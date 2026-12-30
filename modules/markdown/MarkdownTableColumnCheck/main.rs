use clap::Parser;
use markdowntablecolumncheck::*;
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
            "{} tables • {} column mismatches",
            r.tables.len(),
            r.issues.len()
        );
        for i in r.issues {
            println!(
                "Line {}: expected {} actual {} ({})",
                i.line, i.expected, i.actual, i.code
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
        issues: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("MarkdownTableColumnCheck");
                ui.small("Local pipe-table width diagnostics");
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
                if ui.button("Check tables").clicked() {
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
                                "{} tables • {} column mismatches",
                                r.tables.len(),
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
                        ui.checkbox(&mut self.issues, "Only tables with issues");
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("table-widths.json")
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
                        ui.heading("Tables");
                        for t in r
                            .tables
                            .iter()
                            .filter(|t| !self.issues || t.mismatch_rows > 0)
                        {
                            ui.label(format!(
                                "Header line {} • {} columns • {} rows • {} mismatches",
                                t.header_line, t.columns, t.data_rows, t.mismatch_rows
                            ));
                        }
                        ui.heading("Mismatches");
                        for i in &r.issues {
                            ui.colored_label(
                                e::Color32::LIGHT_RED,
                                format!(
                                    "Line {} • expected {} actual {} • {}",
                                    i.line, i.expected, i.actual, i.code
                                ),
                            );
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "MarkdownTableColumnCheck",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                r: None,
                msg: String::new(),
                issues: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
