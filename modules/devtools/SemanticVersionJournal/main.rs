use clap::Parser;
use semanticversionjournal::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    current: Option<String>,
    #[arg(long)]
    change: Vec<String>,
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
    let c = a
        .change
        .iter()
        .map(|x| parse_change(x))
        .collect::<Result<Vec<_>>>()?;
    if a.gui || a.current.is_none() {
        #[cfg(feature = "gui")]
        return gui(a, c);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let p = propose(&a.current.unwrap(), &c)?;
    if let Some(o) = a.output {
        common::write_new(&o, markdown(&p, &c)?.as_bytes())?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&p)?)
    } else {
        println!("{} → {} ({})", p.current, p.proposed, p.bump);
        println!("{}", p.note)
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args, changes: Vec<Change>) -> Result<()> {
    use eframe::egui as e;
    struct App {
        current: String,
        changes: Vec<Change>,
        p: Option<Proposal>,
        msg: String,
        preview: Option<String>,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::SidePanel::left("journal")
                .default_width(430.)
                .show(ctx, |ui| {
                    ui.heading("SemanticVersionJournal");
                    ui.small("Manual release planning");
                    ui.horizontal(|ui| {
                        ui.label("Current stable version");
                        if ui.text_edit_singleline(&mut self.current).changed() {
                            self.p = None;
                            self.preview = None
                        }
                    });
                    let mut remove = None;
                    let mut changed = false;
                    e::ScrollArea::vertical().max_height(380.).show(ui, |ui| {
                        for (i, c) in self.changes.iter_mut().enumerate() {
                            ui.horizontal(|ui| {
                                let old = c.category.clone();
                                e::ComboBox::from_id_salt(i)
                                    .selected_text(&c.category)
                                    .show_ui(ui, |ui| {
                                        for n in CATEGORIES {
                                            ui.selectable_value(&mut c.category, n.into(), n);
                                        }
                                    });
                                changed |= old != c.category;
                                changed |= ui.text_edit_singleline(&mut c.description).changed();
                                if ui.small_button("Remove").clicked() {
                                    remove = Some(i)
                                }
                            });
                        }
                    });
                    if let Some(i) = remove {
                        self.changes.remove(i);
                        changed = true
                    }
                    if ui.button("Add change").clicked() && self.changes.len() < 1000 {
                        self.changes.push(Change {
                            category: "fix".into(),
                            description: String::new(),
                        });
                        changed = true
                    }
                    if changed {
                        self.p = None;
                        self.preview = None
                    }
                    if ui.button("Propose version").clicked() {
                        self.p = None;
                        self.preview = None;
                        match propose(&self.current, &self.changes) {
                            Ok(p) => {
                                self.msg = format!("{} → {} ({})", p.current, p.proposed, p.bump);
                                match markdown(&p, &self.changes) {
                                    Ok(s) => self.preview = Some(s),
                                    Err(e) => self.msg = e.to_string(),
                                }
                                self.p = Some(p)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                    }
                    ui.label(&self.msg);
                    if let Some(s) = &self.preview {
                        if ui.button("Save NEW changelog Markdown").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("release-notes.md")
                                .save_file()
                            {
                                self.msg = common::write_new(&p, s.as_bytes())
                                    .map(|_| "Saved new release notes".into())
                                    .unwrap_or_else(|e| e.to_string());
                            }
                        }
                    }
                    if let Some(p) = &self.p {
                        ui.small(p.note);
                    }
                });
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("Proposed release notes");
                if let Some(s) = &self.preview {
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
                        ui.small("Preview limited; saved file contains full notes.");
                    }
                }
            });
        }
    }
    eframe::run_native(
        "SemanticVersionJournal",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                current: a.current.unwrap_or_else(|| "0.1.0".into()),
                changes,
                p: None,
                msg: String::new(),
                preview: None,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
