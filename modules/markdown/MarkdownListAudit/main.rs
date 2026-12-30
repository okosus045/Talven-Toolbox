use clap::Parser;
use markdownlistaudit::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value_t = 2)]
    indent: usize,
    #[arg(long, default_value = "any")]
    marker: String,
    #[arg(long)]
    sequence: bool,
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
    let r = audit(
        &common::read(&a.file.unwrap(), 4 * 1024 * 1024)?,
        a.indent,
        &a.marker,
        a.sequence,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} list items • {} unordered • {} ordered • {} style findings",
            r.list_items,
            r.unordered,
            r.ordered,
            r.issues.len()
        );
        for i in r.issues {
            println!("Line {}: {}", i.line, i.code)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        indent: usize,
        marker: String,
        sequence: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx, |ui| {
                ui.heading("MarkdownListAudit");
                ui.small("Local list style diagnostics");
                ui.horizontal(|ui| {
                    if ui.button("Select Markdown").clicked() {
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
                let old = (self.indent, self.marker.clone(), self.sequence);
                ui.horizontal(|ui| {
                    ui.add(
                        e::DragValue::new(&mut self.indent)
                            .range(1..=8)
                            .prefix("Indent step "),
                    );
                    e::ComboBox::from_label("Preferred bullet")
                        .selected_text(&self.marker)
                        .show_ui(ui, |ui| {
                            for n in ["any", "-", "+", "*"] {
                                ui.selectable_value(&mut self.marker, n.into(), n);
                            }
                        });
                    ui.checkbox(&mut self.sequence, "Check ordered increments");
                });
                if old != (self.indent, self.marker.clone(), self.sequence) {
                    self.r = None
                }
                if ui.button("Audit list style").clicked() {
                    self.r = None;
                    match (|| {
                        audit(
                            &common::read(
                                self.path.as_ref().ok_or("Select file")?,
                                4 * 1024 * 1024,
                            )?,
                            self.indent,
                            &self.marker,
                            self.sequence,
                        )
                    })() {
                        Ok(r) => {
                            self.msg = format!(
                                "{} items • {} ordered • {} style findings",
                                r.list_items,
                                r.ordered,
                                r.issues.len()
                            );
                            self.r = Some(r)
                        }
                        Err(err) => self.msg = err.to_string(),
                    }
                }
                ui.label(&self.msg);
                if let Some(r) = &self.r {
                    ui.label(format!(
                        "Markers: {:?} • max indent {}",
                        r.marker_counts, r.max_indent
                    ));
                    ui.horizontal(|ui| {
                        ui.label("Filter issues");
                        ui.text_edit_singleline(&mut self.filter);
                        if ui.button("Export JSON report").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("list-audit.json")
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
                        for i in r
                            .issues
                            .iter()
                            .filter(|i| i.code.contains(&self.filter.to_lowercase()))
                        {
                            ui.label(format!("Line {} • {}", i.line, i.code));
                        }
                    });
                    ui.small(r.note);
                }
            });
        }
    }
    eframe::run_native(
        "MarkdownListAudit",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                indent: a.indent,
                marker: a.marker,
                sequence: a.sequence,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
