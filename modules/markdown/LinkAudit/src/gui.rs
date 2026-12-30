use eframe::egui;use linkaudit::*;use serde_json::Value;use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
struct App{folder:Option<PathBuf>,site:bool,redact:bool,report:Option<Value>,status:String,busy:bool,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Res<Value>>,rx:mpsc::Receiver<Res<Value>>,level:String,search:String}
impl Default for App{fn default()->Self{let(tx,rx)=mpsc::channel();Self{folder:None,site:false,redact:true,report:None,status:"Choose a trusted local documentation folder.".into(),busy:false,cancel:Arc::new(AtomicBool::new(false)),tx,rx,level:"all".into(),search:String::new()}}}
impl App{fn start(&mut self,ctx:&egui::Context){let Some(p)=self.folder.clone()else{return};let site=self.site;self.report=None;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Auditing local files…".into();let c=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let r=audit(&p,site,Limits::default(),Some(&c));let _=tx.send(r);ctx.request_repaint();});}}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok(r)=>{self.status=if r["bounded"]==true{"Partial bounded audit; inspect coverage.".into()}else{"Audit complete. External references remain unchecked.".into()};self.report=Some(r)},Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("LinkAudit");ui.label("Offline Markdown/HTML link and anchor audit · no DNS, HTTP or browser opens");
 ui.horizontal_wrapped(|ui|{
 ui.add_enabled_ui(!self.busy,|ui|{
 if ui.button("Choose trusted folder…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_folder(){self.folder=Some(p);self.report=None}}
 if ui.checkbox(&mut self.site,"Treat /path as site root").changed(){self.report=None}
 if ui.add_enabled(self.folder.is_some(),egui::Button::new("Audit")).clicked(){self.start(ctx)}
 });
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling between operations…".into()}
 ui.checkbox(&mut self.redact,"Redact export paths");
 if let Some(r)=&self.report{if ui.button("Export JSON").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("audit.json").save_file(){let v=if self.redact{redacted(r)}else{r.clone()};self.status=match write_report(&v,&p){Ok(())=>"New report saved".into(),Err(e)=>e}}}}
 });
 ui.label(self.folder.as_ref().map(|p|p.to_string_lossy()).unwrap_or("No folder".into()));ui.label(&self.status);
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(r)=&self.report{
 ui.label(format!("{} docs · {} links · {} read errors · {} skipped · bounded {}",r["documents"],r["links_checked"],r["scan_errors"],r["skipped_entries"],r["bounded"]));ui.label(format!("Counts: {}",r["counts"]));
 ui.horizontal(|ui|{ui.label("Filter");egui::ComboBox::from_id_salt("level").selected_text(&self.level).show_ui(ui,|ui|for k in ["all","ok","warning","error","unchecked"]{ui.selectable_value(&mut self.level,k.to_owned(),k);});ui.label("Search relative paths/status");ui.text_edit_singleline(&mut self.search);});
 if let Some(a)=r["records"].as_array(){let q=self.search.to_lowercase();let rows:Vec<_>=a.iter().filter(|x|(self.level=="all"||x["level"]==self.level)&&[&x["source"],&x["target"],&x["status"]].iter().any(|v|v.as_str().unwrap_or("").to_lowercase().contains(&q))).collect();
 ui.columns(4,|c|{for (i,label) in ["Relative source","Line","Status","Relative target"].iter().enumerate(){c[i].strong(*label);}});
 let h=ui.text_style_height(&egui::TextStyle::Body);egui::ScrollArea::vertical().show_rows(ui,h,rows.len(),|ui,range|{for i in range{let x=rows[i];ui.columns(4,|c|{for (j,k) in ["source","line","status","target"].iter().enumerate(){let v=if *k=="line"{x[*k].to_string()}else{x[*k].as_str().unwrap_or("").to_owned()};c[j].add(egui::Label::new(&v).wrap_mode(egui::TextWrapMode::Truncate)).on_hover_text(v);}});}});
 }
 }else{ui.label("Audit a trusted stable directory. No files are modified.");}});
}}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch()->Res<()>{eframe::run_native("LinkAudit",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
