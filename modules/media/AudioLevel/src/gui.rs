use eframe::egui;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        mpsc, Arc,
    },
    thread,
};
struct App {
    path: Option<PathBuf>,
    report: Option<serde_json::Value>,
    status: String,
    job: Option<(
        Arc<AtomicBool>,
        Arc<AtomicU64>,
        mpsc::Receiver<Result<serde_json::Value, String>>,
    )>,
    channel: usize,
}
impl App {
    fn new() -> Self {
        Self {
            path: None,
            report: None,
            status: "Select a local PCM WAV file".into(),
            job: None,
            channel: 0,
        }
    }
    fn start(&mut self) {
        let Some(p) = self.path.clone() else { return };
        let stop = Arc::new(AtomicBool::new(false));
        let progress = Arc::new(AtomicU64::new(0));
        let s = stop.clone();
        let pr = progress.clone();
        let (tx, rx) = mpsc::channel();
        self.report = None;
        self.status = "Analyzing bounded PCM frames…".into();
        self.job = Some((stop, progress, rx));
        thread::spawn(move || {
            let r = audiolevel::analyze(
                &p,
                1.,
                || s.load(Ordering::Relaxed),
                |a, b| pr.store(if b == 0 { 1000 } else { a * 1000 / b }, Ordering::Relaxed),
            );
            let _ = tx.send(r);
        });
    }
    fn draw(&mut self, ctx: &egui::Context) {
        let mut finished = None;
        if let Some((_, _, rx)) = &self.job {
            match rx.try_recv() {
                Ok(r) => finished = Some(r),
                Err(mpsc::TryRecvError::Disconnected) => {
                    finished = Some(Err("Worker stopped".into()))
                }
                _ => {}
            }
        }
        if let Some(r) = finished {
            self.job = None;
            match r {
                Ok(v) => {
                    self.status = if v["complete"] == true {
                        "Complete".into()
                    } else {
                        "Incomplete — partial frames only".into()
                    };
                    self.report = Some(v);
                    self.channel = 0
                }
                Err(e) => self.status = e,
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("AudioLevel");ui.weak("PCM WAV statistics · no playback, waveform, recording or sample export");ui.horizontal(|ui|{if ui.add_enabled(self.job.is_none(),egui::Button::new("Choose WAV")).clicked(){if let Some(p)=rfd::FileDialog::new().add_filter("PCM WAV",&["wav","wave"]).pick_file(){self.path=Some(p);self.report=None;self.status="Selected".into();}}
 if ui.add_enabled(self.path.is_some()&&self.job.is_none(),egui::Button::new("Analyze levels")).clicked(){self.start();}if let Some((s,_,_))=&self.job{if ui.button("Cancel").clicked(){s.store(true,Ordering::Relaxed);self.status="Stopping".into();}}
 if let Some(r)=&self.report{if ui.button("Export stats JSON").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("levels.json").save_file(){self.status=audiolevel::save(&p,r).map(|_|"Aggregate report saved".into()).unwrap_or_else(|e|e);}}}
 });
 if let Some(p)=&self.path{ui.label(p.display().to_string());}ui.label(&self.status);
 if let Some((_,pr,_))=&self.job{ui.add(egui::ProgressBar::new(pr.load(Ordering::Relaxed)as f32/1000.).show_percentage());ctx.request_repaint_after(std::time::Duration::from_millis(100));}
 if let Some(r)=&self.report{
 let overall=&r["overall"];ui.horizontal_wrapped(|ui|{ui.group(|ui|{ui.weak("PEAK");ui.heading(audiolevel::fmt(&overall["peak_dbfs"]));});ui.group(|ui|{ui.weak("RMS");ui.heading(audiolevel::fmt(&overall["rms_dbfs"]));});ui.group(|ui|{ui.weak("DIGITAL RAIL SAMPLES");ui.heading(overall["rail_samples"].to_string());});});
 let channels=r["channels"].as_array().unwrap();let bins=r["bins"].as_array().unwrap();
 ui.horizontal(|ui|{ui.weak("Aggregate time-bin levels (not waveform)");egui::ComboBox::from_id_salt("channel").selected_text(if self.channel==0{"Overall".into()}else{format!("Channel {}",self.channel)}).show_ui(ui,|ui|{ui.selectable_value(&mut self.channel,0,"Overall");for i in 1..=channels.len(){ui.selectable_value(&mut self.channel,i,format!("Channel {i}"));}});});
 let(response,p)=ui.allocate_painter(egui::vec2(ui.available_width(),150.),egui::Sense::hover());let rect=response.rect.shrink(8.);let binw=rect.width()/bins.len().max(1)as f32;for(i,b)in bins.iter().enumerate(){let v=if self.channel==0{&b["overall"]}else{&b["channels"][self.channel-1]};let x=rect.left()+i as f32*binw;for(k,col,offset)in[("peak_dbfs",egui::Color32::LIGHT_RED,0.0),("rms_dbfs",egui::Color32::LIGHT_GREEN,0.45)]{if let Some(n)=v[k].as_f64(){let h=rect.height()*((n.max(-60.)+60.)/60.)as f32;p.rect_filled(egui::Rect::from_min_size(egui::pos2(x+binw*offset,rect.bottom()-h),egui::vec2(binw*0.42,h)),0.,col);}}}
 egui::Grid::new("levels").striped(true).show(ui,|ui|{for n in ["Channel","Peak","RMS","Rails","Samples"]{ui.strong(n);}ui.end_row();for c in channels{ui.label(c["channel"].to_string());ui.label(audiolevel::fmt(&c["peak_dbfs"]));ui.label(audiolevel::fmt(&c["rms_dbfs"]));ui.label(c["rail_samples"].to_string());ui.label(c["samples"].to_string());ui.end_row();}});
 let f=&r["format"];ui.weak(format!("{} Hz • {}-bit • {:.3}s measured",f["sample_rate_hz"],f["sample_bits"],f["analyzed_duration_seconds"].as_f64().unwrap()));
 }
 ui.weak("Digital rail count is not proof of distortion. Silence not plotted. Sample peak is not intersample true peak.");
 });
    }
}
impl Drop for App {
    fn drop(&mut self) {
        if let Some((s, _, _)) = &self.job {
            s.store(true, Ordering::Relaxed)
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.draw(ctx)
    }
}
pub fn launch() -> eframe::Result {
    eframe::run_native(
        "AudioLevel",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([900., 690.])
                .with_min_inner_size([630., 550.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App::new()))
        }),
    )
}
