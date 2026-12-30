use clap::Parser;
use regexplaygroundsafe::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    pattern: Option<String>,
    #[arg(long)]
    ignore_case: bool,
    #[arg(long)]
    multiline: bool,
    #[arg(long, default_value_t = 2000)]
    limit: usize,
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
    let text = common::read(&a.file.unwrap(), 256 * 1024)?;
    let r = search(
        &a.pattern.ok_or("--pattern required")?,
        &text,
        a.ignore_case,
        a.multiline,
        a.limit,
        &|| false,
    )?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!("{} matches, complete={}", r.match_count, r.complete);
        for h in r.hits {
            println!("{}:{} [{}..{}]", h.line, h.column, h.start, h.end)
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
        text: String,
        pattern: String,
        icase: bool,
        multi: bool,
        limit: usize,
        r: Option<Report>,
        msg: String,
        job: Option<(mpsc::Receiver<Result<Report>>, Arc<AtomicBool>)>,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            if let Some((rx, _)) = &self.job {
                match rx.try_recv() {
                    Ok(r) => {
                        match r {
                            Ok(r) => {
                                self.msg = format!(
                                    "{} matches{}",
                                    r.match_count,
                                    if r.complete { "" } else { " (partial)" }
                                );
                                self.r = Some(r)
                            }
                            Err(err) => self.msg = err.to_string(),
                        }
                        self.job = None
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        self.job = None;
                        self.msg = "Worker stopped".into()
                    }
                    _ => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
                }
            }
            e::TopBottomPanel::top("options").show(ctx, |ui| {
                ui.heading("RegexPlaygroundSafe");
                ui.small("Local bounded Rust regex search");
                ui.add_enabled_ui(self.job.is_none(), |ui| {
                    if ui.button("Select UTF-8 sample").clicked() {
                        if let Some(p) = rfd::FileDialog::new().pick_file() {
                            match common::read(&p, 256 * 1024) {
                                Ok(s) => {
                                    self.text = s;
                                    self.r = None
                                }
                                Err(e) => self.msg = e.to_string(),
                            }
                        }
                    }
                    ui.horizontal(|ui| {
                        ui.label("Pattern");
                        if ui.text_edit_singleline(&mut self.pattern).changed() {
                            self.r = None
                        }
                        if ui.checkbox(&mut self.icase, "Ignore case").changed() {
                            self.r = None
                        }
                        if ui.checkbox(&mut self.multi, "Multiline anchors").changed() {
                            self.r = None
                        }
                        if ui
                            .add(
                                e::DragValue::new(&mut self.limit)
                                    .range(1..=2000)
                                    .prefix("Limit "),
                            )
                            .changed()
                        {
                            self.r = None
                        }
                    });
                    if ui.button("Search").clicked() {
                        self.r = None;
                        let (p, t, ic, m, l) = (
                            self.pattern.clone(),
                            self.text.clone(),
                            self.icase,
                            self.multi,
                            self.limit,
                        );
                        let (tx, rx) = mpsc::channel();
                        let c = Arc::new(AtomicBool::new(false));
                        self.job = Some((rx, c.clone()));
                        self.msg = "Searching…".into();
                        std::thread::spawn(move || {
                            let _ =
                                tx.send(search(&p, &t, ic, m, l, &|| c.load(Ordering::Relaxed)));
                        });
                    }
                    if let Some(r) = &self.r {
                        if ui.button("Export JSON spans").clicked() {
                            if let Some(p) = rfd::FileDialog::new()
                                .set_file_name("matches.json")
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
                    }
                });
                if let Some((_, c)) = &self.job {
                    if ui.button("Cancel").clicked() {
                        c.store(true, Ordering::Relaxed)
                    }
                }
                ui.label(&self.msg);
            });
            e::SidePanel::right("matches")
                .default_width(260.)
                .show(ctx, |ui| {
                    ui.heading("Match spans");
                    if let Some(r) = &self.r {
                        e::ScrollArea::vertical().show(ui, |ui| {
                            for h in &r.hits {
                                ui.label(format!(
                                    "{}:{}  {}..{}  groups {:?}",
                                    h.line, h.column, h.start, h.end, h.groups
                                ));
                            }
                        });
                    }
                });
            e::CentralPanel::default().show(ctx,|ui|{ui.label("Sample text (local)");ui.add_enabled_ui(self.job.is_none(),|ui|{if ui.add(e::TextEdit::multiline(&mut self.text).desired_rows(8).desired_width(f32::INFINITY).char_limit(256*1024)).changed(){self.r=None}});if let Some(r)=&self.r{ui.heading("Highlighted preview");let end=self.text.char_indices().nth(16000).map(|(i,_)|i).unwrap_or(self.text.len());let mut job=e::text::LayoutJob::default();let normal=e::TextFormat{font_id:e::FontId::monospace(13.),color:ui.visuals().text_color(),..Default::default()};let highlight=e::TextFormat{background:e::Color32::DARK_GREEN,color:e::Color32::WHITE,..normal.clone()};let mut at=0;for h in r.hits.iter().filter(|h|h.start<end){let(l,b)=(h.start,h.end.min(end));if l>=at{job.append(&self.text[at..l],0.,normal.clone());if l<b{job.append(&self.text[l..b],0.,highlight.clone())}at=b;}}if at<end{job.append(&self.text[at..end],0.,normal);}e::ScrollArea::vertical().show(ui,|ui|{ui.label(job);});if end<self.text.len(){ui.small("Preview limited to first 16,000 scalars; spans include full bounded sample.");}ui.small("Zero-width matches listed by span; no visible pixel to highlight.");}});
        }
    }
    eframe::run_native(
        "RegexPlaygroundSafe",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (text, msg) = match a.file.as_ref().map(|p| common::read(p, 256 * 1024)) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (String::new(), String::new()),
            };
            Ok(Box::new(App {
                text,
                pattern: a.pattern.unwrap_or_default(),
                icase: a.ignore_case,
                multi: a.multiline,
                limit: a.limit,
                r: None,
                msg,
                job: None,
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
