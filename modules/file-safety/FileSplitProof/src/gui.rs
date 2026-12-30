use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    thread,
    time::{Duration, Instant},
};
pub fn run() -> eframe::Result {
    eframe::run_native(
        "FileSplitProof",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([900., 650.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
enum Event {
    Progress(u64, u64),
    Done(Result<String, String>),
}
struct App {
    rejoin: bool,
    source: String,
    parts: String,
    output: String,
    size: String,
    status: String,
    result: String,
    worker: Option<mpsc::Receiver<Event>>,
    join: Option<thread::JoinHandle<()>>,
    cancel: Arc<AtomicBool>,
    progress: f32,
}
impl Default for App {
    fn default() -> Self {
        Self {
            rejoin: false,
            source: String::new(),
            parts: String::new(),
            output: String::new(),
            size: "104857600".into(),
            status: "Ready".into(),
            result: String::new(),
            worker: None,
            join: None,
            cancel: Arc::new(AtomicBool::new(false)),
            progress: 0.,
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        let mut done = None;
        if let Some(rx) = &self.worker {
            while let Ok(ev) = rx.try_recv() {
                match ev {
                    Event::Progress(n, t) => {
                        self.progress = if t > 0 { n as f32 / t as f32 } else { 0. };
                        self.status = format!("{n} / {t} bytes")
                    }
                    Event::Done(r) => done = Some(r),
                }
            }
            ctx.request_repaint_after(Duration::from_millis(100));
        }
        if let Some(r) = done {
            self.worker = None;
            if let Some(h) = self.join.take() {
                let _ = h.join();
            }
            match r {
                Ok(s) => {
                    self.status = "Completed".into();
                    self.progress = 1.;
                    self.result = s
                }
                Err(e) => {
                    self.status = e;
                    self.progress = 0.
                }
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{
   ui.heading("FileSplitProof");ui.label("LOCAL SPLIT / VERIFIED REJOIN / SHA-256");ui.separator();
   ui.add_enabled_ui(self.worker.is_none(),|ui|{
    ui.horizontal(|ui|{ui.radio_value(&mut self.rejoin,false,"Split");ui.radio_value(&mut self.rejoin,true,"Rejoin");});
    ui.horizontal(|ui|{ui.label(if self.rejoin{"Manifest path"}else{"Source file"});ui.add(egui::TextEdit::singleline(&mut self.source).desired_width(570.))});
    ui.horizontal(|ui|{ui.label(if self.rejoin{"Existing parts directory"}else{"New parts directory"});ui.add(egui::TextEdit::singleline(&mut self.parts).desired_width(510.))});
    if self.rejoin{ui.horizontal(|ui|{ui.label("New output file");ui.add(egui::TextEdit::singleline(&mut self.output).desired_width(550.))});}else{ui.horizontal(|ui|{ui.label("Part bytes");ui.text_edit_singleline(&mut self.size);});}
    if ui.button(if self.rejoin{"Verify and rejoin"}else{"Split into new directory"}).clicked(){
     self.result.clear();self.status="Working…".into();self.progress=0.;
     let(tx,rx)=mpsc::channel();self.worker=Some(rx);self.cancel=Arc::new(AtomicBool::new(false));let c=self.cancel.clone();
     let (r,s,p,o,size)=(self.rejoin,PathBuf::from(&self.source),PathBuf::from(&self.parts),PathBuf::from(&self.output),self.size.clone());
     self.join=Some(thread::spawn(move||{
      let mut last=Instant::now()-Duration::from_secs(1);let mut progress=|n,t|{if last.elapsed()>=Duration::from_millis(100)||n==t{last=Instant::now();let _=tx.send(Event::Progress(n,t));}};
      let result=if r{filesplitproof::rejoin(&s,&p,&o,&c,&mut progress).and_then(|m|serde_json::to_string_pretty(&m).map_err(|_|"Report encoding failed".into()))}
       else{size.parse::<u64>().map_err(|_|"Invalid part byte count".to_owned()).and_then(|n|filesplitproof::split(&s,&p,n,&c,&mut progress)).and_then(|m|serde_json::to_string_pretty(&m).map_err(|_|"Report encoding failed".into()))};
      let _=tx.send(Event::Done(result));
     }));
    }
   });
   ui.horizontal(|ui|{if ui.add_enabled(self.worker.is_some(),egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into();}ui.add(egui::ProgressBar::new(self.progress).desired_width(320.));ui.label(&self.status);});
   ui.separator();egui::ScrollArea::both().show(ui,|ui|{ui.monospace(&self.result);});
   ui.separator();ui.label("New outputs only. Hashes describe bytes read/written; no independent disk readback or authenticity guarantee.");
  });
    }
}

impl Drop for App {
    fn drop(&mut self) {
        self.cancel.store(true, Ordering::Relaxed);
        if let Some(h) = self.join.take() {
            let _ = h.join();
        }
    }
}
