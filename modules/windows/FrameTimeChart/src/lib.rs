use serde_json::{json,Value};
use std::{fs::{File,OpenOptions},io::{Read,Write},path::Path,sync::atomic::{AtomicBool,Ordering}};
pub const MAX_BYTES:usize=32*1024*1024;pub const MAX_ROWS:usize=300_000;pub const MAX_COLS:usize=256;pub const MAX_CELLS:usize=5_000_000;
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]
pub struct Log{pub columns:Vec<String>,pub rows:Vec<(usize,Vec<String>)>}
fn check(cancel:Option<&AtomicBool>)->Res<()>{if cancel.is_some_and(|c|c.load(Ordering::Relaxed)){Err("Cancelled".into())}else{Ok(())}}
fn decode(raw:&[u8])->Res<String>{
 let output=if raw.starts_with(&[0xff,0xfe])||raw.starts_with(&[0xfe,0xff]){
 let le=raw[0]==0xff;if (raw.len()-2)%2!=0{return Err("Invalid UTF-16".into())}
 let words:Vec<_>=raw[2..].chunks_exact(2).map(|p|if le{u16::from_le_bytes([p[0],p[1]])}else{u16::from_be_bytes([p[0],p[1]])}).collect();
 String::from_utf16(&words).map_err(|_|"Invalid UTF-16".to_string())?
 }else{match std::str::from_utf8(raw){Ok(s)=>s.strip_prefix('\u{feff}').unwrap_or(s).to_owned(),Err(_)=>encoding_rs::WINDOWS_1252.decode_without_bom_handling(raw).0.into_owned()}};
 if output.contains('\0'){return Err("Unsupported encoding".into())}Ok(output)
}
// Validate quote boundaries and cap record width before allocating CSV field offsets.
fn preflight(text:&str,d:u8,cancel:Option<&AtomicBool>)->Res<usize>{
 let bytes=text.as_bytes();let mut i=0;let mut state=0;let mut cols=1;let mut width=0;let mut rows=0;let mut cells=0usize;let mut checkpoint=0usize;
 while i<bytes.len(){
 if i>=checkpoint{check(cancel)?;checkpoint=i+4096;}
 let c=bytes[i];i+=1;
 if state==2{
   if c==b'"'{if bytes.get(i)==Some(&b'"'){i+=1;}else{state=3;}}
   continue
 }
 if c==d{cols+=1;if cols>MAX_COLS{return Err("CSV column limit exceeded".into())}state=0;continue}
 if c==b'\n'||c==b'\r'{if c==b'\r'&&bytes.get(i)==Some(&b'\n'){i+=1;}rows+=1;cells+=cols;if rows==1{width=cols;}if rows>MAX_ROWS+1||cells>MAX_CELLS{return Err("CSV row/cell limit exceeded".into())}cols=1;state=0;continue;}
 match state{0=>{state=if c==b'"'{2}else{1};},3=>return Err("Malformed CSV: text after closing quote".into()),_=>{}}
 }
 if state==2{return Err("Malformed CSV: unclosed quote".into())}
 if rows==0{width=cols}
 if !text.ends_with(['\r','\n'])&&(rows+1>MAX_ROWS+1||cells+cols>MAX_CELLS){return Err("CSV row/cell limit exceeded".into())}
 Ok(width)
}
fn delimiter(text:&str)->u8{
 let first=text.split('\n').next().unwrap_or("");
 let mut best=(1,b',');
 for d in [b',',b';',b'\t']{
 if let Ok(width)=preflight(first,d,None){if (width,d)>best&&width>1{best=(width,d)}}
 }best.1
}
pub fn load(path:&Path,cancel:Option<&AtomicBool>)->Res<Log>{
 if !std::fs::metadata(path).map_err(|e|e.to_string())?.is_file(){return Err("Select ordinary file".into())}
 let f=File::open(path).map_err(|e|e.to_string())?;
 if !f.metadata().map_err(|e|e.to_string())?.is_file(){return Err("Select regular file".into())}
 let mut bytes=vec![];f.take((MAX_BYTES+1) as u64).read_to_end(&mut bytes).map_err(|e|e.to_string())?;
 if bytes.len()>MAX_BYTES{return Err("CSV exceeds 32 MiB".into())}check(cancel)?;parse(&decode(&bytes)?,cancel)
}
pub fn parse(text:&str,cancel:Option<&AtomicBool>)->Res<Log>{
 if text.len()>MAX_BYTES*3||text.contains('\0'){return Err("CSV exceeds text limit".into())}
 let d=delimiter(text);preflight(text,d,cancel)?;
 let mut reader=csv::ReaderBuilder::new().delimiter(d).has_headers(false).flexible(true).from_reader(text.as_bytes());
 let mut records=reader.records();let cols=records.next().ok_or("No columns")?.map_err(|e|e.to_string())?;
 if cols.is_empty()||cols.len()>MAX_COLS{return Err("Invalid column count".into())}
 let columns=cols.iter().map(str::to_owned).collect::<Vec<_>>();let mut rows=vec![];
 for (n,result) in records.enumerate(){
 check(cancel)?;let i=n+2;
 if i>MAX_ROWS+1||i*columns.len()>MAX_CELLS{return Err("CSV row/cell limit exceeded".into())}
 let record=result.map_err(|e|e.to_string())?;
 if record.iter().all(|v|v.trim().is_empty()){continue}
 if record.len()!=columns.len(){return Err(format!("Incorrect width at row {i}"))}
 rows.push((i,record.iter().map(str::to_owned).collect()));
 }
 if rows.is_empty(){return Err("No frame rows".into())}Ok(Log{columns,rows})
}
fn number(s:&str)->Option<f64>{let s=s.trim().replace(',',".");let v=s.parse::<f64>().ok()?;v.is_finite().then_some(v)}
fn factor(u:&str)->Res<f64>{match u{"ms"=>Ok(1.),"us"=>Ok(0.001),"s"=>Ok(1000.),_=>Err("Choose ms, us or s".into())}}
pub fn analyze(log:&Log,frame:usize,time:Option<usize>,unit:&str,time_unit:&str,spike:f64,cancel:Option<&AtomicBool>)->Res<Value>{
 let u=factor(unit)?;let tu=factor(time_unit)?;
 if frame==0||frame>log.columns.len()||time.is_some_and(|t|t==0||t==frame||t>log.columns.len())||!spike.is_finite()||spike<=0.||spike>100000.{return Err("Invalid options".into())}
 let mut valid=vec![];let mut series=vec![];let mut missing=0;let mut bad_time=0;let mut start=None;let mut previous=None;let mut spikes=0;
 for (i,row) in &log.rows{
 check(cancel)?;
 let v=number(&row[frame-1]).map(|v|v*u);
 let mut offset=None;
 if let Some(t)=time{
 if let Some(t)=number(&row[t-1]).map(|t|t*tu/1000.).filter(|t|t.is_finite()){
 if previous.is_some_and(|p|t<p){return Err(format!("Time decreases at row {i}; split/reset logs"))}
 let s=*start.get_or_insert(t);previous=Some(t);offset=Some(t-s);
 }else{bad_time+=1}
 }else{offset=Some(valid.len() as f64)}
 let Some(v)=v.filter(|v|*v>0.&&*v<=100000.)else{missing+=1;continue};
 valid.push(v);if v>=spike{spikes+=1;}if let Some(x)=offset{if !x.is_finite(){return Err("Timestamp span too large".into())}series.push((x,v));}
 }
 if valid.is_empty(){return Err("No valid positive frame times".into())}
 valid.sort_by(f64::total_cmp);let n=valid.len();let tail=n.div_ceil(100);
 // Stable compensated sum for finite bounded positive samples.
 fn mean(v:&[f64])->f64{let mut sum=0.;let mut c=0.;for x in v{let y=x-c;let t=sum+y;c=(t-sum)-y;sum=t;}sum/v.len() as f64}
 let average=mean(&valid);let fps=1000./average;let low=1000./mean(&valid[n-tail..]);if !fps.is_finite()||!low.is_finite(){return Err("Frame times too small for finite throughput".into())}
 let percentile=|p:usize|valid[(p*n).div_ceil(100)-1];
 let edges=[4.,8.,12.,16.667,25.,33.333,50.,100.,250.,1000.];let mut hist=[0usize;11];
 for &v in &valid{hist[edges.partition_point(|e|*e<=v)]+=1;}
 let span=series.last().map(|x|x.0).unwrap_or(0.);let mut bins=[None::<(f64,f64,usize)>;120];
 for &(x,v) in &series{let bucket=if span>0.{((x/span*120.) as usize).min(119)}else{0};let (lo,hi,count)=bins[bucket].unwrap_or((v,v,0));bins[bucket]=Some((lo.min(v),hi.max(v),count+1));}
 let bins:Vec<_>=bins.into_iter().enumerate().filter_map(|(i,b)|b.map(|(lo,hi,n)|json!({"index":i,"min_ms":lo,"max_ms":hi,"samples":n}))).collect();
 Ok(json!({"schema":1,"frames":n,"invalid_frames":missing,"invalid_timestamps":bad_time,"mean_ms":average,"p50_ms":percentile(50),"p95_ms":percentile(95),"p99_ms":percentile(99),"peak_ms":valid[n-1],"average_fps":fps,"one_percent_low_fps":low,"slow_frame_count":tail,"spike_threshold_ms":spike,"spikes":spikes,"histogram_edges_ms":edges,"histogram_counts":hist,"axis":if time.is_some(){"relative_seconds"}else{"valid_frame_index"},"axis_span":span,"plotted_samples":series.len(),"bins":bins,"caveat":"Sampled selected frames only. Average throughput = 1000/mean ms; 1%-low estimate = 1000/mean of slowest ceil(1% of valid frames)."}))
}
pub fn compare(a:Value,b:Value)->Res<Value>{
 if a["spike_threshold_ms"]!=b["spike_threshold_ms"]{return Err("Use same spike threshold".into())}
 let mut delta=json!({});for k in ["mean_ms","p50_ms","p95_ms","p99_ms","average_fps","one_percent_low_fps"]{let x=a[k].as_f64().ok_or("Invalid report")?;let y=b[k].as_f64().ok_or("Invalid report")?;delta[k]=json!(y-x);}
 Ok(json!({"schema":1,"a":a,"b":b,"b_minus_a":delta,"note":"Descriptive comparison only; workload and recording configuration must be comparable."}))
}
pub fn write_report(path:&Path,report:&Value)->Res<()>{
 let bytes=serde_json::to_vec_pretty(report).map_err(|e|e.to_string())?;
 OpenOptions::new().write(true).create_new(true).open(path).and_then(|mut f|f.write_all(&bytes)).map_err(|e|e.to_string())
}
