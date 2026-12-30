use eframe::egui;use docdiff::*;use std::{path::PathBuf,sync::mpsc,thread,collections::HashMap};
struct App{paths:[Option<PathBuf>;2],enc:[String;2],options:Options,result:Option<Comparison>,rows:Vec<(Option<usize>,Option<usize>,&'static str)>,changes:Vec<usize>,char_left:HashMap<usize,Vec<(usize,usize)>>,char_right:HashMap<usize,Vec<(usize,usize)>>,jump:Option<usize>,nav:usize,x:[usize;2],status:String,busy:bool,confirm_patch:bool,tx:mpsc::Sender<Res<Comparison>>,rx:mpsc::Receiver<Res<Comparison>>}
impl App{
 fn new(a:Option<PathBuf>,b:Option<PathBuf>)->Self{let(tx,rx)=mpsc::channel();Self{paths:[a,b],enc:["utf-8".into(),"utf-8".into()],options:Options::default(),result:None,rows:vec![],changes:vec![],char_left:HashMap::new(),char_right:HashMap::new(),jump:None,nav:0,x:[0,0],status:"Choose two local text documents.".into(),busy:false,confirm_patch:false,tx,rx}}
 fn clear(&mut self){self.result=None;self.rows.clear();self.changes.clear();self.char_left.clear();self.char_right.clear();self.confirm_patch=false}
 fn work(&mut self,ctx:&egui::Context){let [Some(a),Some(b)]=self.paths.clone()else{return};let[ae,be]=self.enc.clone();let opts=self.options;self.clear();self.busy=true;self.status="Comparing bounded local documents…".into();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let r=(||{let(a,am)=read_text(&a,&ae)?;let(b,bm)=read_text(&b,&be)?;compare(&a,&b,opts,Some(&am),Some(&bm))})();let _=tx.send(r);ctx.request_repaint();});}
 fn received(&mut self,r:Comparison){for op in &r.opcodes{if op.kind!="equal"{self.changes.push(self.rows.len())}for j in 0..(op.j-op.i).max(op.l-op.k){self.rows.push(((op.i+j<op.j).then_some(op.i+j),(op.k+j<op.l).then_some(op.k+j),op.kind));}}
 for c in &r.characters{self.char_left.insert(c.left_line-1,c.left_spans.clone());self.char_right.insert(c.right_line-1,c.right_spans.clone());}
 self.nav=0;self.jump=Some(self.changes.first().copied().unwrap_or(0));self.result=Some(r);self.status="Comparison ready. Default report excludes all document text.".into();}
}
fn row(ui:&mut egui::Ui,idx:Option<usize>,lines:&[String],kind:&str,offset:usize,spans:&HashMap<usize,Vec<(usize,usize)>>,side:usize){
 let Some(i)=idx else{ui.label("   —");return};let (body,end)=body_end(&lines[i]);let mut job=egui::text::LayoutJob::default();job.wrap.max_rows=1;
 let color=if kind=="equal"{ui.visuals().text_color()}else if side==0{egui::Color32::LIGHT_RED}else{egui::Color32::LIGHT_GREEN};let f=egui::TextFormat{font_id:egui::FontId::monospace(13.),color,..Default::default()};
 job.append(&format!("{:>5}  ",i+1),0.,egui::TextFormat{color:egui::Color32::GRAY,..f.clone()});
 let width=((ui.available_width()/8.) as usize).saturating_sub(8).max(10);let spans=spans.get(&i);
 for (n,c) in body.chars().enumerate().skip(offset).take(width){let mut format=f.clone();if spans.is_some_and(|s|s.iter().any(|&(a,b)|a<=n&&n<b)){format.background=if side==0{egui::Color32::from_rgb(100,50,45)}else{egui::Color32::from_rgb(35,90,60)}}job.append(&c.to_string(),0.,format)}
 if body.chars().count()<=offset+width{job.append(match end{"\r\n"=>" ⟦CRLF⟧","\n"=>" ⟦LF⟧","\r"=>" ⟦CR⟧",_=>" ⟦EOF⟧"},0.,egui::TextFormat{color:egui::Color32::GRAY,..f});}
 ui.add(egui::Label::new(job).wrap_mode(egui::TextWrapMode::Truncate));
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok(r)=>self.received(r),Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("DocDiff");ui.label("Private local text comparison · metadata-only reports by default");
 ui.add_enabled_ui(!self.busy,|ui|{
 let mut changed=false;ui.columns(2,|cols|for(i,ui)in cols.iter_mut().enumerate(){ui.horizontal(|ui|{
 if ui.button(if i==0{"Choose LEFT…"}else{"Choose RIGHT…"}).clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.paths[i]=Some(p);changed=true}}
 let before=self.enc[i].clone();egui::ComboBox::from_id_salt(("encoding",i)).selected_text(&self.enc[i]).show_ui(ui,|ui|for e in ENCODINGS{ui.selectable_value(&mut self.enc[i],e.to_owned(),e);});changed|=before!=self.enc[i];
 });ui.label(self.paths[i].as_ref().map(|p|p.to_string_lossy()).unwrap_or("No file".into()));});
 ui.horizontal(|ui|{changed|=ui.checkbox(&mut self.options.ignore_whitespace,"Ignore whitespace").changed();changed|=ui.checkbox(&mut self.options.ignore_line_endings,"Ignore CR/LF type").changed();if changed{self.clear()}
 if ui.add_enabled(self.paths.iter().all(Option::is_some),egui::Button::new("Compare")).clicked(){self.work(ctx)}
 });
 });
 ui.horizontal_wrapped(|ui|{
 if let Some(r)=&self.result{if ui.button("Save metadata JSON").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("audit.json").save_file(){self.status=match save_report(&p,&r.report){Ok(())=>"New metadata report saved".into(),Err(e)=>e}}}if ui.button("Export content patch…").clicked(){self.confirm_patch=true}
 if !self.changes.is_empty(){if ui.button("Previous change").clicked(){self.nav=self.nav.saturating_sub(1);self.jump=Some(self.changes[self.nav]);}if ui.button("Next change").clicked(){self.nav=(self.nav+1).min(self.changes.len()-1);self.jump=Some(self.changes[self.nav]);}ui.label(format!("{}/{}",self.nav+1,self.changes.len()));}}
 ui.label(&self.status);
 });
 if let Some(r)=&self.result{ui.label(format!("{} changed blocks · {} left / {} right lines · {} ignored equivalents",r.report["changed_blocks"],r.report["left_changed_lines"],r.report["right_changed_lines"],r.report["ignored_equivalent_lines"]));}
 });
 egui::CentralPanel::default().show(ctx,|ui|{if let Some(r)=&self.result{
 ui.columns(2,|cols|for(i,ui)in cols.iter_mut().enumerate(){ui.horizontal(|ui|{ui.label(if i==0{"LEFT horizontal character offset"}else{"RIGHT horizontal character offset"});ui.add(egui::DragValue::new(&mut self.x[i]).range(0..=MAX_CHARS));});});
 let height=ui.text_style_height(&egui::TextStyle::Monospace)+4.;let mut area=egui::ScrollArea::vertical().id_salt("aligned");if let Some(j)=self.jump.take(){area=area.vertical_scroll_offset(j as f32*(height+ui.spacing().item_spacing.y));}
 area.show_rows(ui,height,self.rows.len(),|ui,range|{for i in range{let(a,b,k)=self.rows[i];ui.columns(2,|cols|{row(&mut cols[0],a,&r.left,k,self.x[0],&self.char_left,0);row(&mut cols[1],b,&r.right,k,self.x[1],&self.char_right,1);});}});
 }else{ui.label("Select two explicit text files and compare.");}});
 if self.confirm_patch{let mut close=false;egui::Window::new("Content disclosure confirmation").collapsible(false).show(ctx,|ui|{
 ui.label("The review patch contains actual source text and may contain private information. Save a NEW local file only if you explicitly approve.");
 ui.horizontal(|ui|{if ui.button("Cancel").clicked(){close=true}if ui.button("Approve content-bearing export").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("review.diff").save_file(){if let Some(r)=&self.result{self.status=match save_patch(&p,r,true){Ok(())=>"New content patch saved; review before sharing".into(),Err(e)=>e}}}close=true}});
 });if close{self.confirm_patch=false}}
}}
pub fn launch(a:Option<PathBuf>,b:Option<PathBuf>)->Res<()>{eframe::run_native("DocDiff",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1200.,760.]),..Default::default()},Box::new(move|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::new(App::new(a,b)))})).map_err(|e|e.to_string())}
