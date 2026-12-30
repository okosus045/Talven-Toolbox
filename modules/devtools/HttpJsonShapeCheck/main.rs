use clap::Parser;
use httpjsonshapecheck::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    expect: Option<PathBuf>,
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
    let r = check(
        &parse(&common::read(&a.file.unwrap(), 8 * 1024 * 1024)?)?,
        &parse_expect(&common::read(
            &a.expect.ok_or("--expect required")?,
            1024 * 1024,
        )?)?,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "valid={} • matched {} • required missing {} • mismatch {} • optional missing {}",
            r.valid, r.matched, r.required_missing, r.mismatched, r.optional_missing
        );
        for c in r.checks {
            println!("{} • {}", c.pointer, c.status)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        text: String,
        expect: String,
        r: Option<ShapeReport>,
        msg: String,
        only: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("HttpJsonShapeCheck");
                ui.small("Offline pre-entered JSON • never sends HTTP");
                for (label, text, cap) in [
                    ("Captured/synthetic JSON", &mut self.text, 8 * 1024 * 1024),
                    ("Expected pointer/type array", &mut self.expect, 1024 * 1024),
                ] {
                    ui.horizontal(|ui| {
                        ui.label(label);
                        if ui.button("Select local file").clicked() {
                            if let Some(p) = rfd::FileDialog::new().pick_file() {
                                match common::read(&p, cap) {
                                    Ok(s) => {
                                        *text = s;
                                        self.r = None
                                    }
                                    Err(e) => self.msg = e.to_string(),
                                }
                            }
                        }
                    });
                    if ui
                        .add(
                            e::TextEdit::multiline(text)
                                .desired_rows(5)
                                .desired_width(f32::INFINITY)
                                .char_limit(cap as usize),
                        )
                        .changed()
                    {
                        self.r = None
                    }
                }
                if ui.button("Check field shapes").clicked() {
                    self.r = None;
                    match (|| check(&parse(&self.text)?, &parse_expect(&self.expect)?))() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} • {} matched • {} missing required • {} mismatched",
                                if r.valid { "Pass subset" } else { "Mismatch" },
                                r.matched,
                                r.required_missing,
                                r.mismatched
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.horizontal(|ui| {
                        ui.checkbox(&mut self.only, "Issues only");
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("shape-check.json")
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
                        for x in r.checks.iter().filter(|x| {
                            !self.only || !matches!(x.status, "match" | "optional-missing")
                        }) {
                            ui.label(format!(
                                "{:?}: expected {} • actual {:?} • {}",
                                x.pointer, x.expected, x.actual, x.status
                            ));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "HttpJsonShapeCheck",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let read = |p: Option<PathBuf>, cap, default: &str| {
                p.map(|p| common::read(&p, cap))
                    .transpose()
                    .map(|s| s.unwrap_or_else(|| default.into()))
            };
            let (text, expect, msg) = match (
                read(a.file, 8 * 1024 * 1024, r#"{"ok":true,"items":[]}"#),
                read(
                    a.expect,
                    1024 * 1024,
                    r#"[{"pointer":"/ok","type":"boolean"},{"pointer":"/items","type":"array"}]"#,
                ),
            ) {
                (Ok(t), Ok(e)) => (t, e, String::new()),
                (Err(e), _) | (_, Err(e)) => (String::new(), String::new(), e.to_string()),
            };
            Ok(Box::new(App {
                text,
                expect,
                r: None,
                msg,
                only: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
