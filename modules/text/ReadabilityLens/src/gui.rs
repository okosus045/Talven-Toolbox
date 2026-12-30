use eframe::egui;
use readabilitylens::*;
struct App{text:String,wpm:usize,long_at:usize,phrase:usize,flesch:bool,result:Option<Analysis>,status:String,selected:Option<usize>}
impl Default for App{fn default()->Self{Self{text:String::new(),wpm:200,long_at:25,phrase:3,flesch:false,result:None,status:"Ready. All text stays local.".into(),selected:None}}}
impl App{
 fn invalidate(&mut self){self.result=None;self.selected=None;self.status="Analyze again before export.".into();}
}
impl eframe::App for App{
 fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("ReadabilityLens");ui.label("Offline text review · heuristic, not writing quality");
 ui.horizontal_wrapped(|ui|{
 if ui.button("Open UTF-8…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match load_text(&p){Ok(s)=>{self.text=s;self.invalidate();},Err(e)=>self.status=e}}}
 if ui.button("Clear").clicked(){self.text.clear();self.invalidate();}
 ui.label("WPM");let mut changed=ui.add(egui::DragValue::new(&mut self.wpm).range(1..=2000)).changed();
 ui.label("Long ≥");changed|=ui.add(egui::DragValue::new(&mut self.long_at).range(1..=500)).changed();
 ui.label("Phrase words");changed|=ui.add(egui::DragValue::new(&mut self.phrase).range(2..=5)).changed();
 changed|=ui.checkbox(&mut self.flesch,"Approx. English Flesch").changed();if changed{self.invalidate()}
 if ui.button("Analyze").clicked(){match analyze(&self.text,self.wpm,self.long_at,self.phrase,self.flesch){Ok(a)=>{self.result=Some(a);self.selected=None;self.status="Analysis ready. Export contains aggregate counts only.".into()},Err(e)=>{self.result=None;self.status=e}}}
 if ui.add_enabled(self.result.is_some(),egui::Button::new("Export JSON")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("readability.json").save_file(){if let Some(a)=&self.result{self.status=match export_report(&p,a){Ok(())=>"New report saved".into(),Err(e)=>e}}}}
 });
 ui.label(&self.status);
 });
 egui::SidePanel::right("analysis").resizable(true).default_width(430.).show(ctx,|ui|{
 if let Some(a)=&self.result{
 egui::ScrollArea::vertical().show(ui,|ui|{
 ui.heading("Aggregate metrics");if let Some(obj)=a.report.as_object(){egui::Grid::new("metrics").striped(true).show(ui,|ui|{for (k,v) in obj{ui.label(k.replace('_'," "));ui.label(v.to_string());ui.end_row();}});}
 ui.separator();ui.heading("Repeated phrases · local only");
 for (i,p) in a.repeated.iter().enumerate(){if ui.selectable_label(self.selected==Some(i),format!("{} × {}",p.count,p.text.chars().take(180).collect::<String>())).clicked(){self.selected=Some(i)}}
 if let Some(i)=self.selected{if let Some(p)=a.repeated.get(i){ui.label(format!("{} occurrences shown",p.spans.len()));for &(lo,hi) in &p.spans{if let Some(t)=self.text.get(lo..hi){ui.colored_label(egui::Color32::LIGHT_GREEN,t.chars().take(300).collect::<String>());}}}}
 ui.separator();ui.heading("Long sentences · up to 500 previews");
 for s in a.long_sentences.iter().take(500){if let Some(t)=self.text.get(s.start..s.end){ui.colored_label(egui::Color32::GOLD,format!("{} words: {}",s.words,t.chars().take(300).collect::<String>()));}}
 });
 }else{ui.label("Analyze local text to review aggregate metrics and excerpts.");}
 });
 egui::CentralPanel::default().show(ctx,|ui|{ui.heading("Local text");ui.label("Gold: long sentence · Teal: repeated phrase · Green: selected phrase");let mut changed=false;
 let mut events=vec![];
 if let Some(a)=&self.result{
   for s in a.long_sentences.iter().take(500){events.push((s.start,0usize,1i32));events.push((s.end,0,-1));}
   for (i,p) in a.repeated.iter().enumerate(){let level=if self.selected==Some(i){2}else{1};for &(lo,hi) in &p.spans{events.push((lo,level,1));events.push((hi,level,-1));}}
 }
 events.sort_unstable_by_key(|e|e.0);
 let mut layouter=|ui:&egui::Ui,text:&str,wrap:f32|{
    let mut job=egui::text::LayoutJob::default();job.wrap.max_width=wrap;
    let mut cursor=0;let mut active=[0i32;3];
    let format=|counts:[i32;3]|{let mut f=egui::TextFormat{font_id:egui::TextStyle::Monospace.resolve(ui.style()),color:ui.visuals().text_color(),..Default::default()};
      if counts[2]>0{f.background=egui::Color32::from_rgb(35,110,70)}
      else if counts[1]>0{f.background=egui::Color32::from_rgb(36,86,79)}
      else if counts[0]>0{f.background=egui::Color32::from_rgb(114,92,50)}f};
    for &(pos,level,delta) in &events{
      if pos>text.len()||!text.is_char_boundary(pos){continue}
      if pos>cursor{job.append(&text[cursor..pos],0.,format(active));cursor=pos;}
      active[level]+=delta;
    }
    if cursor<text.len(){job.append(&text[cursor..],0.,format(active));}
    ui.fonts(|f|f.layout_job(job))
 };
 egui::ScrollArea::vertical().show(ui,|ui|{changed=ui.add(egui::TextEdit::multiline(&mut self.text).desired_width(f32::INFINITY).desired_rows(25).char_limit(MAX_CHARS).layouter(&mut layouter)).changed();});if changed{self.invalidate()}});
 }
}
pub fn launch()->Result<(),String>{eframe::run_native("ReadabilityLens",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1120.,735.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
