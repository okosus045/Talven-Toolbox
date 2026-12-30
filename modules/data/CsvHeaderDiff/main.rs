use clap::Parser;
use csvheaderdiff::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long, default_value = "comma")]
    old_delimiter: String,
    #[arg(long, default_value = "comma")]
    new_delimiter: String,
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
    let x = read_header(&a.old.ok_or("Select old list")?, &a.old_delimiter)?;
    let y = read_header(&a.new.ok_or("Select new list")?, &a.new_delimiter)?;
    let r = compare(&x, &y);
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!("{} → {} columns • {} added header names • {} removed • common unique relative order changed={}",r.old_columns,r.new_columns,r.added_occurrences.len(),r.removed_occurrences.len(),r.common_unique_order_changed)
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        old: Option<PathBuf>,
        new: Option<PathBuf>,
        od: String,
        nd: String,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("CsvHeaderDiff");
                ui.small("Compare first logical header records only");
                for (label, p, d) in [
                    ("Old", &mut self.old, &mut self.od),
                    ("New", &mut self.new, &mut self.nd),
                ] {
                    ui.horizontal(|ui| {
                        if ui.button(format!("Select {label}")).clicked() {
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
                        let old = d.clone();
                        e::ComboBox::from_id_salt(label)
                            .selected_text(d.as_str())
                            .show_ui(ui, |ui| {
                                for n in ["comma", "tab", "semicolon", "pipe"] {
                                    ui.selectable_value(d, n.into(), n);
                                }
                            });
                        if *d != old {
                            self.r = None
                        }
                    });
                }
                if ui.button("Compare headers").clicked() {
                    self.r = None;
                    match (|| -> Result<Report> {
                        Ok(compare(
                            &read_header(self.old.as_ref().ok_or("Select old")?, &self.od)?,
                            &read_header(self.new.as_ref().ok_or("Select new")?, &self.nd)?,
                        ))
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} → {} columns • common unique order changed={}",
                                r.old_columns, r.new_columns, r.common_unique_order_changed
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "{} / {} blank headers old/new",
                        r.old_blank, r.new_blank
                    ));
                    ui.horizontal(|ui| {
                        ui.label("Filter headers");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("header-diff.json")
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
                        let f = self.filter.to_lowercase();
                        for (label, map) in [
                            ("Added occurrences", &r.added_occurrences),
                            ("Removed occurrences", &r.removed_occurrences),
                        ] {
                            ui.heading(label);
                            for (k, v) in map.iter().filter(|(k, _)| k.to_lowercase().contains(&f))
                            {
                                ui.label(format!("{k:?}: {v}"));
                            }
                        }
                        for (label, map) in [
                            ("Old duplicates", &r.old_duplicates),
                            ("New duplicates", &r.new_duplicates),
                        ] {
                            ui.heading(label);
                            for (k, v) in map.iter().filter(|(k, _)| k.to_lowercase().contains(&f))
                            {
                                ui.label(format!("{k:?}: {v:?}"));
                            }
                        }
                        ui.heading("Common unique position changes");
                        for x in r
                            .common_unique_position_changes
                            .iter()
                            .filter(|x| x.header.to_lowercase().contains(&f))
                        {
                            ui.label(format!(
                                "{} • {} → {}",
                                x.header, x.old_position, x.new_position
                            ));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "CsvHeaderDiff",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                old: a.old,
                new: a.new,
                od: a.old_delimiter,
                nd: a.new_delimiter,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
