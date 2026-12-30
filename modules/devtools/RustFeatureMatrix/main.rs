use clap::Parser;
use rustfeaturematrix::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    feature: Option<String>,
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
    let g = parse(&common::read(&a.file.unwrap(), 2 * 1024 * 1024)?)?;
    let close = a.feature.as_ref().map(|f| closure(&g, f)).transpose()?;
    let j = serde_json::json!({"graph":g,"local_closure":close});
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&j)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&j)?)
    } else {
        println!(
            "{} explicit features • {} edges • {} cycle examples",
            j["graph"]["features"].as_array().unwrap().len(),
            j["graph"]["edges"].as_array().unwrap().len(),
            j["graph"]["cycles"].as_array().unwrap().len()
        );
        if let Some(c) = close {
            println!("Local closure: {}", c.join(", "));
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        text: String,
        g: Option<Graph>,
        feature: String,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("RustFeatureMatrix");
                ui.small("Local Cargo feature graph • no Cargo execution");
                ui.horizontal(|ui| {
                    if ui.button("Select Cargo.toml").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            match common::read(&p, 2 * 1024 * 1024) {
                                Ok(s) => {
                                    self.text = s;
                                    self.g = None
                                }
                                Err(e) => self.msg = e.to_string(),
                            }
                        }
                    }
                    if ui.button("Parse features").clicked() {
                        self.g = None;
                        match parse(&self.text) {
                            Ok(g) => {
                                self.msg = format!(
                                    "{} explicit features • {} edges • {} cycle examples",
                                    g.features.len(),
                                    g.edges.len(),
                                    g.cycles.len()
                                );
                                self.g = Some(g)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                });
                if ui
                    .add(
                        e::TextEdit::multiline(&mut self.text)
                            .desired_rows(6)
                            .desired_width(f32::INFINITY)
                            .char_limit(2 * 1024 * 1024),
                    )
                    .changed()
                {
                    self.g = None
                }
                ui.label(&self.msg);
                if let Some(g) = &self.g {
                    ui.label(format!(
                        "{} implicit optional features • {} unresolved plain references",
                        g.implicit_optional_features.len(),
                        g.unresolved_plain_edges
                    ));
                    for c in g.cycles.iter().take(10) {
                        ui.colored_label(
                            e::Color32::LIGHT_RED,
                            format!("Cycle: {}", c.join(" → ")),
                        );
                    }
                    ui.horizontal(|ui| {
                        e::ComboBox::from_label("Local closure")
                            .selected_text(&self.feature)
                            .show_ui(ui, |ui| {
                                for f in
                                    g.features.iter().chain(g.implicit_optional_features.iter())
                                {
                                    ui.selectable_value(&mut self.feature, f.clone(), f);
                                }
                            });
                        ui.label("Filter edges");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("features.json")
                                .save_file()
                            {
                                let close = closure(g, &self.feature).ok();
                                self.msg = serde_json::to_vec_pretty(
                                    &serde_json::json!({"graph":g,"local_closure":close}),
                                )
                                .map_err(|e| e.into())
                                .and_then(|b| common::write_new(&p, &b))
                                .map(|_| "Saved new report".into())
                                .unwrap_or_else(
                                    |e: Box<dyn std::error::Error + Send + Sync>| e.to_string(),
                                );
                            }
                        }
                    });
                    if let Ok(c) = closure(g, &self.feature) {
                        ui.label(format!("Local closure: {}", c.join(", ")));
                    }
                    e::ScrollArea::vertical().show(ui, |ui| {
                        for x in g.edges.iter().filter(|x| {
                            format!("{} {}", x.from, x.target)
                                .to_lowercase()
                                .contains(&self.filter.to_lowercase())
                        }) {
                            ui.label(format!("{} → {} [{}]", x.from, x.target, x.kind));
                        }
                    });
                    ui.small(g.note);
                }
            });
        }
    }
    eframe::run_native(
        "RustFeatureMatrix",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (text, msg) = match a.file.as_ref().map(|p| common::read(p, 2 * 1024 * 1024)) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (String::new(), String::new()),
            };
            Ok(Box::new(App {
                text,
                g: None,
                feature: a.feature.unwrap_or_default(),
                msg,
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
