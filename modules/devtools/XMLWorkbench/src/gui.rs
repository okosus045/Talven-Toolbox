use eframe::egui;use xmlworkbench::*;
use std::{path::PathBuf,sync::mpsc,thread,collections::HashMap};
type Loaded=Res<(Vec<u8>,Inspection)>;
struct App{path:Option<PathBuf>,loaded:Option<(Vec<u8>,Inspection)>,children:Vec<Vec<usize>>,pages:HashMap<usize,usize>,selected:Option<usize>,status:String,busy:bool,confirm:bool,tx:mpsc::Sender<Loaded>,rx:mpsc::Receiver<Loaded>}
impl Default for App{fn default()->Self{let(tx,rx)=mpsc::channel();Self{path:None,loaded:None,children:vec![],pages:HashMap::new(),selected:None,status:"Choose one local UTF-8 XML file.".into(),busy:false,confirm:false,tx,rx}}}
fn tree(ui:&mut egui::Ui,nodes:&[Node],children:&[Vec<usize>],id:usize,selected:&mut Option<usize>,pages:&mut HashMap<usize,usize>){
 let n=&nodes[id];let label=format!("{} · line {} · {} attrs",n.name,n.line,n.attribute_count);
 if children[id].is_empty(){if ui.selectable_label(*selected==Some(id),label).clicked(){*selected=Some(id)}}
 else{egui::CollapsingHeader::new(label).id_salt(id).show(ui,|ui|{
 if ui.selectable_label(*selected==Some(id),"Select element").clicked(){*selected=Some(id)}
 let cap=pages.get(&id).copied().unwrap_or(300);for &child in children[id].iter().take(cap){tree(ui,nodes,children,child,selected,pages)}
 if cap<children[id].len()&&ui.button("Show next 300").clicked(){pages.insert(id,cap+300);}
 });}
}
impl App{
 fn work(&mut self,ctx:&egui::Context,p:PathBuf){self.path=Some(p.clone());self.loaded=None;self.children.clear();self.pages.clear();self.selected=None;self.confirm=false;self.busy=true;self.status="Inspecting local XML under restrictive policy…".into();let tx=self.tx.clone();let ctx=ctx.clone();thread::spawn(move||{let loaded=(||{let b=read_document(&p)?;let r=inspect(&b)?;Ok((b,r))})();let _=tx.send(loaded);ctx.request_repaint();});}
}
impl eframe::App for App{fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){if let Ok(r)=self.rx.try_recv(){self.busy=false;match r{Ok((b,r))=>{self.children=vec![vec![];r.nodes.len()];for n in &r.nodes{if let Some(p)=n.parent{self.children[p].push(n.number)}}self.loaded=Some((b,r));self.status="Well-formed under local restrictions; not schema validation.".into()},Err(e)=>self.status=e}}
 egui::TopBottomPanel::top("head").show(ctx,|ui|{
 ui.heading("XMLWorkbench");ui.label("Local XML structural preflight · no DTDs or resource resolution");
 ui.horizontal_wrapped(|ui|{
 if ui.add_enabled(!self.busy,egui::Button::new("Choose XML…")).clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.work(ctx,p)}}
 if let Some((_,r))=&self.loaded{
 if ui.button("Copy metadata").clicked(){if let Ok(s)=serde_json::to_string_pretty(&r.report){ctx.copy_text(s);self.status="Copied structural metadata; no names or values.".into()}}
 if ui.button("Save pretty copy…").clicked(){self.confirm=true}
 }
 });ui.label(&self.status);
 });
 egui::SidePanel::left("tree").default_width(430.).resizable(true).show(ctx,|ui|{ui.heading("Local element hierarchy");if let Some((_,r))=&self.loaded{if !r.nodes.is_empty(){egui::ScrollArea::vertical().show(ui,|ui|tree(ui,&r.nodes,&self.children,0,&mut self.selected,&mut self.pages));}}});
 egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("Structural metadata (redacted)");if let Some((_,r))=&self.loaded{
 egui::ScrollArea::vertical().show(ui,|ui|{let text=serde_json::to_string_pretty(&r.report).unwrap_or_default();ui.add(egui::TextEdit::multiline(&mut text.as_str()).desired_width(f32::INFINITY).desired_rows(12));if let Some(n)=self.selected.and_then(|i|r.nodes.get(i)){ui.separator();ui.heading("Selected local element");ui.label(&n.name);ui.label(format!("Line {} · {} attributes. Values and text hidden.",n.line,n.attribute_count));}});
 }else{ui.label("Choose a local XML document. No network or external entity resolution.") ;}
 });
 if self.confirm{let mut done=false;egui::Window::new("Confirm content-bearing pretty copy").collapsible(false).show(ctx,|ui|{ui.label("Formatting can change significant whitespace, mixed content and signatures. The new copy contains the original data. Review before use.");ui.horizontal(|ui|{
 if ui.button("Cancel").clicked(){done=true}
 if ui.button("Accept whitespace changes").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("formatted.xml").save_file(){if let Some((b,_))=&self.loaded{self.status=match pretty(b).and_then(|b|save_new(&p,&b)){Ok(())=>"New pretty copy saved; original unchanged.".into(),Err(e)=>e}}}done=true}
 });});if done{self.confirm=false}}
}}
pub fn launch()->Res<()>{eframe::run_native("XMLWorkbench",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1130.,735.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
