use eframe::egui;use mailinspect::*;use serde_json::Value;use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
struct App{path:Option<PathBuf>,timeout:f64,report:Option<Value>,named:bool,confirm:bool,busy:bool,status:String,tab:usize,selected:Option<usize>,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Res<Value>>,rx:mpsc::Receiver<Res<Value>>,worker:Option<thread::JoinHandle<()>>}
impl App{fn new(path:Option<PathBuf>)->Self{let(tx,rx)=mpsc::channel();Self{path,timeout:30.,report:None,named:false,confirm:false,busy:false,status:"Choose a saved local EML file.".into(),tab:0,selected:None,cancel:Arc::new(AtomicBool::new(false)),tx,rx,worker:None}}
 fn work(&mut self,ctx:&egui::Context){let Some(p)=self.path.clone()else{return};let timeout=self.timeout;let include=self.named;self.report=None;self.selected=None;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Inspecting local MIME structure…".into();let c=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();self.worker=Some(thread::spawn(move||{let r=inspect(&p,timeout,Some(&c),include);let _=tx.send(r);ctx.request_repaint();}));}
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){if let Some(w)=self.worker.take(){let _=w.join();}self.busy=false;match r{Ok(r)=>{self.status="Metadata audit ready; claims are unverified.".into();self.report=Some(r)},Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("MailInspect");ui.label("Saved EML structure only · no mail service, rendering, links or attachment opening");
 ui.horizontal_wrapped(|ui|{
 ui.add_enabled_ui(!self.busy,|ui|{
 if ui.button("Choose EML…").clicked(){if let Some(p)=rfd::FileDialog::new().add_filter("EML",&["eml"]).pick_file(){self.path=Some(p);self.named=false;self.work(ctx)}}
 ui.label("Timeout s");if ui.add(egui::DragValue::new(&mut self.timeout).range(1.0..=60.0)).changed(){self.report=None}
 if ui.add_enabled(self.path.is_some(),egui::Button::new("Inspect")).clicked(){self.work(ctx)}
 if ui.checkbox(&mut self.named,"Reveal attachment filenames").changed(){if self.named{self.named=false;self.confirm=true}else{self.report=None}}
 });
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling parser worker…".into()}
 if let Some(r)=&self.report{if ui.button("Export JSON").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("mail-audit.json").save_file(){self.status=match save_new(r,&p){Ok(())=>"New report saved; review before sharing".into(),Err(e)=>e}}}}
 });ui.label(&self.status);
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(r)=&self.report{
 ui.label(format!("{} bytes · {} MIME parts · {} attachments · partial={}",r["file_size"],r["part_count"],r["attachment_count"],r["partial"]));
 if r["filename_disclosure"]==true{ui.colored_label(egui::Color32::GOLD,"Attachment names explicitly revealed; exported report includes these names.");}
 ui.horizontal(|ui|for(i,t)in["MIME parts","Unverified authentication claims","Observations","Header counts"].iter().enumerate(){ui.selectable_value(&mut self.tab,i,*t);});
 match self.tab{
 0=>{if let Some(a)=r["parts"].as_array(){egui::ScrollArea::vertical().max_height(ui.available_height()*0.65).show(ui,|ui|for(i,p)in a.iter().enumerate(){if ui.selectable_label(self.selected==Some(i),format!("{} · {} · {} · attachment={} · extension={}",p["part"],p["mime_type"],p["transfer_encoding"],p["attachment"],p["extension_hint"])).clicked(){self.selected=Some(i)}});if let Some(p)=self.selected.and_then(|i|a.get(i)){let t=serde_json::to_string_pretty(p).unwrap_or_default();ui.add(egui::TextEdit::multiline(&mut t.as_str()).desired_rows(7).desired_width(f32::INFINITY));}}},
 1=>{ui.colored_label(egui::Color32::GOLD,"UNVERIFIED CLAIMS — header text is not proof of authenticity.");egui::ScrollArea::vertical().show(ui,|ui|if let Some(a)=r["auth_claims"].as_array(){for x in a{ui.label(format!("{} · {} = {}",x["header"],x["method"],x["claimed_result"]));}});},
 2=>{egui::ScrollArea::vertical().show(ui,|ui|if let Some(a)=r["findings"].as_array(){for x in a{ui.label(format!("{} · {} · {}",x["severity"],x["part"],x["message"].as_str().unwrap_or("")));}});},
 _=>{ui.label(format!("Known headers: {}\nUnknown header count: {}",r["header_counts"],r["unknown_header_count"]));}
 }
 ui.label(r["warning"].as_str().unwrap_or(""));
 }else{ui.label("Choose a saved message. No body text or attachment content is shown.");}});
 if self.confirm{let mut done=false;egui::Window::new("Reveal private attachment filenames?").collapsible(false).show(ctx,|ui|{ui.label("Filenames can contain private information. Reveal only on this local screen and in explicitly exported reports if you approve.");ui.horizontal(|ui|{if ui.button("Cancel").clicked(){done=true}if ui.button("Approve filename disclosure").clicked(){self.named=true;self.work(ctx);done=true}});});if done{self.confirm=false}}
}}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed);if let Some(w)=self.worker.take(){let _=w.join();}}}
pub fn launch(path:Option<PathBuf>)->Res<()>{eframe::run_native("MailInspect",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(move|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::new(App::new(path)))})).map_err(|e|e.to_string())}
