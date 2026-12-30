use changelogdiff::*;
use clap::Parser;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    old: Option<String>,
    #[arg(long)]
    new: Option<String>,
    #[arg(long)]
    list: bool,
    #[arg(long)]
    include_entries: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    json: bool,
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
    let v = parse(&common::read(&a.file.unwrap(), 4 * 1024 * 1024)?)?;
    if a.list {
        for r in v {
            println!("{} ({} entries)", r.heading, r.entries.len())
        }
        return Ok(());
    }
    let r = compare(
        &v,
        &a.old.ok_or("--old required")?,
        &a.new.ok_or("--new required")?,
        a.include_entries,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Added {} Removed {} Unchanged {}",
            r.added_count, r.removed_count, r.unchanged_count
        );
        for x in r.added {
            println!("+ {x}")
        }
        for x in r.removed {
            println!("- {x}")
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        versions: Vec<Version>,
        old: String,
        new: String,
        detail: bool,
        r: Option<Diff>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("ChangelogDiff");
                ui.small("Local release comparison • exact unique bullet entries");
                ui.horizontal(|ui| {
                    if ui.button("Select Markdown changelog").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            self.path = Some(p);
                            self.versions.clear();
                            self.r = None
                        }
                    }
                    if ui.button("Load versions").clicked() {
                        match self
                            .path
                            .as_ref()
                            .ok_or_else(|| "Select file".into())
                            .and_then(|p| common::read(p, 4 * 1024 * 1024))
                            .and_then(|s| parse(&s))
                        {
                            Ok(v) => {
                                self.msg = format!("{} versions", v.len());
                                self.new = v[0].heading.clone();
                                self.old = v.get(1).map(|v| v.heading.clone()).unwrap_or_default();
                                self.versions = v;
                                self.r = None
                            }
                            Err(err) => self.msg = err.to_string(),
                        }
                    }
                });
                let prev = (self.old.clone(), self.new.clone(), self.detail);
                ui.horizontal(|ui| {
                    for (label, x) in [("Old", &mut self.old), ("New", &mut self.new)] {
                        e::ComboBox::from_label(label)
                            .selected_text(x.as_str())
                            .show_ui(ui, |ui| {
                                for v in &self.versions {
                                    ui.selectable_value(x, v.heading.clone(), &v.heading);
                                }
                            });
                    }
                    ui.checkbox(
                        &mut self.detail,
                        "Include entry text (report may reveal data)",
                    );
                });
                if prev != (self.old.clone(), self.new.clone(), self.detail) {
                    self.r = None
                }
                if ui.button("Compare").clicked() {
                    match compare(&self.versions, &self.old, &self.new, self.detail) {
                        Ok(r) => {
                            self.msg = format!(
                                "+{} added • −{} removed • {} unchanged",
                                r.added_count, r.removed_count, r.unchanged_count
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.horizontal(|ui| {
                        ui.label("Filter entries");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("changelog-diff.json")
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
                    ui.columns(2, |cols| {
                        for (i, entries) in [&r.added, &r.removed].into_iter().enumerate() {
                            cols[i].heading(if i == 0 { "Added" } else { "Removed" });
                            e::ScrollArea::vertical()
                                .id_salt(i)
                                .show(&mut cols[i], |ui| {
                                    for x in entries.iter().filter(|x| {
                                        x.to_lowercase().contains(&self.filter.to_lowercase())
                                    }) {
                                        ui.label(x);
                                    }
                                });
                        }
                    });
                }
            });
        }
    }
    eframe::run_native(
        "ChangelogDiff",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                versions: vec![],
                old: a.old.unwrap_or_default(),
                new: a.new.unwrap_or_default(),
                detail: a.include_entries,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
