use eframe::egui;use textlens::*;use serde_json::Value;
struct App{input:String,file_mode:bool,meta:Option<Value>,encoding:String,options:Cleanup,report:Option<Value>,preview:Option<String>,status:String}
impl Default for App{fn default()->Self{Self{input:String::new(),file_mode:false,meta:None,encoding:"utf-8".into(),options:Cleanup::default(),report:None,preview:None,status:"Paste or choose a local file.".into()}}}
fn choice(ui:&mut egui::Ui,id:&str,v:&mut String,choices:&[&str])->bool{let prev=v.clone();egui::ComboBox::from_id_salt(id).selected_text(v.as_str()).show_ui(ui,|ui|for c in choices{ui.selectable_value(v,c.to_string(),*c);});prev!=*v}
impl App{fn invalidate(&mut self){self.report=None;self.preview=None;self.status="Analyze or preview again.".into()}}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("TextLens");ui.label("Invisible Unicode evidence · local metadata and explicit cleanup");
 ui.horizontal_wrapped(|ui|{
 ui.label("File encoding");choice(ui,"enc",&mut self.encoding,&ENCODINGS);
 if ui.button("Open file…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match load(&p,&self.encoding){Ok((s,m))=>{self.input=s;self.meta=Some(m);self.file_mode=true;self.invalidate()},Err(e)=>self.status=e}}}
 if ui.button("New paste source").clicked(){self.input.clear();self.file_mode=false;self.meta=None;self.invalidate()}
 if ui.button("Analyze").clicked(){match analyze(&self.input,self.meta.as_ref()){Ok(r)=>{self.report=Some(r);self.status="Metadata ready; ordinary plaintext excluded.".into()},Err(e)=>self.status=e}}
 if ui.add_enabled(self.report.is_some(),egui::Button::new("Export report")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("metadata.json").save_file(){if let Some(r)=&self.report{self.status=match save_report(&p,r){Ok(())=>"New metadata report saved".into(),Err(e)=>e}}}}
 });
 ui.horizontal_wrapped(|ui|{
 ui.label("Normalize");let mut changed=choice(ui,"norm",&mut self.options.normalization,&["none","NFC","NFKC"]);ui.label("Line endings");changed|=choice(ui,"ends",&mut self.options.line_endings,&["preserve","lf","crlf"]);
 changed|=ui.checkbox(&mut self.options.remove_bidi,"Remove bidi").changed();
 changed|=ui.checkbox(&mut self.options.remove_zero_width,"Remove zero-width").changed();
 changed|=ui.checkbox(&mut self.options.remove_controls,"Remove controls").changed();
 changed|=ui.checkbox(&mut self.options.normalize_nbsp,"NBSP → space").changed();
 if changed{self.preview=None;}
 if ui.button("Preview cleanup").clicked(){match cleanup(&self.input,&self.options){Ok(r)=>{self.preview=Some(r);self.status="Review before saving; meaningful marks may change.".into()},Err(e)=>self.status=e}}
 if ui.add_enabled(self.preview.is_some(),egui::Button::new("Save new UTF-8")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("cleaned.txt").save_file(){if let Some(r)=&self.preview{self.status=match save_bytes(&p,r.as_bytes()){Ok(())=>"New UTF-8 file saved".into(),Err(e)=>e}}}}
 });
 ui.label(&self.status);
 });
 egui::TopBottomPanel::bottom("metrics").resizable(true).default_height(220.).show(ctx,|ui|{ui.heading("Metadata report");if let Some(r)=&self.report{let s=serde_json::to_string_pretty(r).unwrap_or_default();egui::ScrollArea::vertical().show(ui,|ui|{ui.add(egui::TextEdit::multiline(&mut s.as_str()).desired_width(f32::INFINITY).desired_rows(10));});}else{ui.label("Analyze explicitly selected text.");}});
 egui::CentralPanel::default().show(ctx,|ui|{ui.columns(2,|cols|{
 cols[0].heading("Source (display up to 100,000 code points for files)");let mut changed=false;egui::ScrollArea::vertical().id_salt("source").show(&mut cols[0],|ui|{if self.file_mode{let s:String=self.input.chars().take(100000).collect();ui.add(egui::TextEdit::multiline(&mut s.as_str()).desired_rows(14).desired_width(f32::INFINITY));}else{changed=ui.add(egui::TextEdit::multiline(&mut self.input).desired_width(f32::INFINITY).desired_rows(14).char_limit(MAX_CHARS)).changed();}});if changed{self.invalidate()}
 cols[1].heading("Cleanup preview (first 100,000 code points)");egui::ScrollArea::vertical().id_salt("preview").show(&mut cols[1],|ui|{if let Some(s)=&self.preview{let p:String=s.chars().take(100000).collect();ui.add(egui::TextEdit::multiline(&mut p.as_str()).desired_rows(14).desired_width(f32::INFINITY));}else{ui.label("No cleanup preview");}});
 });ui.label("All switches are initially off; controls and joiners can be meaningful.")});
}}
pub fn launch()->Res<()>{eframe::run_native("TextLens",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
