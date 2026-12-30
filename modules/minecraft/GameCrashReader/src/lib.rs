mod rules;use rules::RULES;use regex::RegexSet;use serde_json::{json,Value};use std::{path::Path,fs::{OpenOptions,Metadata,symlink_metadata},io::Read,collections::BTreeMap,sync::OnceLock};
pub const MAX_BYTES:usize=2*1024*1024;pub const MAX_FINDINGS:usize=300;pub type Res<T>=Result<T,String>;
fn regular(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
pub fn read_log(path:&Path)->Res<String>{
 let raw=path.to_string_lossy();if raw.starts_with("\\\\")||raw.starts_with("//"){return Err("Remote paths unsupported".into())}
 let before=symlink_metadata(path).map_err(|_|"Unable to read selected file")?;if !regular(&before)||before.len()>MAX_BYTES as u64{return Err("Select regular local file up to 2 MiB".into())}
 let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}
 let f=opts.open(path).map_err(|_|"Unable to read selected file")?;let m=f.metadata().map_err(|_|"Metadata unavailable")?;if !regular(&m)||m.len()!=before.len()||m.modified().ok()!=before.modified().ok(){return Err("Input changed before reading".into())}
 let mut b=vec![];(&f).take((MAX_BYTES+1)as u64).read_to_end(&mut b).map_err(|_|"Unable to read selected file")?;let after=f.metadata().map_err(|_|"Metadata unavailable")?;
 if b.len()>MAX_BYTES||after.len()!=m.len()||after.modified().ok()!=m.modified().ok(){return Err("Input size limit or changed during read".into())}if b.contains(&0){return Err("Input appears binary; use plain UTF-8".into())}
 let t=String::from_utf8(b).map_err(|_|"Select plain UTF-8 text")?;Ok(t.strip_prefix('\u{feff}').unwrap_or(&t).to_owned())
}
fn lines(text:&str)->Vec<&str>{let mut out=vec![];let mut i=0;let mut iter=text.char_indices().peekable();while let Some((pos,c))=iter.next(){if matches!(c,'\n'|'\r'|'\u{b}'|'\u{c}'|'\u{1c}'|'\u{1d}'|'\u{1e}'|'\u{85}'|'\u{2028}'|'\u{2029}'){out.push(&text[i..pos]);i=pos+c.len_utf8();if c=='\r'&&iter.peek().is_some_and(|(_,c)|*c=='\n'){iter.next();i+=1}}}if i<text.len(){out.push(&text[i..])}out}
pub fn analyze(text:&str)->Res<Value>{
 if text.len()>MAX_BYTES{return Err("Input exceeds 2 MiB".into())}
 static SET:OnceLock<RegexSet>=OnceLock::new();let set=SET.get_or_init(||RegexSet::new(RULES.iter().map(|(_,r,_,_)|format!("(?i){r}"))).expect("fixed patterns"));
 let mut counts=BTreeMap::new();let mut findings=vec![];let mut omitted=0;let lines=lines(text);
 for(i,line)in lines.iter().enumerate(){if line.is_empty(){continue}for n in set.matches(line).iter(){let(cat,_,context,step)=RULES[n];*counts.entry(cat).or_insert(0)+=1;if findings.len()<MAX_FINDINGS{findings.push(json!({"line":i+1,"category":cat,"context":context,"next_step":step}))}else{omitted+=1}}}
 Ok(json!({"line_count":lines.len(),"findings_count":findings.len(),"omitted_findings":omitted,"category_counts":counts,"findings":findings,"notice":"Pattern matches are evidence, not proof of cause. No raw log content, source path or player identity is included."}))
}
pub fn render(r:&Value)->String{let mut s=format!("{} markers | {} lines | {} omitted\n",r["findings_count"],r["line_count"],r["omitted_findings"]);if let Some(a)=r["findings"].as_array(){for f in a{s.push_str(&format!("Line {} | {} | {}\n  {}\n",f["line"],f["category"].as_str().unwrap_or(""),f["context"].as_str().unwrap_or(""),f["next_step"].as_str().unwrap_or("")))}}s.push_str(r["notice"].as_str().unwrap_or(""));s.push('\n');s}
