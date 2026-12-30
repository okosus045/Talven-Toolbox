use clap::Parser;
use configplaceholderaudit::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    template: Option<PathBuf>,
    keys: Option<PathBuf>,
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
    if a.gui || (a.template.is_none() && a.keys.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let k = parse_names(&common::read(
        &a.keys.ok_or("Select key-only list")?,
        1024 * 1024,
    )?)?;
    let r = audit(
        &common::read(&a.template.ok_or("Select template")?, 4 * 1024 * 1024)?,
        &k,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} placeholders • {} occurrences • {} missing • {} unused",
            r.distinct_placeholders,
            r.placeholder_occurrences,
            r.missing.len(),
            r.unused.len()
        );
        for k in r.missing {
            println!("Missing {k}")
        }
        for k in r.unused {
            println!("Unused {k}")
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        template: Option<PathBuf>,
        keys: String,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("ConfigPlaceholderAudit");
                ui.small("Local template/key-name comparison • never reads environment");
                ui.horizontal(|ui| {
                    if ui.button("Select template").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            self.template = Some(p);
                            self.r = None
                        }
                    }
                    ui.label(
                        self.template
                            .as_ref()
                            .and_then(|p| p.file_name())
                            .map(|s| s.to_string_lossy())
                            .unwrap_or_default(),
                    );
                });
                if ui.button("Select key-only list").clicked() {
                    if let Some(p) = rfd::FileDialog::new().pick_file() {
                        match common::read(&p, 1024 * 1024).and_then(|s| {
                            parse_names(&s)?;
                            Ok(s)
                        }) {
                            Ok(s) => {
                                self.keys = s;
                                self.r = None
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                }
                ui.label("Provided key names only, one per line (no KEY=value)");
                if ui
                    .add(
                        e::TextEdit::multiline(&mut self.keys)
                            .desired_rows(5)
                            .desired_width(f32::INFINITY)
                            .char_limit(1024 * 1024),
                    )
                    .changed()
                {
                    self.r = None
                }
                if ui.button("Audit placeholders").clicked() {
                    self.r = None;
                    match (|| {
                        audit(
                            &common::read(
                                self.template.as_ref().ok_or("Select template")?,
                                4 * 1024 * 1024,
                            )?,
                            &parse_names(&self.keys)?,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} placeholders • {} missing • {} unused • {} repeated keys",
                                r.distinct_placeholders,
                                r.missing.len(),
                                r.unused.len(),
                                r.repeated.len()
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "Malformed token lines: {:?} • duplicate supplied lines {}",
                        r.malformed_lines, r.key_duplicate_lines
                    ));
                    ui.horizontal(|ui| {
                        ui.label("Filter names");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("placeholder-audit.json")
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
                        for (label, v) in [("Missing", &r.missing), ("Unused", &r.unused)] {
                            ui.heading(label);
                            for k in v.iter().filter(|k| {
                                k.to_ascii_lowercase()
                                    .contains(&self.filter.to_ascii_lowercase())
                            }) {
                                ui.label(k);
                            }
                        }
                        ui.heading("Repeated");
                        for (k, n) in r.repeated.iter().filter(|(k, _)| {
                            k.to_ascii_lowercase()
                                .contains(&self.filter.to_ascii_lowercase())
                        }) {
                            ui.label(format!("{k}: {n}"));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "ConfigPlaceholderAudit",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (keys, msg) = match a.keys.as_ref().map(|p| {
                common::read(p, 1024 * 1024).and_then(|s| {
                    parse_names(&s)?;
                    Ok(s)
                })
            }) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (String::new(), String::new()),
            };
            Ok(Box::new(App {
                template: a.template,
                keys,
                r: None,
                msg,
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
