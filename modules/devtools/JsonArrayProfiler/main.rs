use clap::Parser;
use jsonarrayprofiler::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    include_fields: bool,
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
    let r = profile(
        &parse(&common::read(&a.file.unwrap(), 8 * 1024 * 1024)?)?,
        a.include_fields,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!("{} rows • {} object rows • {} distinct fields • {} mixed types • {} missing field occurrences",r.rows,r.object_rows,r.distinct_fields,r.mixed_type_fields,r.total_missing_field_occurrences);
        println!("{:?}", r.element_types);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("JsonArrayProfiler");
                ui.small("Local shallow schema statistics • no raw values");
                ui.horizontal(|ui| {
                    if ui.button("Select JSON array file").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            self.path = Some(p);
                            self.r = None
                        }
                    }
                    ui.label(
                        self.path
                            .as_ref()
                            .and_then(|p| p.file_name())
                            .map(|s| s.to_string_lossy())
                            .unwrap_or_default(),
                    );
                });
                if ui
                    .checkbox(
                        &mut self.details,
                        "Include object field names and type counts",
                    )
                    .changed()
                {
                    self.r = None
                }
                if ui.button("Profile array").clicked() {
                    self.r = None;
                    match (|| {
                        profile(
                            &parse(&common::read(
                                self.path.as_ref().ok_or("Select JSON")?,
                                8 * 1024 * 1024,
                            )?)?,
                            self.details,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} rows • {} objects • {} fields • {} mixed-type fields",
                                r.rows, r.object_rows, r.distinct_fields, r.mixed_type_fields
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "{} missing field occurrences • {} fields not present in every object",
                        r.total_missing_field_occurrences, r.fields_missing_in_some_objects
                    ));
                    ui.horizontal(|ui| {
                        for (k, v) in &r.element_types {
                            ui.label(format!("{k}: {v}"));
                        }
                    });
                    ui.horizontal(|ui| {
                        ui.label("Filter fields");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("array-profile.json")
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
                    if let Some(v) = &r.fields {
                        e::ScrollArea::vertical().show(ui, |ui| {
                            for f in v.iter().filter(|f| {
                                f.name.to_lowercase().contains(&self.filter.to_lowercase())
                            }) {
                                ui.label(format!(
                                    "{} • present {} • missing {} • {:?}",
                                    f.name, f.present_in_objects, f.missing_in_objects, f.types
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
        "JsonArrayProfiler",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                details: a.include_fields,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
