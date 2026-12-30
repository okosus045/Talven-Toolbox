use clap::Parser;
use std::path::PathBuf;
use testreportcompare::*;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long)]
    include_tests: bool,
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
    if a.gui || (a.old.is_none() && a.new.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let x = parse(&common::read(
        &a.old.ok_or("Select old XML")?,
        8 * 1024 * 1024,
    )?)?;
    let y = parse(&common::read(
        &a.new.ok_or("Select new XML")?,
        8 * 1024 * 1024,
    )?)?;
    let r = compare(&x, &y, a.include_tests);
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Added {} Removed {} Changed {} Unchanged {} • pass->nonpass {} • nonpass->pass {}",
            r.added, r.removed, r.changed, r.unchanged, r.pass_to_nonpass, r.nonpass_to_pass
        );
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        old: Option<PathBuf>,
        new: Option<PathBuf>,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("TestReportCompare");
                ui.small("Local JUnit XML • status changes only");
                ui.separator();
                for (label, p) in [
                    ("Select old report", &mut self.old),
                    ("Select new report", &mut self.new),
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
                if ui
                    .checkbox(&mut self.details, "Include test identifiers in report")
                    .changed()
                {
                    self.r = None
                }
                if ui.button("Compare reports").clicked() {
                    self.r = None;
                    match (|| -> Result<Report> {
                        let x = parse(&common::read(
                            self.old.as_ref().ok_or("Select old report")?,
                            8 * 1024 * 1024,
                        )?)?;
                        let y = parse(&common::read(
                            self.new.as_ref().ok_or("Select new report")?,
                            8 * 1024 * 1024,
                        )?)?;
                        Ok(compare(&x, &y, self.details))
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} added • {} removed • {} changed • {} unchanged",
                                r.added, r.removed, r.changed, r.unchanged
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "Pass → nonpass {} • nonpass → pass {}",
                        r.pass_to_nonpass, r.nonpass_to_pass
                    ));
                    ui.horizontal(|ui| {
                        ui.label("Filter tests");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("test-changes.json")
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
                    if let Some(v) = &r.changes {
                        e::ScrollArea::vertical().show(ui, |ui| {
                            for x in v.iter().filter(|x| {
                                format!("{:?} {} {}", x.key.suite, x.key.classname, x.key.name)
                                    .to_lowercase()
                                    .contains(&self.filter.to_lowercase())
                            }) {
                                ui.label(format!(
                                    "{} / {} / {} • {:?} → {:?}",
                                    x.key.suite.join("/"),
                                    x.key.classname,
                                    x.key.name,
                                    x.old,
                                    x.new
                                ));
                            }
                        });
                    }
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "TestReportCompare",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                old: a.old,
                new: a.new,
                details: a.include_tests,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
