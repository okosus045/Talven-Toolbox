use eframe::egui;use gamecrashreader::*;use serde_json::Value;use std::{path::PathBuf,sync::mpsc,thread};
struct App{path:Option<PathBuf>,r:Option<Value>,selected:Option<usize>,category:String,status:String,busy:bool,tx:mpsc::Sender<Res<Value>>,rx:mpsc::Receiver<Res<Value>>}
impl Default for App{fn default()->Self{let(tx,rx)=mpsc::channel();Self{path:None,r:None,selected:None,category:"all".into(),status:"Choose a local crash report or latest.log.".into(),busy:false,tx,rx}}}
impl App{fn work(&mut self,ctx:&egui::Context){let Some(p)=self.path.clone()else{return};self.r=None;self.selected=None;self.busy=true;self.status="Reading selected local report…".into();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let r=read_log(&p).and_then(|s|analyze(&s));let _=tx.send(r);ctx.request_repaint();});}}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok(r)=>{self.r=Some(r);self.status="Markers are evidence, not a diagnosis.".into()},Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("GameCrashReader");ui.label("Minecraft Java / Fabric text crash markers · local, read-only");
 ui.horizontal_wrapped(|ui|{
 if ui.add_enabled(!self.busy,egui::Button::new("Choose report…")).clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None;self.work(ctx)}}
 if ui.add_enabled(!self.busy&&self.path.is_some(),egui::Button::new("Analyze again")).clicked(){self.work(ctx)}
 if let Some(r)=&self.r{if ui.button("Copy metadata JSON").clicked(){if let Ok(s)=serde_json::to_string_pretty(r){ctx.copy_text(s);self.status="Copied fixed descriptions and positions only.".into()}}}
 });ui.label(&self.status);
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(r)=&self.r{
 ui.label(format!("{} shown markers · {} lines · {} omitted",r["findings_count"],r["line_count"],r["omitted_findings"]));ui.label(format!("Categories: {}",r["category_counts"]));
 ui.horizontal(|ui|{ui.label("Filter category");egui::ComboBox::from_id_salt("category").selected_text(&self.category).show_ui(ui,|ui|{ui.selectable_value(&mut self.category,"all".into(),"all");if let Some(m)=r["category_counts"].as_object(){for k in m.keys(){ui.selectable_value(&mut self.category,k.clone(),k);}}});});
 if let Some(a)=r["findings"].as_array(){egui::ScrollArea::vertical().max_height(ui.available_height()*0.64).show(ui,|ui|{for(i,f)in a.iter().enumerate(){if self.category=="all"||f["category"]==self.category{if ui.selectable_label(self.selected==Some(i),format!("Line {} · {} · {}",f["line"],f["category"].as_str().unwrap_or(""),f["context"].as_str().unwrap_or(""))).clicked(){self.selected=Some(i)}}}});
 if let Some(f)=self.selected.and_then(|i|a.get(i)){ui.separator();ui.heading("Suggested checks");ui.label(f["next_step"].as_str().unwrap_or(""));ui.label("Use the original local report at the shown line to check actual mod names and versions.");}}
 ui.label(r["notice"].as_str().unwrap_or(""));
 }else{ui.label("No game is launched. Only explicitly selected UTF-8 text is read.");}});
}}
pub fn launch()->Res<()>{eframe::run_native("GameCrashReader",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1080.,710.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
