use eframe::egui;use jsonworkbench::*;use serde_json::Value;use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread,collections::HashMap,time::SystemTime};
type Sig=(u64,Option<SystemTime>);
fn sig(p:&PathBuf)->Option<Sig>{let m=std::fs::metadata(p).ok()?;Some((m.len(),m.modified().ok()))}
enum Event{Parsed(Res<(Document,Sig)>),Schema(Res<Value>),Formatted(Res<String>)}
struct App{path:Option<PathBuf>,signature:Option<Sig>,doc:Option<Arc<Document>>,schema:Option<Value>,selected:Option<usize>,reveal:bool,preview:Option<String>,style:String,indent:usize,pages:HashMap<usize,usize>,busy:bool,status:String,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Event>,rx:mpsc::Receiver<Event>}
impl Default for App{fn default()->Self{let(tx,rx)=mpsc::channel();Self{path:None,signature:None,doc:None,schema:None,selected:None,reveal:false,preview:None,style:"pretty".into(),indent:2,pages:HashMap::new(),busy:false,status:"Choose a local JSON file.".into(),cancel:Arc::new(AtomicBool::new(false)),tx,rx}}}
fn find(n:&Node,offset:usize)->Option<&Node>{if n.offset==offset{return Some(n)}match &n.kind{Kind::Object(m)=>m.iter().find_map(|m|find(&m.node,offset)),Kind::Array(a)=>a.iter().find_map(|n|find(n,offset)),_=>None}}
fn tree(ui:&mut egui::Ui,n:&Node,label:&str,selected:&mut Option<usize>,pages:&mut HashMap<usize,usize>){
 let children=match &n.kind{Kind::Object(v)=>v.len(),Kind::Array(v)=>v.len(),_=>0};
 if children==0{if ui.selectable_label(*selected==Some(n.offset),format!("{label} · {}",n.kind())).clicked(){*selected=Some(n.offset)}return}
 let response=egui::CollapsingHeader::new(format!("{label} · {} ({children})",n.kind())).id_salt(n.offset).show(ui,|ui|{
 if ui.selectable_label(*selected==Some(n.offset),"Select container").clicked(){*selected=Some(n.offset)}
 let cap=pages.get(&n.offset).copied().unwrap_or(300).min(children);match &n.kind{Kind::Object(m)=>for m in m.iter().take(cap){let label=String::from_utf16_lossy(&m.key).chars().take(200).collect::<String>();tree(ui,&m.node,&label,selected,pages)},Kind::Array(a)=>for(i,v)in a.iter().take(cap).enumerate(){tree(ui,v,&format!("[{i}]"),selected,pages)},_=>{}}
 if cap<children&&ui.button("Show next 300").clicked(){pages.insert(n.offset,cap+300);}
 });if response.header_response.double_clicked(){*selected=Some(n.offset)}
}
impl App{
 fn begin(&mut self,ctx:&egui::Context,work:impl FnOnce(Arc<AtomicBool>)->Event+Send+'static){self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Working…".into();let c=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let _=tx.send(work(c));ctx.request_repaint();});}
 fn current(&mut self)->bool{if self.path.as_ref().and_then(sig)!=self.signature||self.signature.is_none(){self.status="Source metadata changed; reopen before export.".into();self.preview=None;false}else{true}}
 fn open(&mut self,ctx:&egui::Context,p:PathBuf){self.doc=None;self.schema=None;self.selected=None;self.reveal=false;self.preview=None;self.pages.clear();self.path=Some(p.clone());self.begin(ctx,move|c|Event::Parsed((||{let before=sig(&p).ok_or("Input unavailable")?;let d=parse_file(&p,Some(&c))?;if sig(&p)!=Some(before){return Err("Input changed".into())}Ok((d,before))})()));}
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 if let Ok(e)=self.rx.try_recv(){self.busy=false;match e{Event::Parsed(Ok((d,s)))=>{self.status="Local tree ready; scalar values hidden.".into();self.signature=Some(s);self.doc=Some(Arc::new(d))},Event::Schema(Ok(s))=>{self.schema=Some(s);self.status="Local schema subset check complete.".into()},Event::Formatted(Ok(p))=>{self.preview=Some(p);self.status="Formatted content explicitly revealed; review before sharing.".into()},Event::Parsed(Err(e))|Event::Schema(Err(e))|Event::Formatted(Err(e))=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("JsonWorkbench");ui.label("Strict local JSON diagnostics · exact numeric spelling · no external schema retrieval");
 ui.horizontal_wrapped(|ui|{
 ui.add_enabled_ui(!self.busy,|ui|{
 if ui.button("Open JSON…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.open(ctx,p)}}
 if ui.add_enabled(self.doc.as_ref().is_some_and(|d|d.report["valid"]==true),egui::Button::new("Check local schema…")).clicked(){if self.current(){if let (Some(p),Some(d))=(rfd::FileDialog::new().pick_file(),self.doc.clone()){self.schema=None;self.begin(ctx,move|c|Event::Schema(parse_file(&p,Some(&c)).map(|s|schema::schema_check(&d,&s,Some(&c)))));}}}
 if ui.add_enabled(self.doc.is_some(),egui::Button::new("Save diagnostics JSON")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("diagnostics.json").save_file(){if let Some(d)=&self.doc{let mut r=d.report.clone();if let Some(s)=&self.schema{r["schema"]=s.clone();}self.status=match serde_json::to_vec_pretty(&r).map_err(|_|"Report serialization failed".to_string()).and_then(|b|save_new(&p,&b)){Ok(())=>"New redacted diagnostics saved".into(),Err(e)=>e}}}}
 let old=(self.style.clone(),self.indent);egui::ComboBox::from_id_salt("style").selected_text(self.style.as_str()).show_ui(ui,|ui|for s in ["pretty","compact"]{ui.selectable_value(&mut self.style,s.into(),s);});egui::ComboBox::from_id_salt("indent").selected_text(self.indent.to_string()).show_ui(ui,|ui|for i in [2,4]{ui.selectable_value(&mut self.indent,i,i.to_string());});if old!=(self.style.clone(),self.indent){self.preview=None;}
 if ui.add_enabled(self.doc.as_ref().is_some_and(|d|d.report["valid"]==true),egui::Button::new("Reveal formatted preview")).clicked(){if self.current(){if let Some(d)=self.doc.clone(){let s=self.style.clone();let i=self.indent;self.begin(ctx,move|c|Event::Formatted(format(&d,&s,i,Some(&c))))}}}
 if ui.add_enabled(self.preview.is_some(),egui::Button::new("Save new JSON")).clicked(){if self.current(){if let Some(p)=rfd::FileDialog::new().set_file_name("formatted.json").save_file(){if let Some(s)=&self.preview{self.status=match save_new(&p,s.as_bytes()){Ok(())=>"New formatted JSON saved".into(),Err(e)=>e}}}}}
 });
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling…".into()}
 });
 ui.label(&self.status);
 });
 egui::SidePanel::left("tree").default_width(420.).resizable(true).show(ctx,|ui|{
 ui.heading("Local document tree");if let Some(d)=&self.doc{if let Some(n)=&d.root{let old=self.selected;egui::ScrollArea::vertical().show(ui,|ui|tree(ui,n,"root",&mut self.selected,&mut self.pages));if old!=self.selected{self.reveal=false}}}
 });
 egui::CentralPanel::default().show(ctx,|ui|{
 egui::ScrollArea::vertical().show(ui,|ui|{
 if let Some(d)=&self.doc{
 ui.heading("Diagnostics (redacted)");let s=serde_json::to_string_pretty(&d.report).unwrap_or_default();ui.add(egui::TextEdit::multiline(&mut s.as_str()).desired_width(f32::INFINITY).desired_rows(9));
 if let Some(s)=&self.schema{ui.heading("Local schema result");let t=serde_json::to_string_pretty(s).unwrap_or_default();ui.add(egui::TextEdit::multiline(&mut t.as_str()).desired_width(f32::INFINITY).desired_rows(5));}
 if let Some(n)=self.selected.and_then(|i|d.root.as_ref().and_then(|n|find(n,i))){ui.heading("Selected node");ui.label(format!("{} · {}",n.kind(),d.location(n.offset)));ui.checkbox(&mut self.reveal,"Reveal selected scalar value");
 if self.reveal{let value=match &n.kind{Kind::String(s)=>quote_utf16(s),Kind::Number(s)=>s.clone(),Kind::Bool(v)=>v.to_string(),Kind::Null=>"null".into(),_=>"<container>".into()};ui.label(value.chars().take(100000).collect::<String>());}}
 if let Some(s)=&self.preview{ui.heading("Formatted preview · first 100,000 characters");let t:String=s.chars().take(100000).collect();ui.add(egui::TextEdit::multiline(&mut t.as_str()).desired_width(f32::INFINITY).desired_rows(15));}
 }else{ui.label("Select JSON to inspect structure.");}
 });
 });
}}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch()->Res<()>{eframe::run_native("JsonWorkbench",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
