use clap::Parser;
use csvdialectprobe::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    no_quotes: bool,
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
    let r = probe(
        &common::read(&a.file.unwrap(), 8 * 1024 * 1024)?,
        !a.no_quotes,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        for c in r.candidates {
            println!("{}: {} records • modal {} columns • inconsistent {} • quote errors {} • LF/CRLF/CR {}/{}/{}",c.delimiter,c.logical_records,c.modal_columns,c.inconsistent_records,c.quote_errors,c.lf,c.crlf,c.cr)
        }
        println!(
            "Unique consistent multicolumn: {:?}",
            r.unique_consistent_multicolumn
        );
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        quotes: bool,
        r: Option<Report>,
        msg: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("CsvDialectProbe");
                ui.small("Local structural evidence • no cell values in reports");
                ui.horizontal(|ui| {
                    if ui.button("Select UTF-8 CSV/TSV").clicked() {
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
                if ui
                    .checkbox(
                        &mut self.quotes,
                        "Double-quoted fields (off = literal quotes)",
                    )
                    .changed()
                {
                    self.r = None
                }
                if ui.button("Analyze candidates").clicked() {
                    self.r = None;
                    match (|| {
                        probe(
                            &common::read(
                                self.path.as_ref().ok_or("Select file")?,
                                8 * 1024 * 1024,
                            )?,
                            self.quotes,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "Unique consistent candidate: {:?}",
                                r.unique_consistent_multicolumn
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    if ui.button("Export JSON report").clicked() {
                        if let Some(p) = rfd::FileDialog::new()
                            .set_file_name("dialects.json")
                            .save_file()
                        {
                            self.msg = serde_json::to_vec_pretty(r)
                                .map_err(|e| e.into())
                                .and_then(|b| common::write_new(&p, &b))
                                .map(|_| "Saved new report".into())
                                .unwrap_or_else(|e: Box<dyn std::error::Error + Send + Sync>| {
                                    e.to_string()
                                });
                        }
                    }
                    e::ScrollArea::both().show(ui, |ui| {
                        e::Grid::new("table").striped(true).show(ui, |ui| {
                            for h in [
                                "Delimiter",
                                "Records",
                                "Min",
                                "Max",
                                "Modal",
                                "Ragged",
                                "Quoted",
                                "Quote errors",
                                "Quoted breaks",
                                "LF",
                                "CRLF",
                                "CR",
                                "Truncated",
                            ] {
                                ui.strong(h);
                            }
                            ui.end_row();
                            for c in &r.candidates {
                                ui.label(c.delimiter);
                                for n in [
                                    c.logical_records,
                                    c.min_columns,
                                    c.max_columns,
                                    c.modal_columns,
                                    c.inconsistent_records,
                                    c.quoted_fields,
                                    c.quote_errors,
                                    c.quoted_line_breaks,
                                    c.lf,
                                    c.crlf,
                                    c.cr,
                                ] {
                                    ui.label(n.to_string());
                                }
                                ui.label(c.truncated.to_string());
                                ui.end_row();
                            }
                        });
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "CsvDialectProbe",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                quotes: !a.no_quotes,
                r: None,
                msg: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
