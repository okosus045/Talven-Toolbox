use clap::Parser;
use markdownlinkgraph::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    folder: Option<PathBuf>,
    #[arg(long)]
    recursive: bool,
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
    if a.gui || a.folder.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let g = analyze(&a.folder.unwrap(), a.recursive, &|| false)?;
    if let Some(p) = a.output {
        save(&g, &p)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&g)?)
    } else {
        println!(
            "{} nodes, {} edges, {} unreadable, {} skipped, limited={}",
            g.nodes.len(),
            g.edges.len(),
            g.unreadable,
            g.skipped,
            g.limited
        );
        for e in g.edges.iter().filter(|e| e.kind == "missing-or-excluded") {
            println!("{}:{} → {} (missing/excluded)", e.source, e.line, e.target)
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    use std::sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    };
    struct App {
        folder: Option<PathBuf>,
        recursive: bool,
        filter: String,
        missing: bool,
        result: Option<Graph>,
        msg: String,
        job: Option<(mpsc::Receiver<Result<Graph>>, Arc<AtomicBool>)>,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some((rx, _)) = &self.job {
                match rx.try_recv() {
                    Ok(r) => {
                        match r {
                            Ok(g) => {
                                self.msg = format!(
                                    "{} documents • {} links • {} unreadable • {} skipped{}",
                                    g.nodes.len(),
                                    g.edges.len(),
                                    g.unreadable,
                                    g.skipped,
                                    if g.limited { " • limited" } else { "" }
                                );
                                self.result = Some(g)
                            }
                            Err(e) => self.msg = e.to_string(),
                        }
                        self.job = None
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        self.job = None;
                        self.msg = "Scan worker stopped".into()
                    }
                    _ => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
                }
            }
            e::TopBottomPanel::top("top").show(ctx, |ui| {
                ui.heading("MarkdownLinkGraph");
                ui.small("Offline documentation connections");
                ui.add_enabled_ui(self.job.is_none(), |ui| {
                    if ui.button("Select folder").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_folder() {
                            self.folder = Some(p);
                            self.result = None;
                        }
                    }
                    let changed = ui
                        .checkbox(&mut self.recursive, "Include subfolders")
                        .changed();
                    if changed {
                        self.result = None
                    }
                    if ui.button("Analyze selected folder").clicked() {
                        if let Some(p) = self.folder.clone() {
                            let r = self.recursive;
                            self.result = None;
                            let (tx, rx) = mpsc::channel();
                            let c = Arc::new(AtomicBool::new(false));
                            self.job = Some((rx, c.clone()));
                            self.msg = "Analyzing…".into();
                            std::thread::spawn(move || {
                                let _ = tx.send(analyze(&p, r, &|| c.load(Ordering::Relaxed)));
                            });
                        }
                    }
                });
                if let Some((_, c)) = &self.job {
                    if ui.button("Cancel").clicked() {
                        c.store(true, Ordering::Relaxed)
                    }
                }
                ui.label(&self.msg);
                ui.horizontal(|ui| {
                    ui.label("Filter documents/links");
                    ui.text_edit_singleline(&mut self.filter);
                    ui.checkbox(&mut self.missing, "Missing/excluded only");
                    if let Some(g) = &self.result {
                        if ui.button("Export JSON").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("graph.json")
                                .save_file()
                            {
                                self.msg = save(g, &p)
                                    .map(|_| "Saved new report".into())
                                    .unwrap_or_else(|e| e.to_string());
                            }
                        }
                    }
                });
            });
            e::SidePanel::left("nodes")
                .default_width(330.)
                .show(ctx, |ui| {
                    ui.heading("Documents");
                    if let Some(g) = &self.result {
                        e::ScrollArea::vertical().show(ui, |ui| {
                            let q = self.filter.to_lowercase();
                            for n in g
                                .nodes
                                .iter()
                                .filter(|n| n.file.to_lowercase().contains(&q))
                            {
                                if ui
                                    .button(format!("{}  ←{} →{}", n.file, n.incoming, n.outgoing))
                                    .clicked()
                                {
                                    self.filter = n.file.clone();
                                }
                            }
                        });
                    }
                });
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("Connections");if let Some(g)=&self.result{e::ScrollArea::vertical().show(ui,|ui|{let q=self.filter.to_lowercase();for edge in g.edges.iter().filter(|e|(!self.missing||e.kind=="missing-or-excluded")&&(e.source.to_lowercase().contains(&q)||e.target.to_lowercase().contains(&q))){ui.label(format!("{}:{}  →  {}  [{}]",edge.source,edge.line,edge.target,edge.kind));}});}ui.small("Simple inline Markdown links only; fragments and non-Markdown targets are not validated.");});
        }
    }
    eframe::run_native(
        "MarkdownLinkGraph",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                folder: a.folder,
                recursive: a.recursive,
                filter: String::new(),
                missing: false,
                result: None,
                msg: String::new(),
                job: None,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
