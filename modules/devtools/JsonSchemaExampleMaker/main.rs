use clap::Parser;
use jsonschemaexamplemaker::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    schema: Option<PathBuf>,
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
    if a.gui || a.schema.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let v = generate(&common::read(&a.schema.unwrap(), 2 * 1024 * 1024)?)?;
    let bytes = serde_json::to_vec_pretty(&v)?;
    if let Some(p) = a.output {
        common::write_new(&p, &bytes)?
    } else {
        println!("{}", String::from_utf8_lossy(&bytes))
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        text: String,
        value: Option<String>,
        msg: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::SidePanel::left("schema")
                .default_width(430.)
                .show(ctx, |ui| {
                    ui.heading("JsonSchemaExampleMaker");
                    ui.small("Synthetic minimal instance • strict subset");
                    ui.horizontal(|ui| {
                        if ui.button("Select schema JSON").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                match common::read(&p, 2 * 1024 * 1024) {
                                    Ok(s) => {
                                        self.text = s;
                                        self.value = None
                                    }
                                    Err(e) => self.msg = e.to_string(),
                                }
                            }
                        }
                        if ui.button("Load demo").clicked() {
                            self.text = EXAMPLE.into();
                            self.value = None
                        }
                    });
                    if ui
                        .add(
                            e::TextEdit::multiline(&mut self.text)
                                .desired_rows(20)
                                .desired_width(f32::INFINITY)
                                .char_limit(2 * 1024 * 1024),
                        )
                        .changed()
                    {
                        self.value = None
                    }
                    if ui.button("Generate synthetic instance").clicked() {
                        self.value = None;
                        match generate(&self.text)
                            .and_then(|v| Ok(serde_json::to_string_pretty(&v)?))
                        {
                            Ok(s) => {
                                self.msg =
                                    "Synthetic instance ready (supported subset only)".into();
                                self.value = Some(s)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                    ui.label(&self.msg);
                    if let Some(s) = &self.value {
                        if ui.button("Save NEW JSON").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("instance.json")
                                .save_file()
                            {
                                self.msg = common::write_new(&p, s.as_bytes())
                                    .map(|_| "Saved new instance".into())
                                    .unwrap_or_else(|e| e.to_string());
                            }
                        }
                        if ui.button("Copy instance").clicked() {
                            ctx.copy_text(s.clone())
                        }
                    }
                    ui.small("Unsupported keywords refused, no refs or schema execution.");
                });
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("Synthetic instance");
                if let Some(s) = &self.value {
                    let mut v: String = s.chars().take(50000).collect();
                    e::ScrollArea::vertical().show(ui, |ui| {
                        ui.add(
                            e::TextEdit::multiline(&mut v)
                                .desired_width(f32::INFINITY)
                                .desired_rows(25)
                                .interactive(false),
                        );
                    });
                    if s.chars().count() > 50000 {
                        ui.small("Preview limited; saved JSON full instance.");
                    }
                }
            });
        }
    }
    eframe::run_native(
        "JsonSchemaExampleMaker",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (text, msg) = match a.schema.as_ref().map(|p| common::read(p, 2 * 1024 * 1024)) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (EXAMPLE.into(), String::new()),
            };
            Ok(Box::new(App {
                text,
                value: None,
                msg,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
