use clap::Parser;
use envvartemplatecheck::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    template: Option<PathBuf>,
    actual: Option<PathBuf>,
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
    if a.gui || (a.template.is_none() && a.actual.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let r = compare(
        parse(&common::read(
            &a.template.ok_or("Select template")?,
            2 * 1024 * 1024,
        )?)?,
        parse(&common::read(
            &a.actual.ok_or("Select actual .env")?,
            2 * 1024 * 1024,
        )?)?,
    );
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Template {} keys • actual {} • complete={}",
            r.template_keys, r.actual_keys, r.complete
        );
        for (k, v) in [("Missing", r.missing), ("Extra", r.extra)] {
            for n in v {
                println!("{k}: {n}")
            }
        }
        println!(
            "Duplicate template/actual {} / {} • malformed lines {}/{}",
            r.template_duplicates.len(),
            r.actual_duplicates.len(),
            r.template_malformed_lines.len(),
            r.actual_malformed_lines.len()
        );
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        template: Option<PathBuf>,
        actual: Option<PathBuf>,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("EnvVarTemplateCheck");
                ui.small("Names only • values never displayed or exported");
                ui.separator();
                for (label, p) in [
                    ("Select .env template", &mut self.template),
                    ("Select actual .env", &mut self.actual),
                ] {
                    ui.horizontal(|ui| {
                        if ui.button(label).clicked() {
                            if let Some(x) = rfd::FileDialog::new().pick_file() {
                                *p = Some(x);
                                self.r = None
                            }
                        }
                        ui.label(
                            p.as_ref()
                                .and_then(|p| p.file_name())
                                .map(|s| s.to_string_lossy())
                                .unwrap_or_default(),
                        );
                    });
                }
                if ui.button("Compare key names").clicked() {
                    self.r = None;
                    match (|| -> Result<Report> {
                        Ok(compare(
                            parse(&common::read(
                                self.template.as_ref().ok_or("Select template")?,
                                2 * 1024 * 1024,
                            )?)?,
                            parse(&common::read(
                                self.actual.as_ref().ok_or("Select .env")?,
                                2 * 1024 * 1024,
                            )?)?,
                        ))
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} expected • {} actual • complete={}",
                                r.template_keys, r.actual_keys, r.complete
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "{} missing • {} extra • duplicate template/actual {} / {}",
                        r.missing.len(),
                        r.extra.len(),
                        r.template_duplicates.len(),
                        r.actual_duplicates.len()
                    ));
                    ui.horizontal(|ui| {
                        ui.label("Filter names");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export key-name JSON").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("env-check.json")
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
                        let q = self.filter.to_ascii_lowercase();
                        for (label, v) in [("Missing", &r.missing), ("Extra", &r.extra)] {
                            ui.heading(label);
                            for k in v.iter().filter(|k| k.to_ascii_lowercase().contains(&q)) {
                                ui.label(k);
                            }
                        }
                        for (label, m) in [
                            ("Template duplicate", &r.template_duplicates),
                            ("Actual duplicate", &r.actual_duplicates),
                        ] {
                            ui.heading(label);
                            for (k, l) in m
                                .iter()
                                .filter(|(k, _)| k.to_ascii_lowercase().contains(&q))
                            {
                                ui.label(format!("{k} lines {l:?}"));
                            }
                        }
                        ui.label(format!(
                            "Malformed template lines: {:?}",
                            r.template_malformed_lines
                        ));
                        ui.label(format!(
                            "Malformed actual lines: {:?}",
                            r.actual_malformed_lines
                        ));
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "EnvVarTemplateCheck",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                template: a.template,
                actual: a.actual,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
