use clap::Parser;
use querystringworkbench::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    query: Option<String>,
    #[arg(long)]
    file: Option<PathBuf>,
    #[arg(long)]
    form: bool,
    #[arg(long)]
    show_pairs: bool,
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
    if a.gui || (a.query.is_none() && a.file.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    if a.query.is_some() && a.file.is_some() {
        return Err("Choose query or file, not both".into());
    }
    let q = match a.query {
        Some(s) => s,
        None => common::read(&a.file.unwrap(), 256 * 1024)?,
    };
    let v = parse(&q, a.form)?;
    let r = report(&v, a.show_pairs);
    if let Some(p) = a.output {
        common::write_new(&p, encode(&v, a.form)?.as_bytes())?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Pairs {} • keys {} • repeated keys {} • identical rows {}",
            r.pair_count, r.unique_key_count, r.duplicate_key_count, r.duplicate_pair_rows
        );
        if let Some(v) = r.pairs {
            for p in v {
                println!("{:?} = {:?}", p.key, p.value)
            }
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        raw: String,
        form: bool,
        pairs: Vec<Pair>,
        parsed: bool,
        encoded: Option<String>,
        msg: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("QueryStringWorkbench");
                ui.small("Offline query editor • never opens URLs");
                ui.horizontal(|ui| {
                    if ui.button("Select query text file").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            match common::read(&p, 256 * 1024) {
                                Ok(s) => {
                                    self.raw = s;
                                    self.parsed = false;
                                    self.pairs.clear();
                                    self.encoded = None
                                }
                                Err(e) => self.msg = e.to_string(),
                            }
                        }
                    }
                    if ui
                        .checkbox(&mut self.form, "Form mode (+ = space)")
                        .changed()
                    {
                        self.parsed = false;
                        self.pairs.clear();
                        self.encoded = None
                    }
                });
                if ui
                    .add(
                        e::TextEdit::multiline(&mut self.raw)
                            .desired_rows(3)
                            .desired_width(f32::INFINITY)
                            .char_limit(256 * 1024),
                    )
                    .changed()
                {
                    self.parsed = false;
                    self.pairs.clear();
                    self.encoded = None
                }
                if ui.button("Decode query").clicked() {
                    self.parsed = false;
                    self.pairs.clear();
                    self.encoded = None;
                    match parse(&self.raw, self.form) {
                        Ok(v) => {
                            self.msg = format!("{} pairs", v.len());
                            self.pairs = v;
                            self.parsed = true
                        }
                        Err(e) => self.msg = e.to_string(),
                    }
                }
                ui.label(&self.msg);
                if self.parsed {
                    let r = report(&self.pairs, false);
                    ui.label(format!(
                        "{} pairs • {} distinct keys • {} repeated keys",
                        r.pair_count, r.unique_key_count, r.duplicate_key_count
                    ));
                    let mut action = None;
                    let mut changed = false;
                    e::ScrollArea::vertical().max_height(280.).show(ui, |ui| {
                        for (i, p) in self.pairs.iter_mut().enumerate() {
                            ui.horizontal(|ui| {
                                ui.label(format!("#{}", i + 1));
                                changed |= ui.text_edit_singleline(&mut p.key).changed();
                                let mut has = p.value.is_some();
                                if ui.checkbox(&mut has, "=").changed() {
                                    p.value = if has { Some(String::new()) } else { None };
                                    changed = true
                                }
                                if let Some(v) = &mut p.value {
                                    changed |= ui.text_edit_singleline(v).changed()
                                }
                                if ui.small_button("↑").clicked() {
                                    action = Some((i, 1))
                                }
                                if ui.small_button("↓").clicked() {
                                    action = Some((i, 2))
                                }
                                if ui.small_button("Remove").clicked() {
                                    action = Some((i, 3))
                                }
                            });
                        }
                    });
                    if let Some((i, d)) = action {
                        if d == 1 && i > 0 {
                            self.pairs.swap(i, i - 1)
                        } else if d == 2 && i + 1 < self.pairs.len() {
                            self.pairs.swap(i, i + 1)
                        } else if d == 3 {
                            self.pairs.remove(i);
                        }
                        changed = true
                    }
                    if ui.button("Add pair").clicked() && self.pairs.len() < 2000 {
                        self.pairs.push(Pair {
                            key: String::new(),
                            value: Some(String::new()),
                        });
                        changed = true
                    }
                    if changed {
                        self.encoded = None
                    }
                    if ui.button("Encode edited pairs").clicked() {
                        self.encoded = None;
                        match encode(&self.pairs, self.form) {
                            Ok(e) => self.encoded = Some(e),
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                    if let Some(s) = &self.encoded {
                        let mut v = s.clone();
                        ui.add(
                            e::TextEdit::multiline(&mut v)
                                .desired_rows(3)
                                .interactive(false),
                        );
                        ui.horizontal(|ui| {
                            if ui.button("Copy encoded query").clicked() {
                                ctx.copy_text(s.clone())
                            }
                            if ui.button("Save NEW query text").clicked() {
                                if let Some(p) = rfd::FileDialog::new()
                                    .set_file_name("query.txt")
                                    .save_file()
                                {
                                    self.msg = common::write_new(&p, s.as_bytes())
                                        .map(|_| "Saved new query".into())
                                        .unwrap_or_else(|e| e.to_string());
                                }
                            }
                        });
                    }
                    ui.small("URLs/queries can contain secrets. Copy or save only when intended.");
                }
            });
        }
    }
    eframe::run_native(
        "QueryStringWorkbench",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (raw, msg) = if let Some(s) = a.query {
                (s, String::new())
            } else if let Some(p) = a.file {
                match common::read(&p, 256 * 1024) {
                    Ok(s) => (s, String::new()),
                    Err(e) => (String::new(), e.to_string()),
                }
            } else {
                (String::new(), String::new())
            };
            Ok(Box::new(App {
                raw,
                form: a.form,
                pairs: vec![],
                parsed: false,
                encoded: None,
                msg,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
