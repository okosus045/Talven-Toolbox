use eframe::egui;
use frametimechart::*;
use serde_json::Value;
use std::{path::PathBuf,sync::{Arc,atomic::{AtomicBool,Ordering},mpsc},thread};
#[derive(Default,Clone)]struct Run{path:Option<PathBuf>,columns:Vec<String>,frame:usize,time:usize}
enum Finished{Loaded(usize,PathBuf,Res<Vec<String>>),Analyzed(Res<Value>)}
struct App{runs:[Run;2],unit:String,time_unit:String,spike:f64,report:Option<Value>,status:String,busy:bool,cancel:Arc<AtomicBool>,tx:mpsc::Sender<Finished>,rx:mpsc::Receiver<Finished>,hist:bool}
impl Default for App{fn default()->Self{let(tx,rx)=mpsc::channel();Self{runs:[Run::default(),Run::default()],unit:"ms".into(),time_unit:"s".into(),spike:50.,report:None,status:"Choose local CSV A; B is optional.".into(),busy:false,cancel:Arc::new(AtomicBool::new(false)),tx,rx,hist:false}}}
impl App{
 fn launch_load(&mut self,ctx:&egui::Context,i:usize,p:PathBuf){
 self.report=None;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Reading selected CSV".into();
 let tx=self.tx.clone();let cancel=self.cancel.clone();let ctx=ctx.clone();
 thread::spawn(move||{let r=load(&p,Some(&cancel)).map(|l|l.columns);let _=tx.send(Finished::Loaded(i,p,r));ctx.request_repaint();});
 }
 fn launch_analysis(&mut self,ctx:&egui::Context){
 let runs=self.runs.clone();let unit=self.unit.clone();let tu=self.time_unit.clone();let spike=self.spike;
 self.report=None;self.busy=true;self.cancel.store(false,Ordering::Relaxed);self.status="Analyzing selected logs".into();
 let tx=self.tx.clone();let cancel=self.cancel.clone();let ctx=ctx.clone();
 thread::spawn(move||{let work=||->Res<Value>{
 let calc=|r:&Run|->Res<Value>{let p=r.path.as_ref().ok_or("Missing path")?;let l=load(p,Some(&cancel))?;if l.columns!=r.columns{return Err("CSV column labels changed; reopen file".into())}
 analyze(&l,r.frame,(r.time!=0).then_some(r.time),&unit,&tu,spike,Some(&cancel))};
 let a=calc(&runs[0])?;if runs[1].path.is_some(){compare(a,calc(&runs[1])?)}else{Ok(a)}
 };let _=tx.send(Finished::Analyzed(work()));ctx.request_repaint();});
 }
}
fn unit_picker(ui:&mut egui::Ui,id:&str,u:&mut String)->bool{let prev=u.clone();egui::ComboBox::from_id_salt(id).selected_text(u.as_str()).show_ui(ui,|ui|for v in ["ms","us","s"]{ui.selectable_value(u,v.to_owned(),v);});prev!=*u}
fn reports(v:&Value)->Vec<&Value>{if v.get("a").is_some(){vec![&v["a"],&v["b"]]}else{vec![v]}}
fn metric(v:&Value,k:&str)->f64{v[k].as_f64().unwrap_or(0.)}
fn chart(ui:&mut egui::Ui,r:&Value,hist:bool){
 let (rect,painter)=ui.allocate_painter(egui::vec2(ui.available_width(),200.),egui::Sense::hover());let area=rect.rect.shrink(16.);let rs=reports(r);let colors=[egui::Color32::LIGHT_GREEN,egui::Color32::LIGHT_YELLOW];
 let bottom=area.bottom()-14.;let height=area.height()-22.;
 if hist{let max=rs.iter().flat_map(|x|x["histogram_counts"].as_array().into_iter().flatten()).filter_map(Value::as_f64).fold(1.,f64::max);
 let step=area.width()/11.;for (j,v) in rs.iter().enumerate(){if let Some(h)=v["histogram_counts"].as_array(){for (i,n) in h.iter().enumerate(){let x=area.left()+i as f32*step+j as f32*step/2.;let y=bottom-(n.as_f64().unwrap_or(0.)/max) as f32*height;
 painter.rect_filled(egui::Rect::from_min_max(egui::pos2(x,y),egui::pos2(x+step/2.-1.,bottom)),0.,colors[j]);
 }}}for (i,label) in ["0","4","8","12","16.7","25","33.3","50","100","250","1000"].iter().enumerate(){painter.text(egui::pos2(area.left()+i as f32*step,bottom+3.),egui::Align2::LEFT_TOP,label,egui::FontId::monospace(10.),egui::Color32::GRAY);}
 }else{let max=rs.iter().map(|x|metric(x,"peak_ms").max(metric(x,"spike_threshold_ms"))).fold(1.,f64::max);
 let y=|v:f64|bottom-(v/max) as f32*height;
 for (j,v) in rs.iter().enumerate(){if let Some(bins)=v["bins"].as_array(){for b in bins{let x=area.left()+area.width()*((metric(b,"index") as f32+0.5)/120.)+j as f32*2.;painter.line_segment([egui::pos2(x,y(metric(b,"min_ms"))),egui::pos2(x,y(metric(b,"max_ms")))],egui::Stroke::new(2_f32,colors[j]));painter.circle_filled(egui::pos2(x,y(metric(b,"max_ms"))),1.6,colors[j]);}}}
 let line=y(metric(rs[0],"spike_threshold_ms"));painter.line_segment([egui::pos2(area.left(),line),egui::pos2(area.right(),line)],egui::Stroke::new(1_f32,egui::Color32::GRAY));painter.text(egui::pos2(area.left(),bottom+3.),egui::Align2::LEFT_TOP,"START",egui::FontId::monospace(10.),egui::Color32::GRAY);painter.text(egui::pos2(area.right(),bottom+3.),egui::Align2::RIGHT_TOP,"END / per-run normalized",egui::FontId::monospace(10.),egui::Color32::GRAY);}
}
impl eframe::App for App{
 fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 while let Ok(event)=self.rx.try_recv(){self.busy=false;match event{
 Finished::Loaded(i,p,Ok(columns))=>{self.runs[i]=Run{path:Some(p),columns,frame:0,time:0};self.status="Select actual inter-frame duration column.".into()},
 Finished::Loaded(_,_,Err(e))|Finished::Analyzed(Err(e))=>self.status=e,
 Finished::Analyzed(Ok(report))=>{self.report=Some(report);self.status="Review ready. Export excludes original labels and paths.".into()}
 }}
 egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("FrameTimeChart");ui.label("Offline comparison · no game launch or capture");ui.label(&self.status);
 let mut pick=None;let mut clear_b=false;let mut changed=false;
 ui.add_enabled_ui(!self.busy,|ui|{
 ui.columns(2,|cols|for (i,ui) in cols.iter_mut().enumerate(){
 let r=&mut self.runs[i];ui.heading(if i==0{"RUN A"}else{"RUN B (optional)"});ui.horizontal(|ui|{
 if ui.button("Choose CSV…").clicked(){if let Some(p)=rfd::FileDialog::new().add_filter("CSV",&["csv"]).pick_file(){pick=Some((i,p));}}
 if i==1&&ui.button("Clear B").clicked(){clear_b=true;}
 });
 ui.label(r.path.as_ref().and_then(|p|p.file_name()).map(|p|p.to_string_lossy()).unwrap_or("No file".into()));
 let before=(r.frame,r.time);
 let selected=|n:usize|if n==0{"Choose column".into()}else{format!("{n}  {}",r.columns[n-1])};
 let frame_label=selected(r.frame);let time_label=if r.time==0{"No time column".into()}else{selected(r.time)};
 egui::ComboBox::from_id_salt(("frame",i)).selected_text(frame_label).show_ui(ui,|ui|{for (k,s) in r.columns.iter().enumerate(){ui.selectable_value(&mut r.frame,k+1,format!("{}  {}",k+1,s));}});
 egui::ComboBox::from_id_salt(("time",i)).selected_text(time_label).show_ui(ui,|ui|{ui.selectable_value(&mut r.time,0,"None");for (k,s) in r.columns.iter().enumerate(){ui.selectable_value(&mut r.time,k+1,format!("{}  {}",k+1,s));}});
 changed|=before!=(r.frame,r.time);
 });
 ui.horizontal(|ui|{ui.label("Frame unit");changed|=unit_picker(ui,"frame_unit",&mut self.unit);ui.label("Time unit");changed|=unit_picker(ui,"time_unit",&mut self.time_unit);ui.label("Spike ≥ ms");changed|=ui.add(egui::DragValue::new(&mut self.spike).range(0.001..=100000.)).changed();});
 });
 if let Some((i,p))=pick{self.launch_load(ctx,i,p)}if clear_b{self.runs[1]=Run::default();changed=true;}if changed{self.report=None;}
 ui.horizontal(|ui|{
 if ui.add_enabled(!self.busy&&self.runs[0].frame>0&&(self.runs[1].path.is_none()||self.runs[1].frame>0),egui::Button::new("Analyze / compare")).clicked(){self.launch_analysis(ctx);}
 if ui.add_enabled(self.busy,egui::Button::new("Cancel")).clicked(){self.cancel.store(true,Ordering::Relaxed);self.status="Cancelling between rows".into();}
 if ui.add_enabled(!self.busy&&self.report.is_some(),egui::Button::new("Export redacted JSON")).clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("summary.json").save_file(){if let Some(r)=&self.report{self.status=match write_report(&p,r){Ok(())=>"New report saved".into(),Err(e)=>e}}}}
 });
 if let Some(r)=&self.report{let rs=reports(r);egui::Grid::new("result").striped(true).show(ui,|ui|{
 ui.label("METRIC");ui.label("A");if rs.len()>1{ui.label("B");ui.label("B − A");}ui.end_row();
 for k in ["frames","invalid_frames","invalid_timestamps","mean_ms","p50_ms","p95_ms","p99_ms","peak_ms","average_fps","one_percent_low_fps","spikes"]{ui.label(k.replace('_'," "));let a=metric(rs[0],k);ui.label(format!("{a:.3}"));if rs.len()>1{let b=metric(rs[1],k);ui.label(format!("{b:.3}"));ui.label(format!("{:+.3}",b-a));}ui.end_row();}
 });ui.checkbox(&mut self.hist,"Histogram (instead of per-run normalized timeline)");chart(ui,r,self.hist);}
 ui.label("Mean throughput = 1000 / mean ms. 1%-low estimate = 1000 / mean of slowest ceil(1%). Compare similar workloads.");});
 }
}
impl Drop for App{fn drop(&mut self){self.cancel.store(true,Ordering::Relaxed)}}
pub fn launch()->Res<()>{eframe::run_native("FrameTimeChart",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([1020.,730.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
