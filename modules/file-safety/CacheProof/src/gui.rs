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
    Done(Result<cacheproof::Inventory, String>),
}
struct App {
    root: String,
    max: String,
    filter: String,
    out: String,
    status: String,
    result: Option<cacheproof::Inventory>,
    selected: Option<usize>,
    worker: Option<mpsc::Receiver<Event>>,
    cancel: Arc<AtomicBool>,
}
pub fn run(root: Option<PathBuf>) -> eframe::Result {
    eframe::run_native(
        "CacheProof",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1040., 740.]),
            ..Default::default()
        },
        Box::new(move |_| {
            Ok(Box::new(App {
                root: root
                    .map(|p| p.to_string_lossy().into_owned())
                    .unwrap_or_default(),
                max: "200000".into(),
                filter: "all".into(),
                out: String::new(),
                status: "Ready".into(),
                result: None,
                selected: None,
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
                    Event::Progress(n) => self.status = format!("{n} metadata visits"),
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
                        "{} candidates • {} logical size • {} visited{}",
                        r.candidates.len(),
                        cacheproof::human_size(
                            r.candidates.iter().map(|c| c.size_bytes).sum::<u128>()
                        ),
                        r.visited,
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
   ui.heading("CacheProof");ui.label("LOCAL CACHE EVIDENCE / LOGICAL SIZE / NEVER DELETES");ui.separator();
   ui.add_enabled_ui(self.worker.is_none(),|ui|{
    ui.horizontal(|ui|{ui.label("Workspace path");ui.add(egui::TextEdit::singleline(&mut self.root).desired_width(620.))});
    ui.horizontal(|ui|{ui.label("Max metadata visits");ui.text_edit_singleline(&mut self.max);if ui.button("Inventory").clicked(){if let Ok(max)=self.max.parse::<usize>(){self.result=None;self.selected=None;self.status="Scanning…".into();let(tx,rx)=mpsc::channel();self.worker=Some(rx);self.cancel=Arc::new(AtomicBool::new(false));let c=self.cancel.clone();let root=PathBuf::from(&self.root);thread::spawn(move||{let r=cacheproof::inventory(&root,max,&c,|n|{let _=tx.send(Event::Progress(n));});let _=tx.send(Event::Done(r));});}else{self.status="Invalid visit limit".into()}}});
   });
   ui.horizontal(|ui|{if ui.add_enabled(self.worker.is_some(),egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into();}ui.label(&self.status);});
   ui.horizontal(|ui|{egui::ComboBox::from_label("Evidence").selected_text(&self.filter).show_ui(ui,|ui|{for f in ["all","MANIFEST + LOCK","MANIFEST","KNOWN CACHE","NAME ONLY"]{ui.selectable_value(&mut self.filter,f.into(),f);}});ui.label("New JSON report");ui.text_edit_singleline(&mut self.out);if ui.add_enabled(self.result.is_some()&&!self.out.is_empty(),egui::Button::new("Export")).clicked(){self.status=cacheproof::save(&PathBuf::from(&self.out),self.result.as_ref().unwrap()).map(|_|"Saved new report".into()).unwrap_or_else(|e|e);}});
   ui.separator();if let Some(r)=&self.result{let rows=r.candidates.iter().enumerate().filter(|(_,x)|self.filter=="all"||x.evidence==self.filter).collect::<Vec<_>>();egui::ScrollArea::vertical().max_height(280.).show_rows(ui,30.,rows.len(),|ui,range|{for i in range{let(idx,x)=rows[i];if ui.selectable_label(self.selected==Some(idx),format!("[{}] {} | {} | {}",x.evidence,x.path,cacheproof::human_size(x.size_bytes),x.kind)).clicked(){self.selected=Some(idx)}}});if let Some(i)=self.selected{if let Some(x)=r.candidates.get(i){ui.separator();ui.heading(&x.kind);ui.label(format!("{} files • {} skipped • {} hardlinks",x.file_count,x.skipped,x.hardlink_count));ui.label(&x.regeneration);ui.label(&x.downloadable);egui::ScrollArea::vertical().show(ui,|ui|{for p in &x.manifest_paths{ui.monospace(p);}for p in &x.prerequisites{ui.label(p);}for p in &x.warnings{ui.label(p);}});}}}
   ui.separator();ui.label("Evidence is not a safety rating. No build, cleanup, installation, content read or network verification.");
  });
    }
}
