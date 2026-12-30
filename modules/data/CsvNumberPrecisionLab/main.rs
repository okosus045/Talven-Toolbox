use clap::Parser;
use csvnumberprecisionlab::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(
    version,
    about = "Decimal cell precision • mathematical binary64 exactness"
)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "")]
    option: String,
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
    let r = analyze(&common::read(&a.file.unwrap(), 4 * 1024 * 1024)?, &a.option)?;
    let b = serde_json::to_string_pretty(&r)?;
    if let Some(p) = a.output {
        common::write_new(&p, b.as_bytes())?
    }
    println!("{b}");
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        text: String,
        option: String,
        report: String,
        status: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("CsvNumberPrecisionLab");
                ui.small("Decimal cell precision • mathematical binary64 exactness");
                ui.separator();
                ui.horizontal(|ui| {
                    if ui.button("Select local UTF-8 file").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            match common::read(&p, 4 * 1024 * 1024) {
                                Ok(s) => {
                                    self.text = s;
                                    self.report.clear();
                                    self.status = "File loaded; analyze explicitly".into()
                                }
                                Err(err) => self.status = err.to_string(),
                            }
                        }
                    }
                    if ui.button("Clear").clicked() {
                        self.text.clear();
                        self.report.clear();
                        self.status.clear();
                    }
                });
                if !"".is_empty() {
                    ui.horizontal(|ui| {
                        ui.label("");
                        if ui.text_edit_singleline(&mut self.option).changed() {
                            self.report.clear();
                        }
                    });
                }
                ui.label("Paste or edit local input:");
                if ui
                    .add(
                        e::TextEdit::multiline(&mut self.text)
                            .code_editor()
                            .desired_rows(7)
                            .desired_width(f32::INFINITY)
                            .char_limit(4 * 1024 * 1024),
                    )
                    .changed()
                {
                    self.report.clear()
                }
                ui.horizontal(|ui| {
                    if ui.button("Analyze").clicked() {
                        self.report.clear();
                        match analyze(&self.text, &self.option)
                            .and_then(|v| Ok(serde_json::to_string_pretty(&v)?))
                        {
                            Ok(s) => {
                                self.report = s;
                                self.status = "Analysis complete".into()
                            }
                            Err(err) => self.status = err.to_string(),
                        }
                    }
                    if ui
                        .add_enabled(
                            !self.report.is_empty(),
                            e::Button::new("Export new JSON report"),
                        )
                        .clicked()
                    {
                        if let Some(p) = rfd::FileDialog::new()
                            .set_file_name("report.json")
                            .save_file()
                        {
                            self.status = match common::write_new(&p, self.report.as_bytes()) {
                                Ok(()) => "New report saved".into(),
                                Err(e) => e.to_string(),
                            };
                        }
                    }
                });
                ui.label(&self.status);
                ui.separator();
                e::ScrollArea::vertical().show(ui, |ui| {
                    ui.add(
                        e::Label::new(e::RichText::new(&self.report).monospace()).selectable(true),
                    );
                });
            });
        }
    }
    let (text, status) = match a.file.as_ref().map(|p| common::read(p, 4 * 1024 * 1024)) {
        Some(Ok(s)) => (s, String::new()),
        Some(Err(e)) => (String::new(), e.to_string()),
        None => (String::new(), String::new()),
    };
    eframe::run_native(
        "CsvNumberPrecisionLab",
        eframe::NativeOptions {
            viewport: e::ViewportBuilder::default().with_inner_size([850., 650.]),
            ..Default::default()
        },
        Box::new(move |cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                text,
                option: a.option,
                report: String::new(),
                status,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
