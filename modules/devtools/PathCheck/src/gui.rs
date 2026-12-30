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
    Done(Result<pathcheck::Report, String>),
}
struct App {
    root: String,
    prefix: String,
    max_entries: String,
    max_depth: String,
    filter: String,
    out: String,
    status: String,
    result: Option<pathcheck::Report>,
    worker: Option<mpsc::Receiver<Event>>,
    cancel: Arc<AtomicBool>,
}
pub fn run(root: Option<PathBuf>) -> eframe::Result {
    eframe::run_native(
        "PathCheck",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1040., 740.]),
            ..Default::default()
        },
        Box::new(move |_| {
            Ok(Box::new(App {
                root: root
                    .map(|p| p.to_string_lossy().into_owned())
                    .unwrap_or_default(),
                prefix: "12".into(),
                max_entries: "100000".into(),
                max_depth: "64".into(),
                filter: String::new(),
                out: String::new(),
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
                    Event::Progress(n) => self.status = format!("{n} entries scanned"),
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
                        "{} entries • {} findings • {} collisions • {} excluded{}",
                        r.entries,
                        r.findings.len(),
                        r.collisions,
                        r.excluded,
                        if r.cancelled || r.truncated {
                            " • INCOMPLETE"
                        } else {
                            ""
                        }
                    );
                    self.result = Some(r)
                }
                Err(e) => self.status = e,
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{
   ui.heading("PathCheck");ui.label("DELIVERY PATH PORTABILITY / LOCAL METADATA ONLY");ui.separator();
   ui.add_enabled_ui(self.worker.is_none(),|ui|{
    ui.horizontal(|ui|{ui.label("Delivery folder path");ui.add(egui::TextEdit::singleline(&mut self.root).desired_width(590.))});
    ui.horizontal(|ui|{ui.label("Destination prefix UTF-16 units");ui.add(egui::TextEdit::singleline(&mut self.prefix).desired_width(80.));ui.label("Entries");ui.add(egui::TextEdit::singleline(&mut self.max_entries).desired_width(100.));ui.label("Depth");ui.add(egui::TextEdit::singleline(&mut self.max_depth).desired_width(70.));});
    if ui.button("Audit folder").clicked(){
     let parsed=(self.prefix.parse::<usize>(),self.max_entries.parse::<usize>(),self.max_depth.parse::<usize>());
     if let (Ok(prefix),Ok(entries),Ok(depth))=parsed{
      self.result=None;self.status="Scanning…".into();let(tx,rx)=mpsc::channel();self.worker=Some(rx);self.cancel=Arc::new(AtomicBool::new(false));let c=self.cancel.clone();let root=PathBuf::from(&self.root);
      thread::spawn(move||{let r=pathcheck::audit(&root,prefix,entries,depth,&c,|n|{let _=tx.send(Event::Progress(n));});let _=tx.send(Event::Done(r));});
     }else{self.status="Invalid scan limits".into()}
    }
   });
   ui.horizontal(|ui|{if ui.add_enabled(self.worker.is_some(),egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into();}ui.label(&self.status);});
   ui.horizontal(|ui|{ui.label("Filter findings");ui.text_edit_singleline(&mut self.filter);ui.label("New report JSON");ui.text_edit_singleline(&mut self.out);if ui.add_enabled(self.result.is_some()&&!self.out.is_empty(),egui::Button::new("Export")).clicked(){self.status=pathcheck::save(self.result.as_ref().unwrap(),&PathBuf::from(&self.out)).map(|_|"Saved new report".into()).unwrap_or_else(|e|e);}});
   ui.separator();
   if let Some(r)=&self.result{let q=self.filter.to_lowercase();let rows=r.findings.iter().filter(|f|q.is_empty()||f.kind.to_lowercase().contains(&q)||f.path.to_lowercase().contains(&q)).collect::<Vec<_>>();egui::ScrollArea::both().show_rows(ui,72.,rows.len(),|ui,range|{for i in range{let f=rows[i];ui.horizontal(|ui|{ui.strong(&f.kind);ui.monospace(&f.path);});ui.horizontal(|ui|{ui.label(&f.message);if let Some(s)=&f.suggested_name{ui.label(format!("Suggested basename: {s}"));}});if !f.related.is_empty(){ui.label(format!("Related: {}",f.related.join(", ")));}}});}
   ui.separator();ui.label("Suggestions only; no file content read or rename. Relative filenames may contain private information.");
  });
    }
}
