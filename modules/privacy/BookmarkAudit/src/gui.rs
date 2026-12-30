use eframe::egui;use bookmarkaudit::*;use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
struct App{path:Option<PathBuf>,report:Option<Audit>,reveal:bool,search:String,busy:bool,status:String,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Res<Audit>>,rx:mpsc::Receiver<Res<Audit>>,lang:String}
impl App{fn new(lang:String)->Self{let(tx,rx)=mpsc::channel();Self{path:None,report:None,reveal:false,search:String::new(),busy:false,status:"Choose an exported Netscape HTML file.".into(),cancel:Arc::new(AtomicBool::new(false)),tx,rx,lang}}
 fn work(&mut self,ctx:&egui::Context){let Some(p)=self.path.clone()else{return};self.report=None;self.reveal=false;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Reading selected local bookmark export…".into();let c=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let r=audit_file(&p,Some(&c));let _=tx.send(r);ctx.request_repaint();});}
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok(a)=>{self.status=format!("Audit: {}. Aggregate-only export.",a.status);self.report=Some(a)},Err(e)=>self.status=e}}
 let ru=self.lang=="ru";let tr=|en,ru_text|if ru{ru_text}else{en};
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("BookmarkAudit");ui.label(tr("Offline bookmark export audit · no browser profiles or URL visits","Офлайн-аудит экспорта · без профилей браузера и открытия ссылок"));
 ui.horizontal_wrapped(|ui|{
 if ui.add_enabled(!self.busy,egui::Button::new(tr("Choose export…","Выбрать экспорт…"))).clicked(){if let Some(p)=rfd::FileDialog::new().add_filter("HTML",&["html","htm"]).pick_file(){self.path=Some(p);self.work(ctx)}}
 if ui.add_enabled(!self.busy&&self.path.is_some(),egui::Button::new(tr("Audit again","Повторить"))).clicked(){self.work(ctx)}
 if ui.add_enabled(self.busy,egui::Button::new(tr("Cancel","Отмена"))).clicked(){self.cancel.store(true,Ordering::Relaxed)}
 if let Some(a)=&self.report{if ui.button(tr("Save aggregate JSON","Сохранить сводку JSON")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("audit.json").save_file(){self.status=match export_new(a,&p){Ok(())=>"New aggregate report saved".into(),Err(e)=>e}}}ui.checkbox(&mut self.reveal,tr("Reveal private rows (local screen)","Показать приватные строки (локально)"));}
 });ui.label(&self.status);
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(a)=&self.report{
 let r=a.report();ui.label(format!("{} bookmarks · {} folders · {} duplicate groups · {} missing titles",r["bookmark_count"],r["folder_count"],r["duplicate_url_groups"],r["missing_titles"]));ui.label(format!("{} · Hints: {}",r["status"],r["structure_hints"]));
 if self.reveal{ui.colored_label(egui::Color32::GOLD,tr("Titles, folders and URLs can expose private data on this screen.","Названия, папки и ссылки могут раскрыть данные на экране."));ui.horizontal(|ui|{ui.label("Filter");ui.text_edit_singleline(&mut self.search);});let q=self.search.to_lowercase();let counts=a.duplicate_counts();let rows:Vec<_>=a.bookmarks.iter().filter(|b|b.title.to_lowercase().contains(&q)||b.url.to_lowercase().contains(&q)).collect();
 let h=ui.text_style_height(&egui::TextStyle::Body);egui::ScrollArea::vertical().show_rows(ui,h,rows.len(),|ui,range|{for i in range{let b=rows[i];ui.columns(4,|c|{for(j,t)in[terminal_text(&b.title),terminal_text(&b.folders.join(" / ")),terminal_text(&b.url),format!("{} × · {}",b.duplicate_key.as_deref().and_then(|k|counts.get(k)).copied().unwrap_or(0),b.hints.join(","))].into_iter().enumerate(){c[j].add(egui::Label::new(&t).wrap_mode(egui::TextWrapMode::Truncate)).on_hover_text(t);}});}});
 }else{let text=serde_json::to_string_pretty(&r).unwrap_or_default();egui::ScrollArea::vertical().show(ui,|ui|{ui.add(egui::TextEdit::multiline(&mut text.as_str()).desired_width(f32::INFINITY).desired_rows(18));});}
 ui.label(tr("Structural hints are not reputation or phishing verdicts.","Структурные признаки не доказывают безопасность или фишинг."));
 }else{ui.label(tr("Select an exported bookmark file yourself.","Выберите экспорт закладок самостоятельно."));}});
}}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch(lang:String)->Res<()>{eframe::run_native("BookmarkAudit",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(move|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::new(App::new(lang)))})).map_err(|e|e.to_string())}
