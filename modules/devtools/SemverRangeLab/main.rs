use clap::Parser;
use semverrangelab::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    requirement: Option<String>,
    #[arg(long)]
    candidate: Vec<String>,
    #[arg(long)]
    sample_from: Option<String>,
    #[arg(long, default_value_t = 10)]
    sample_count: usize,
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
    if a.gui || a.requirement.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let mut list = a.candidate;
    if let Some(s) = a.sample_from {
        list.extend(patch_samples(&s, a.sample_count)?)
    }
    let r = evaluate(&a.requirement.unwrap(), &list)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Canonical: {} • match {} • no match {} • invalid {}",
            r.canonical_requirement, r.matching, r.nonmatching, r.invalid
        );
        for c in r.samples {
            println!("{}: {:?}", c.version, c.matches)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        req: String,
        candidates: String,
        start: String,
        count: usize,
        r: Option<Report>,
        msg: String,
        only: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("SemverRangeLab");
                ui.small("Rust semver requirements • sample, not solver");
                ui.horizontal(|ui| {
                    ui.label("Requirement");
                    if ui.text_edit_singleline(&mut self.req).changed() {
                        self.r = None
                    }
                });
                ui.label("Candidate versions, one per line");
                if ui
                    .add(
                        e::TextEdit::multiline(&mut self.candidates)
                            .desired_rows(5)
                            .desired_width(f32::INFINITY)
                            .char_limit(512 * 1024),
                    )
                    .changed()
                {
                    self.r = None
                }
                ui.horizontal(|ui| {
                    ui.label("Patch samples from");
                    ui.text_edit_singleline(&mut self.start);
                    ui.add(e::DragValue::new(&mut self.count).range(1..=1000));
                    if ui.button("Append sample patches").clicked() {
                        match patch_samples(&self.start, self.count) {
                            Ok(v) => {
                                if self.candidates.lines().count() + v.len() <= 2000 {
                                    if !self.candidates.is_empty() {
                                        self.candidates.push('\n')
                                    }
                                    self.candidates.push_str(&v.join("\n"));
                                    self.r = None
                                } else {
                                    self.msg = "Candidate limit".into()
                                }
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                });
                if ui.button("Evaluate").clicked() {
                    self.r = None;
                    match evaluate(
                        &self.req,
                        &self
                            .candidates
                            .lines()
                            .map(str::to_owned)
                            .collect::<Vec<_>>(),
                    ) {
                        Ok(r) => {
                            self.msg = format!(
                                "{} match • {} no match • {} invalid",
                                r.matching, r.nonmatching, r.invalid
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "Canonical requirement: {}",
                        r.canonical_requirement
                    ));
                    ui.horizontal(|ui| {
                        ui.checkbox(&mut self.only, "Matching only");
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("range-samples.json")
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
                        for x in r
                            .samples
                            .iter()
                            .filter(|x| !self.only || x.matches == Some(true))
                        {
                            let (c, l) = match x.matches {
                                Some(true) => (e::Color32::LIGHT_GREEN, "match"),
                                Some(false) => (e::Color32::LIGHT_RED, "no match"),
                                None => (e::Color32::YELLOW, "invalid"),
                            };
                            ui.colored_label(c, format!("{} • {}", x.version, l));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "SemverRangeLab",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                req: a.requirement.unwrap_or_else(|| "^1.2".into()),
                candidates: a.candidate.join("\n"),
                start: a.sample_from.unwrap_or_else(|| "1.2.0".into()),
                count: a.sample_count,
                r: None,
                msg: String::new(),
                only: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
