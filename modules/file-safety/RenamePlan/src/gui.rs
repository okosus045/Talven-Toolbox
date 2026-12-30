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
    Done(Result<renameplan::Report, String>),
}
struct App {
    folder: String,
    mode: String,
    pattern: String,
    selection: String,
    start: String,
    date: String,
    limit: String,
    recursive: bool,
    hidden: bool,
    output: String,
    filter: String,
    status: String,
    result: Option<renameplan::Report>,
    result_root: Option<PathBuf>,
    worker: Option<mpsc::Receiver<Event>>,
    cancel: Arc<AtomicBool>,
}
pub fn run(root: Option<PathBuf>) -> eframe::Result {
    eframe::run_native(
        "RenamePlan",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([1080., 730.]),
            ..Default::default()
        },
        Box::new(move |_| {
            Ok(Box::new(App {
                folder: root
                    .map(|p| p.to_string_lossy().into_owned())
                    .unwrap_or_default(),
                mode: "normalize".into(),
                pattern: "{date}-{n:03d}{ext}".into(),
                selection: "*".into(),
                start: "1".into(),
                date: String::new(),
                limit: "200000".into(),
                recursive: false,
                hidden: false,
                output: String::new(),
                filter: "all".into(),
                status: "Ready".into(),
                result: None,
                result_root: None,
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
                        "{:?} • {} entries • {}",
                        r.counts,
                        r.entries_examined,
                        if r.collision_free_preview {
                            "collision-free preview"
                        } else {
                            "blocked/incomplete"
                        }
                    );
                    self.result = Some(r)
                }
                Err(e) => self.status = e,
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{
   ui.heading("RenamePlan");ui.label("PREVIEW ONLY / BATCH NAME PLANNING / NEVER APPLIES");ui.separator();
   ui.add_enabled_ui(self.worker.is_none(),|ui|{
    ui.horizontal(|ui|{ui.label("Folder path");ui.add(egui::TextEdit::singleline(&mut self.folder).desired_width(620.))});
    ui.horizontal(|ui|{egui::ComboBox::from_label("Mode").selected_text(&self.mode).show_ui(ui,|ui|{for m in ["normalize","lowercase","slug","spaces","pattern","date-number"]{ui.selectable_value(&mut self.mode,m.into(),m);}});ui.label("Match glob");ui.text_edit_singleline(&mut self.selection);ui.checkbox(&mut self.recursive,"Recursive");ui.checkbox(&mut self.hidden,"Hidden");});
    if self.mode=="pattern"{ui.horizontal(|ui|{ui.label("Template");ui.add(egui::TextEdit::singleline(&mut self.pattern).desired_width(570.))});}
    ui.horizontal(|ui|{ui.label("Start index");ui.add(egui::TextEdit::singleline(&mut self.start).desired_width(75.));ui.label("Fixed date (optional)");ui.text_edit_singleline(&mut self.date);ui.label("Entry limit");ui.add(egui::TextEdit::singleline(&mut self.limit).desired_width(100.));});
    if ui.button("Preview names").clicked(){if let(Ok(start),Ok(limit))=(self.start.parse::<u64>(),self.limit.parse::<usize>()){
     let o=renameplan::Options{mode:self.mode.clone(),pattern:self.pattern.clone(),selection:self.selection.clone(),recursive:self.recursive,include_hidden:self.hidden,start,forced_date:(!self.date.is_empty()).then(||self.date.clone()),limit};
     let root=PathBuf::from(&self.folder);self.result_root=Some(root.clone());self.result=None;self.status="Scanning…".into();let(tx,rx)=mpsc::channel();self.worker=Some(rx);self.cancel=Arc::new(AtomicBool::new(false));let c=self.cancel.clone();
     thread::spawn(move||{let r=renameplan::plan(&root,&o,&c,|n|{let _=tx.send(Event::Progress(n));});let _=tx.send(Event::Done(r));});
    }else{self.status="Invalid sequence or limit".into()}}
   });
   ui.horizontal(|ui|{if ui.add_enabled(self.worker.is_some(),egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into();}ui.label(&self.status);});
   ui.horizontal(|ui|{egui::ComboBox::from_label("Status").selected_text(&self.filter).show_ui(ui,|ui|{for v in ["all","ready","warning","blocked","unchanged"]{ui.selectable_value(&mut self.filter,v.into(),v);}});ui.label("New report outside folder");ui.text_edit_singleline(&mut self.output);if ui.add_enabled(self.result.is_some()&&!self.output.is_empty(),egui::Button::new("Export")).clicked(){self.status=renameplan::save(self.result_root.as_ref().unwrap(),&PathBuf::from(&self.output),self.result.as_ref().unwrap()).map(|_|"Saved new preview".into()).unwrap_or_else(|e|e);}});
   ui.separator();
   if let Some(r)=&self.result{for i in r.global_issues.iter().take(5){ui.label(format!("[{}] {}",i.severity,i.message));}let rows=r.rows.iter().filter(|x|self.filter=="all"||x.status==self.filter).collect::<Vec<_>>();egui::ScrollArea::both().show_rows(ui,46.,rows.len(),|ui,range|{for i in range{let x=rows[i];ui.horizontal(|ui|{ui.strong(&x.status);ui.monospace(&x.original);ui.label("→");ui.monospace(&x.proposed);});ui.label(x.issues.iter().map(|x|x.message.as_str()).collect::<Vec<_>>().join("; "));}});}
   ui.separator();ui.label("No rename, move, copy, delete or content read. Reverse preview is explanatory, not an undo command.");
  });
    }
}
