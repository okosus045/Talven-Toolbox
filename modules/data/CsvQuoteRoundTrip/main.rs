use clap::Parser;
use csvquoteroundtrip::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "comma")]
    source: String,
    #[arg(long, default_value = "comma")]
    dest: String,
    #[arg(long)]
    quote_all: bool,
    #[arg(long)]
    crlf: bool,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    report: Option<PathBuf>,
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
    let (r, out) = roundtrip(
        &common::read(&a.file.unwrap(), 8 * 1024 * 1024)?,
        &a.source,
        &a.dest,
        a.quote_all,
        a.crlf,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, out.as_bytes())?
    }
    if let Some(p) = a.report {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} rows • {} cells • round-trip equal={} • {} formula-like cells (not sanitized)",
            r.rows, r.cells, r.roundtrip_equal, r.formula_like_cells
        )
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        source: String,
        dest: String,
        quote: bool,
        crlf: bool,
        result: Option<(Report, String)>,
        msg: String,
        show: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("CsvQuoteRoundTrip");
                ui.small("Verify decoded cell equality • explicit new output");
                ui.horizontal(|ui| {
                    if ui.button("Select CSV/TSV file").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            self.path = Some(p);
                            self.result = None;
                            self.show = false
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
                let old = (
                    self.source.clone(),
                    self.dest.clone(),
                    self.quote,
                    self.crlf,
                );
                ui.horizontal(|ui| {
                    for (label, d) in [
                        ("Input delimiter", &mut self.source),
                        ("Output delimiter", &mut self.dest),
                    ] {
                        e::ComboBox::from_label(label)
                            .selected_text(d.as_str())
                            .show_ui(ui, |ui| {
                                for n in ["comma", "tab", "semicolon", "pipe"] {
                                    ui.selectable_value(d, n.into(), n);
                                }
                            });
                    }
                    ui.checkbox(&mut self.quote, "Quote all");
                    ui.checkbox(&mut self.crlf, "CRLF records");
                });
                if old
                    != (
                        self.source.clone(),
                        self.dest.clone(),
                        self.quote,
                        self.crlf,
                    )
                {
                    self.result = None;
                    self.show = false
                }
                if ui.button("Parse, serialize, reparse and compare").clicked() {
                    self.result = None;
                    self.show = false;
                    match (|| {
                        roundtrip(
                            &common::read(
                                self.path.as_ref().ok_or("Select file")?,
                                8 * 1024 * 1024,
                            )?,
                            &self.source,
                            &self.dest,
                            self.quote,
                            self.crlf,
                        )
                    })() {
                        Ok((r, s)) => {
                            self.msg = format!(
                                "{} rows • {} cells • equality verified • {} output bytes",
                                r.rows, r.cells, r.output_bytes
                            );
                            self.result = Some((r, s))
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some((r, s)) = &self.result {
                    ui.colored_label(
                        e::Color32::YELLOW,
                        format!(
                            "{} formula-like cells, retained without sanitization.",
                            r.formula_like_cells
                        ),
                    );
                    ui.horizontal(|ui| {
                        ui.checkbox(&mut self.show, "Show output preview (contains values)");
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("roundtrip.json")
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
                        if ui.button("Save NEW table output").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("converted.csv")
                                .save_file()
                            {
                                self.msg = common::write_new(&p, s.as_bytes())
                                    .map(|_| "Saved new verified-cell output".into())
                                    .unwrap_or_else(|e| e.to_string());
                            }
                        }
                    });
                    if self.show {
                        let mut p: String = s.chars().take(50000).collect();
                        e::ScrollArea::vertical().show(ui, |ui| {
                            ui.add(
                                e::TextEdit::multiline(&mut p)
                                    .desired_width(f32::INFINITY)
                                    .desired_rows(20)
                                    .interactive(false),
                            );
                        });
                        if s.chars().count() > 50000 {
                            ui.small("Preview limited; saved output complete.");
                        }
                    }
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "CsvQuoteRoundTrip",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                source: a.source,
                dest: a.dest,
                quote: a.quote_all,
                crlf: a.crlf,
                result: None,
                msg: String::new(),
                show: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
