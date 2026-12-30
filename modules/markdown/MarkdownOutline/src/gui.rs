use eframe::egui;use markdownoutline::*;
use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
type Results=Vec<Res<Outline>>;
struct App{paths:Vec<PathBuf>,out:Vec<Outline>,selected:usize,heading:Option<usize>,scroll:Option<usize>,status:String,busy:bool,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Results>,rx:mpsc::Receiver<Results>}
impl App{
 fn new(paths:Vec<PathBuf>)->Self{let(tx,rx)=mpsc::channel();Self{paths:paths.into_iter().take(MAX_FILES).collect(),out:vec![],selected:0,heading:None,scroll:None,status:"Choose local Markdown files; analyze when ready.".into(),busy:false,cancel:Arc::new(AtomicBool::new(false)),tx,rx}}
 fn scan(&mut self,ctx:&egui::Context){self.out.clear();self.selected=0;self.heading=None;self.scroll=None;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Analyzing selected files…".into();let paths=self.paths.clone();let cancel=self.cancel.clone();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let mut result=vec![];for p in paths{if cancel.load(Ordering::Relaxed){break}result.push(load(&p,Some(&cancel)));}let _=tx.send(result);ctx.request_repaint();});}
}
impl eframe::App for App{
 fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 if let Ok(results)=self.rx.try_recv(){self.busy=false;self.out.clear();let mut errors=0;for r in results{match r{Ok(o)=>self.out.push(o),Err(_)=>errors+=1}}self.status=format!("{} analyzed; {} errors.{}",self.out.len(),errors,if self.cancel.load(Ordering::Relaxed){" Cancelled; results may be partial."}else{""});}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("MarkdownOutline");ui.label("Local heading hierarchy · no HTML rendering or link opening");
 ui.horizontal_wrapped(|ui|{
 if ui.add_enabled(!self.busy,egui::Button::new("Choose Markdown files…")).clicked(){if let Some(files)=rfd::FileDialog::new().add_filter("Markdown",&["md","markdown","mdown","mkd"]).pick_files(){if files.len()>MAX_FILES{self.status="Select at most 32 files".into()}else{self.paths=files;self.out.clear();self.heading=None;self.selected=0;}}}
 if ui.add_enabled(!self.busy&&!self.paths.is_empty(),egui::Button::new("Analyze")).clicked(){self.scan(ctx)}
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed)}
 if let Some(o)=self.out.get(self.selected){
 if ui.button("Copy summary").clicked(){ctx.copy_text(format_report(o,false));self.status="Copied summary without headings/anchors; includes file path.".into()}
 if ui.add_enabled(!o.partial&&!o.headings.is_empty(),egui::Button::new("Save TOC…")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("contents.md").save_file(){self.status=match write_toc(o,&p){Ok(())=>"New TOC saved; review labels/anchors before sharing.".into(),Err(e)=>e}}}
 }
 });
 ui.label(format!("{} selected files · {}",self.paths.len(),self.status));
 if !self.out.is_empty(){let before=self.selected;egui::ComboBox::from_id_salt("doc").selected_text(self.out.get(self.selected).map(|o|o.file.as_str()).unwrap_or("Choose document")).show_ui(ui,|ui|for(i,o)in self.out.iter().enumerate(){ui.selectable_value(&mut self.selected,i,&o.file);});if before!=self.selected{self.heading=None;self.scroll=Some(0);}}
 });
 egui::SidePanel::left("outline").resizable(true).default_width(430.).show(ctx,|ui|{
 if let Some(o)=self.out.get(self.selected){
 ui.label(format!("{} headings · {} words · {} prose · {} intro",o.headings.len(),o.word_count,o.prose_words,o.introduction_words));ui.label(format!("{} duplicate groups",o.duplicate_groups));if o.partial{ui.colored_label(egui::Color32::GOLD,"Partial outline · no TOC export");}
 egui::ScrollArea::vertical().id_salt("tree").max_height(ui.available_height()*0.65).show(ui,|ui|for h in &o.headings{ui.horizontal(|ui|{ui.add_space((h.depth*12)as f32);if ui.selectable_label(self.heading==Some(h.index),format!("H{}  L{}  {}",h.level,h.line,h.title)).clicked(){self.heading=Some(h.index);self.scroll=Some(h.line.saturating_sub(1));}});if self.heading==Some(h.index){ui.label(format!("#{} · {} direct / {} subtree words",h.anchor,h.direct_words,h.subtree_words));}});
 ui.separator();ui.heading("Issues");egui::ScrollArea::vertical().id_salt("issues").show(ui,|ui|for i in &o.issues{if ui.button(format!("Line {} · {} · {}",i.line,i.category,i.detail)).clicked(){self.scroll=Some(i.line.saturating_sub(1));}});
 }else{ui.label("Analyze selected documents to see the outline.");}
 });
 egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("Local plain text preview");
 if let Some(o)=self.out.get(self.selected){let lines:Vec<_>=o.text.split_terminator('\n').collect();let line_height=ui.text_style_height(&egui::TextStyle::Monospace);
 let mut area=egui::ScrollArea::both().id_salt(("preview",self.selected));if let Some(i)=self.scroll.take(){area=area.vertical_scroll_offset(i as f32*(line_height+ui.spacing().item_spacing.y));}
 area.show_rows(ui,line_height,lines.len(),|ui,range|{for i in range{let selected=self.heading.and_then(|h|o.headings.get(h)).is_some_and(|h|i+1>=h.line&&i+1<=h.end_line);let text=egui::RichText::new(format!("{:>6}  {}",i+1,lines[i])).monospace();ui.add(egui::Label::new(if selected{text.background_color(egui::Color32::from_rgb(40,90,80))}else{text}).wrap_mode(egui::TextWrapMode::Extend));}});
 }});
 }
}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch(paths:Vec<PathBuf>)->Res<()>{eframe::run_native("MarkdownOutline",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(move|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::new(App::new(paths)))})).map_err(|e|e.to_string())}
