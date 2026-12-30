use eframe::egui;use configdiff::*;use serde_json::Value;use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
struct App{paths:[Option<PathBuf>;2],formats:[String;2],cap:usize,paths_only:bool,report:Option<Value>,status:String,busy:bool,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Res<Value>>,rx:mpsc::Receiver<Res<Value>>,filter:String,kind:String}
impl App{
 fn new(old:Option<PathBuf>,new:Option<PathBuf>)->Self{let(tx,rx)=mpsc::channel();Self{paths:[old,new],formats:["auto".into(),"auto".into()],cap:10000,paths_only:false,report:None,status:"Choose two local configurations.".into(),busy:false,cancel:Arc::new(AtomicBool::new(false)),tx,rx,filter:String::new(),kind:"all".into()}}
 fn work(&mut self,ctx:&egui::Context){let [Some(old),Some(new)]=self.paths.clone()else{return};let[af,bf]=self.formats.clone();let cap=self.cap;let only=self.paths_only;self.busy=true;self.report=None;self.cancel.store(false,Ordering::Relaxed);self.status="Comparing local structures…".into();let c=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let r=compare_files(&old,&new,(af!="auto").then_some(af.as_str()),(bf!="auto").then_some(bf.as_str()),cap,only,Some(&c));let _=tx.send(r);ctx.request_repaint();});}
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok(r)=>{self.status="Review redacted changes; paths may still contain private names.".into();self.report=Some(r)},Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("ConfigDiff");ui.label("Structural comparison · JSON / TOML / INI · inputs unchanged");
 ui.add_enabled_ui(!self.busy,|ui|{
 ui.columns(2,|cols|for(i,ui)in cols.iter_mut().enumerate(){ui.heading(if i==0{"Before"}else{"After"});ui.horizontal(|ui|{
 if ui.button("Choose file…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.paths[i]=Some(p);self.report=None}}
 let before=self.formats[i].clone();egui::ComboBox::from_id_salt(("fmt",i)).selected_text(&self.formats[i]).show_ui(ui,|ui|for f in ["auto","json","toml","ini"]{ui.selectable_value(&mut self.formats[i],f.into(),f);});if before!=self.formats[i]{self.report=None}
 });ui.label(self.paths[i].as_ref().map(|p|p.to_string_lossy()).unwrap_or("No file".into()));});
 ui.horizontal(|ui|{ui.label("Row limit");if ui.add(egui::DragValue::new(&mut self.cap).range(1..=100000)).changed(){self.report=None}if ui.checkbox(&mut self.paths_only,"Paths-only (mask all values)").changed(){self.report=None}
 if ui.add_enabled(self.paths.iter().all(Option::is_some),egui::Button::new("Compare")).clicked(){self.work(ctx)}
 });
 });
 ui.horizontal(|ui|{
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into()}
 if let Some(r)=&self.report{if ui.button("Export redacted JSON").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("config-changes.json").save_file(){self.status=match save_report(&p,r){Ok(())=>"New report saved".into(),Err(e)=>e}}}}
 ui.label(&self.status);
 });
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(r)=&self.report{
 ui.label(format!("{} added · {} removed · {} changed · {} redacted",r["added"],r["removed"],r["changed"],r["redacted"]));if r["truncated"]==true||r["cancelled"]==true{ui.colored_label(egui::Color32::GOLD,"Partial display or cancelled; review coverage.");}
 ui.horizontal(|ui|{ui.label("Filter path");ui.text_edit_singleline(&mut self.filter);egui::ComboBox::from_id_salt("kind").selected_text(&self.kind).show_ui(ui,|ui|for k in ["all","added","removed","changed"]{ui.selectable_value(&mut self.kind,k.to_owned(),k);});});
 if let Some(a)=r["changes"].as_array(){let q=self.filter.to_lowercase();let rows:Vec<_>=a.iter().filter(|v|v["path"].as_str().unwrap_or("").to_lowercase().contains(&q)&&(self.kind=="all"||v["kind"]==self.kind)).collect();
 let row_height=ui.text_style_height(&egui::TextStyle::Body)*2.+ui.spacing().item_spacing.y+6.;
 egui::ScrollArea::vertical().show_rows(ui,row_height,rows.len().min(10000),|ui,range|{for i in range{let row=rows[i];ui.vertical(|ui|{let path=format!("{} · {}",row["kind"].as_str().unwrap_or(""),row["path"].as_str().unwrap_or(""));ui.add(egui::Label::new(&path).wrap_mode(egui::TextWrapMode::Truncate)).on_hover_text(path);ui.columns(2,|col|{for (j,(t,v)) in [("before_type","before"),("after_type","after")].iter().enumerate(){let text=format!("{}: {}",row[*t],row[*v]);col[j].add(egui::Label::new(&text).wrap_mode(egui::TextWrapMode::Truncate)).on_hover_text(text);}});ui.separator();});}});}
 }else{ui.label("Choose files and Compare. No changes will be applied.");}});
}}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch(old:Option<PathBuf>,new:Option<PathBuf>)->Res<()>{eframe::run_native("ConfigDiff",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1100.,760.]),..Default::default()},Box::new(move|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::new(App::new(old,new)))})).map_err(|e|e.to_string())}
