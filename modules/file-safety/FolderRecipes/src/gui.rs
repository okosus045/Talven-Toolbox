use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    thread,
    time::Duration,
};
enum Event {
    Progress(usize),
    Done(Result<folderrecipes::Report, String>),
}
struct App {
    folder: String,
    rules: String,
    recursive: bool,
    out: String,
    filter: String,
    query: String,
    status: String,
    result: Option<folderrecipes::Report>,
    worker: Option<mpsc::Receiver<Event>>,
    cancel: Arc<AtomicBool>,
}
pub fn run(root: Option<PathBuf>) -> eframe::Result {
    eframe::run_native(
        "FolderRecipes",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1080., 760.]),
            ..Default::default()
        },
        Box::new(move |_| {
            Ok(Box::new(App {
                folder: root
                    .map(|p| p.to_string_lossy().into_owned())
                    .unwrap_or_default(),
                rules: "glob|*|{category}".into(),
                recursive: false,
                out: String::new(),
                filter: "all".into(),
                query: String::new(),
                status: "Ready".into(),
                result: None,
                worker: None,
                cancel: Arc::new(AtomicBool::new(false)),
            }))
        }),
    )
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        let mut done = None;
        if let Some(rx) = &self.worker {
            while let Ok(ev) = rx.try_recv() {
                match ev {
                    Event::Progress(n) => self.status = format!("{n} entries inspected"),
                    Event::Done(r) => done = Some(r),
                }
            }
            ctx.request_repaint_after(Duration::from_millis(100));
        }
        if let Some(r) = done {
            self.worker = None;
            match r {
                Ok(r) => {
                    self.status = format!(
                        "{:?} • {} entries{}",
                        r.counts,
                        r.observed_entries,
                        if r.inventory_complete {
                            ""
                        } else {
                            " • INCOMPLETE"
                        }
                    );
                    self.result = Some(r)
                }
                Err(e) => self.status = e,
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{
   ui.heading("FolderRecipes");ui.label("PREVIEW ONLY / LOCAL ORGANIZATION RULES / NEVER MOVES FILES");ui.separator();
   ui.add_enabled_ui(self.worker.is_none(),|ui|{
    ui.horizontal(|ui|{ui.label("Folder path");ui.add(egui::TextEdit::singleline(&mut self.folder).desired_width(620.))});
    ui.horizontal(|ui|{ui.label("Presets");if ui.button("Type").clicked(){self.rules="glob|*|{category}".into()}if ui.button("Date").clicked(){self.rules="glob|*|By date/{year}/{month}".into()}if ui.button("Extension").clicked(){self.rules="glob|*|By extension/{extension}".into()}ui.checkbox(&mut self.recursive,"Include nested source files");});
    ui.label("Ordered rules: kind | pattern | relative destination");
    ui.add(egui::TextEdit::multiline(&mut self.rules).desired_rows(5).desired_width(f32::INFINITY));
    if ui.button("Preview").clicked(){match folderrecipes::parse_rules(&self.rules){Ok(rules)=>{
     let root=PathBuf::from(&self.folder);let recursive=self.recursive;self.result=None;self.status="Scanning…".into();let(tx,rx)=mpsc::channel();self.worker=Some(rx);self.cancel=Arc::new(AtomicBool::new(false));let c=self.cancel.clone();thread::spawn(move||{let r=folderrecipes::plan(&root,&rules,recursive,50000,32,&c,|n|{let _=tx.send(Event::Progress(n));});let _=tx.send(Event::Done(r));});
    },Err(e)=>self.status=e}}
   });
   ui.horizontal(|ui|{if ui.add_enabled(self.worker.is_some(),egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into();}ui.label(&self.status);});
   ui.horizontal(|ui|{egui::ComboBox::from_label("Status").selected_text(&self.filter).show_ui(ui,|ui|{for v in ["all","proposed","conflict","unknown","already-in-place","unmatched"]{ui.selectable_value(&mut self.filter,v.into(),v);}});ui.label("Search");ui.text_edit_singleline(&mut self.query);ui.label("New report");ui.text_edit_singleline(&mut self.out);if ui.add_enabled(self.result.is_some()&&!self.out.is_empty(),egui::Button::new("Export")).clicked(){self.status=folderrecipes::save(&PathBuf::from(&self.out),self.result.as_ref().unwrap()).map(|_|"Saved new preview".into()).unwrap_or_else(|e|e);}});
   ui.separator();if let Some(r)=&self.result{let q=self.query.to_lowercase();let rows=r.proposals.iter().filter(|x|(self.filter=="all"||x.status==self.filter)&&(q.is_empty()||x.source.to_lowercase().contains(&q)||x.destination.as_ref().is_some_and(|d|d.to_lowercase().contains(&q)))).take(500).collect::<Vec<_>>();egui::ScrollArea::both().show_rows(ui,46.,rows.len(),|ui,range|{for i in range{let x=rows[i];ui.horizontal(|ui|{ui.strong(&x.status);ui.monospace(&x.source);ui.label("→");ui.monospace(x.destination.as_deref().unwrap_or("—"));});ui.label(x.reasons.join("; "));}});ui.label(format!("{} issues, showing up to 500 matches",r.issue_count));}
   ui.separator();ui.label("No Apply button. Apparent destinations are not reservations; no file content read.");
  });
    }
}
