use clap::Parser;
use jsonenumcoverage::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    data: Option<PathBuf>,
    #[arg(long)]
    schema: Option<PathBuf>,
    #[arg(long)]
    include_enum_values: bool,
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
    if a.gui || a.data.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let r = cover(
        &parse(&common::read(
            &a.schema.ok_or("--schema required")?,
            8 * 1024 * 1024,
        )?)?,
        &parse(&common::read(&a.data.unwrap(), 8 * 1024 * 1024)?)?,
        a.include_enum_values,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} rows • {} matches • {} nonmatching scalars • {} nonscalars • used enum {} / {}",
            r.rows,
            r.matching_rows,
            r.nonmatching_scalar_rows,
            r.nonscalar_rows,
            r.used_enum_count,
            r.enum_count
        )
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        schema: Option<PathBuf>,
        data: Option<PathBuf>,
        include: bool,
        r: Option<Report>,
        msg: String,
        unused: bool,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("JsonEnumCoverage");
                ui.small("Local scalar enum occurrence evidence");
                for (label, p) in [
                    ("Select enum list/schema", &mut self.schema),
                    ("Select data JSON array", &mut self.data),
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
                    .checkbox(&mut self.include, "Include enum values (may be sensitive)")
                    .changed()
                {
                    self.r = None
                }
                if ui.button("Compare enum usage").clicked() {
                    self.r = None;
                    match (|| {
                        cover(
                            &parse(&common::read(
                                self.schema.as_ref().ok_or("Select enum")?,
                                8 * 1024 * 1024,
                            )?)?,
                            &parse(&common::read(
                                self.data.as_ref().ok_or("Select data")?,
                                8 * 1024 * 1024,
                            )?)?,
                            self.include,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} of {} enum members used • {} matching rows",
                                r.used_enum_count, r.enum_count, r.matching_rows
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "{} unused members • {} nonmatching scalars • {} nonscalar rows",
                        r.unused_enum_count, r.nonmatching_scalar_rows, r.nonscalar_rows
                    ));
                    ui.horizontal(|ui| {
                        ui.checkbox(&mut self.unused, "Unused only");
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("enum-usage.json")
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
                        for x in r.entries.iter().filter(|x| !self.unused || x.count == 0) {
                            ui.label(format!(
                                "Enum index {} • {} occurrences {}",
                                x.enum_index,
                                x.count,
                                x.value
                                    .as_ref()
                                    .map(ToString::to_string)
                                    .unwrap_or_default()
                            ));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "JsonEnumCoverage",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                schema: a.schema,
                data: a.data,
                include: a.include_enum_values,
                r: None,
                msg: String::new(),
                unused: false,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
