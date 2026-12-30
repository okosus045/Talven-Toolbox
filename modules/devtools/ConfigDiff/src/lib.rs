#[allow(dead_code)]mod parser;use parser::{Kind,Node,Limits,parse_with};
use num_bigint::BigInt;use serde::Serialize;use serde_json::{json,Value};use regex::Regex;
use std::{collections::{BTreeMap,BTreeSet,HashSet},path::Path,fs::{OpenOptions,symlink_metadata},io::{Read,Write},sync::{OnceLock,atomic::{AtomicBool,Ordering}}};
pub const MAX_BYTES:usize=1024*1024;pub const MAX_DEPTH:usize=64;pub const MAX_NODES:usize=50000;pub const MAX_CHANGES:usize=10000;
pub type Res<T>=Result<T,std::string::String>;
#[derive(Clone,Debug)]pub enum NodeValue{Null,Bool(bool),Integer(BigInt),Float(f64),String(std::string::String),Object(BTreeMap<std::string::String,NodeValue>),Array(Vec<NodeValue>),DateTime(std::string::String),Date(std::string::String),Time(std::string::String)}
use NodeValue::*;
fn from_json(n:Node)->Res<NodeValue>{Ok(match n.kind{Kind::Null=>Null,Kind::Bool(v)=>Bool(v),Kind::String(v)=>String(std::string::String::from_utf16(&v).map_err(|_|"Unsupported surrogate string")?),Kind::Number(v)=>{
 if v.contains(['.','e','E']){Float(v.parse::<f64>().map_err(|_|"Invalid JSON number")?)}else{Integer(v.parse::<BigInt>().map_err(|_|"Invalid JSON integer")?)}},
 Kind::Array(a)=>Array(a.into_iter().map(from_json).collect::<Res<_>>()?),
 Kind::Object(o)=>Object(o.into_iter().map(|m|Ok((std::string::String::from_utf16(&m.key).map_err(|_|"Unsupported surrogate property")?,from_json(m.node)?))).collect::<Res<_>>()?)})}
fn from_toml(n:toml::Value)->NodeValue{match n{toml::Value::String(s)=>String(s),toml::Value::Integer(i)=>Integer(BigInt::from(i)),toml::Value::Float(f)=>Float(f),toml::Value::Boolean(b)=>Bool(b),toml::Value::Datetime(d)=>{let mut s=d.to_string();if s.ends_with('Z'){s.pop();s.push_str("+00:00")}if d.date.is_some()&&d.time.is_some(){DateTime(s)}else if d.date.is_some(){Date(s)}else{Time(s)}},toml::Value::Array(a)=>Array(a.into_iter().map(from_toml).collect()),toml::Value::Table(t)=>Object(t.into_iter().map(|(k,v)|(k,from_toml(v))).collect())}}
fn parse_ini(text:&str)->Res<NodeValue>{
 if text.contains("__configdiff_no_default_section__"){return Err("INI reserved section name".into())}
 let mut sections=BTreeMap::<std::string::String,NodeValue>::new();let mut section=None::<std::string::String>;let mut last=None::<(std::string::String,usize)>;let mut pending_blank=0;
 for raw in text.lines(){let t=raw.trim();let indent=raw.len()-raw.trim_start().len();if t.is_empty(){pending_blank+=1;continue}if t.starts_with(['#',';']){continue}
 if let Some((key,prior_indent))=&last{if indent>*prior_indent{
 if let Some(Object(map))=section.as_ref().and_then(|s|sections.get_mut(s)){if let Some(String(v))=map.get_mut(key){for _ in 0..=pending_blank{v.push('\n')}v.push_str(t);pending_blank=0;continue}}
 }}
 pending_blank=0;
 if t.starts_with('['){let Some(end)=t.find(']')else{return Err("Invalid INI structure".into())};let s=&t[1..end];if s.is_empty()||sections.contains_key(s)||!t[end+1..].trim().is_empty(){return Err("Invalid or duplicate INI section".into())}
 sections.insert(s.into(),Object(BTreeMap::new()));section=Some(s.into());last=None;continue}
 let Some(Object(map))=section.as_ref().and_then(|s|sections.get_mut(s))else{return Err("INI option requires section".into())};let Some(pos)=t.find(['=',':'])else{return Err("Invalid INI option".into())};let key=t[..pos].trim();if key.is_empty()||map.contains_key(key){return Err("Invalid or duplicate INI option".into())}map.insert(key.into(),String(t[pos+1..].trim().into()));last=Some((key.into(),indent));
 }Ok(Object(sections))
}
fn validate(n:&NodeValue)->Res<()>{let mut stack=vec![(n,0)];let mut visited=0;while let Some((n,d))=stack.pop(){visited+=1;if visited>MAX_NODES||d>MAX_DEPTH{return Err("Config exceeds node/depth limits".into())}match n{Object(o)=>for(k,v)in o{if k.chars().count()>1024{return Err("Config property name exceeds bound".into())}stack.push((v,d+1));},Array(a)=>stack.extend(a.iter().map(|v|(v,d+1))),_=>{}}if stack.len()+visited>MAX_NODES{return Err("Config exceeds node limit".into())}}Ok(())}
pub fn parse_text(text:&str,fmt:&str)->Res<NodeValue>{
 if text.len()>MAX_BYTES{return Err("Config exceeds 1 MiB".into())}
 let r=match fmt{
 "json"=>{let d=parse_with(text,Limits{bytes:MAX_BYTES,depth:MAX_DEPTH,nodes:MAX_NODES,number:4096},None)?;
 if d.report["valid"]!=true{if d.report["duplicate_keys"].as_u64().unwrap_or(0)>0{return Err("JSON contains a duplicate property".into())}if d.report["complete"]==false{return Err("Config exceeds node/depth/token limits".into())}let issue=&d.report["issues"][0];return Err(format!("Invalid JSON at line {}, column {}.",issue["line"],issue["column"]))}from_json(d.root.unwrap())?},
 "toml"=>from_toml(text.parse::<toml::Value>().map_err(|_|"Invalid or unsupported TOML structure")?),
 "ini"=>parse_ini(text)?,
 _=>return Err("Unsupported format".into())};validate(&r)?;Ok(r)
}
fn local(p:&Path)->Res<()>{let s=p.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Network/UNC path not supported".into())}else{Ok(())}}
fn regular(m:&std::fs::Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
pub fn load_config(p:&Path,fmt:Option<&str>)->Res<(std::string::String,NodeValue)>{
 local(p)?;let kind=if let Some(k)=fmt{k.to_owned()}else{match p.extension().and_then(|s|s.to_str()).unwrap_or("").to_ascii_lowercase().as_str(){"json"=>"json","toml"=>"toml","ini"|"cfg"|"conf"=>"ini",_=>return Err("Unknown extension; choose format explicitly".into())}.into()};
 let m=symlink_metadata(p).map_err(|_|"Input unavailable")?;if !regular(&m)||m.len()>MAX_BYTES as u64{return Err("Select ordinary local config ≤1 MiB".into())}
 let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}
 let f=opts.open(p).map_err(|_|"Could not read selected configuration")?;let before=f.metadata().map_err(|_|"Metadata unavailable")?;if !regular(&before)||before.len()!=m.len()||before.modified().ok()!=m.modified().ok(){return Err("Config changed before reading".into())}
 let mut b=vec![];(&f).take((MAX_BYTES+1)as u64).read_to_end(&mut b).map_err(|_|"Config read failed")?;let after=f.metadata().map_err(|_|"Metadata unavailable")?;
 if b.len()>MAX_BYTES||before.len()!=after.len()||before.modified().ok()!=after.modified().ok(){return Err("Config changed during reading or size limit exceeded".into())}
 let t=std::string::String::from_utf8(b).map_err(|_|"Config is not valid UTF-8")?;let t=t.strip_prefix('\u{feff}').unwrap_or(&t);Ok((kind.clone(),parse_text(t,&kind)?))
}
struct Patterns{camel:Regex,tokens:Regex,secret:Vec<Regex>,control:Regex}
fn p()->&'static Patterns{static P:OnceLock<Patterns>=OnceLock::new();P.get_or_init(||{let r=|s|Regex::new(s).unwrap();Patterns{camel:r(r"([a-z0-9])([A-Z])"),tokens:r(r"[\p{L}\p{N}]+"),control:r(r"[\p{C}\p{Zl}\p{Zp}]"),secret:vec![
 r(r"(?i)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),r(r"(?i)\b(?:Bearer|Basic)\s+[A-Za-z0-9+/_.=-]{8,}"),r(r"(?i)\b[A-Za-z][A-Za-z0-9+.-]*://[^/\s?#@:]{1,2048}:[^/\s?#@]{1,2048}@"),r(r"(?i)(?:[?&;\s]|^)(?:password|passwd|pwd|token|secret|api[_-]?key|access[_-]?key|credential|authorization)\s*="),
 r(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),r(r"(?i)\b(?:ghp_|gho_|ghu_|ghs_|github_pat_|glpat-|xox[baprs]-|sk-(?:proj-)?)[A-Za-z0-9_-]{12,}"),r(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
 ]}})}
const TOKENS:&str="password passwd pwd passphrase secret token authorization credential credentials cookie cookies sessionkey sessionid apikey accesskey privatekey auth bearer jwt dsn signature pass session key pin otp secrets tokens passwords пароль пароли секрет токен ключ авторизация куки сессия пин";
const COMPOUND:&str="apikey apiaccesskey accesstoken refreshtoken idtoken clientsecret clientidsecret privatekey sshkey sessionkey sessionid accesskey accesskeyid secretaccesskey connectionstring databaseurl dburl redisurl smtpurl proxyurl webhookurl signingkey encryptionkey decryptionkey cookiekey authkey authtoken webhooktoken passwordhash";
fn secret_key(k:&str)->bool{let s=p().camel.replace_all(k,"$1 $2").to_lowercase();let tokens:Vec<_>=p().tokens.find_iter(&s).map(|m|m.as_str()).collect();let compact=tokens.join("");tokens.iter().any(|t|TOKENS.split_whitespace().any(|x|x==*t))||COMPOUND.split_whitespace().any(|x|compact==x||(x.len()>=6&&compact.ends_with(x)))}
fn secret_value(s:&str)->bool{p().secret.iter().any(|re|re.is_match(s))}
fn sensitive(n:&NodeValue,masked:bool,found:&mut HashSet<std::string::String>){match n{Object(o)=>for(k,v)in o{sensitive(v,masked||secret_key(k)||secret_value(k),found)},Array(a)=>for v in a{sensitive(v,masked,found)},String(s) if masked||secret_value(s)=>{found.insert(s.clone());},_=>{}}}
fn same(a:Option<&NodeValue>,b:Option<&NodeValue>)->bool{match(a,b){
(None,None)=>true,(Some(Null),Some(Null))=>true,(Some(Bool(a)),Some(Bool(b)))=>a==b,(Some(Integer(a)),Some(Integer(b)))=>a==b,(Some(Float(a)),Some(Float(b)))=>a==b||a.is_nan()&&b.is_nan(),
(Some(String(a)),Some(String(b)))|(Some(DateTime(a)),Some(DateTime(b)))|(Some(Date(a)),Some(Date(b)))|(Some(Time(a)),Some(Time(b)))=>a==b,
(Some(Object(a)),Some(Object(b)))=>a.len()==b.len()&&a.iter().all(|(k,v)|same(Some(v),b.get(k))),
(Some(Array(a)),Some(Array(b)))=>a.len()==b.len()&&a.iter().zip(b).all(|(a,b)|same(Some(a),Some(b))),_=>false}}
fn typename(v:Option<&NodeValue>)->&'static str{match v{None=>"missing",Some(Null)=>"null",Some(Bool(_))=>"boolean",Some(Integer(_))=>"integer",Some(Float(_))=>"float",Some(String(_))=>"string",Some(Object(_))=>"object",Some(Array(_))=>"array",Some(DateTime(_))=>"datetime",Some(Date(_))=>"date",Some(Time(_))=>"time"}}
fn safe(s:&str)->std::string::String{p().control.replace_all(s,|c:&regex::Captures|c[0].chars().map(|x|format!("\\u{:04x}",x as u32)).collect::<Vec<_>>().join("")).into_owned()}
fn clip(s:&str,n:usize)->std::string::String{let mut t=s.chars().take(n).collect::<std::string::String>();if s.chars().count()>n{t.push('…')}t}
fn preview(v:Option<&NodeValue>,masked:bool)->Option<std::string::String>{v.map(|v|if masked{"<redacted>".into()}else{let s=match v{
 Object(o)=>format!("<object: {} properties>",o.len()),Array(a)=>format!("<array: {} items>",a.len()),String(s)=>serde_json::to_string(&s.chars().take(181).collect::<std::string::String>()).unwrap_or_default(),Bool(b)=>b.to_string(),Integer(i)=>i.to_string(),Float(f)=>f.to_string(),Null=>"null".into(),DateTime(s)|Date(s)|Time(s)=>s.clone()};clip(&safe(&s),180)})}
#[derive(Clone)]enum Part{Key(std::string::String),Index(usize)}
fn pointer(parts:&[Part],sensitive:&HashSet<std::string::String>)->std::string::String{let mut pth=std::string::String::new();for part in parts{pth.push('/');match part{Part::Index(i)=>pth.push_str(&i.to_string()),Part::Key(k)=>{if secret_value(k)||sensitive.contains(k){pth.push_str("<redacted-key>")}else{pth.push_str(&safe(k).replace('~',"~0").replace('/',"~1"))}}}}
 if pth.chars().count()>2048{let a=pth.chars().take(1000).collect::<std::string::String>();let b=pth.chars().rev().take(1000).collect::<Vec<_>>().into_iter().rev().collect::<std::string::String>();format!("{a}/<path clipped>/{b}")}else{pth}}
#[derive(Serialize,Default)]struct Report{old_format:std::string::String,new_format:std::string::String,changes:Vec<Value>,added:usize,removed:usize,changed:usize,redacted:usize,truncated:bool,cancelled:bool,notes:Vec<&'static str>}
struct Walk<'a>{r:Report,secret:HashSet<std::string::String>,cap:usize,paths_only:bool,cancel:Option<&'a AtomicBool>}
impl Walk<'_>{
 fn add(&mut self,path:&[Part],a:Option<&NodeValue>,b:Option<&NodeValue>,masked:bool){
 let kind=if a.is_none(){self.r.added+=1;"added"}else if b.is_none(){self.r.removed+=1;"removed"}else{self.r.changed+=1;"changed"};let masked=masked||self.paths_only;if masked{self.r.redacted+=1}
 if self.r.changes.len()<self.cap{self.r.changes.push(json!({"path":pointer(path,&self.secret),"kind":kind,"before_type":typename(a),"after_type":typename(b),"before":preview(a,masked),"after":preview(b,masked),"redacted":masked}))}else{self.r.truncated=true}
 }
 fn walk(&mut self,path:&mut Vec<Part>,a:Option<&NodeValue>,b:Option<&NodeValue>){
 if self.r.cancelled||self.cancel.is_some_and(|c|c.load(Ordering::Relaxed)){self.r.cancelled=true;return}
 let masked=matches!(path.last(),Some(Part::Key(k)) if secret_key(k)||secret_value(k)||self.secret.contains(k));
 if masked{if !same(a,b){self.add(path,a,b,true)}return}
 match (a,b){
 (Some(Object(a)),Some(Object(b)))=>{let keys:BTreeSet<_>=a.keys().chain(b.keys()).collect();for k in keys{path.push(Part::Key(k.clone()));self.walk(path,a.get(k),b.get(k));path.pop();}},
 (Some(Array(a)),Some(Array(b)))=>for i in 0..a.len().max(b.len()){path.push(Part::Index(i));self.walk(path,a.get(i),b.get(i));path.pop();},
 (None,Some(Object(o)))|(Some(Object(o)),None) if !o.is_empty()=>for(k,v)in o{path.push(Part::Key(k.clone()));self.walk(path,a.map(|_|v),b.map(|_|v));path.pop();},
 (None,Some(Array(o)))|(Some(Array(o)),None) if !o.is_empty()=>for(i,v)in o.iter().enumerate(){path.push(Part::Index(i));self.walk(path,a.map(|_|v),b.map(|_|v));path.pop();},
 _=>if !same(a,b){let mask=|x:Option<&NodeValue>|matches!(x,Some(String(s)) if secret_value(s)||self.secret.contains(s));self.add(path,a,b,mask(a)||mask(b))}
 }
 }
}
pub fn diff(a:&NodeValue,b:&NodeValue,old:&str,new:&str,cap:usize,paths_only:bool,cancel:Option<&AtomicBool>)->Res<Value>{
 if !(1..=100000).contains(&cap){return Err("Change row limit outside supported range".into())}validate(a)?;validate(b)?;
 let mut secret=HashSet::new();sensitive(a,false,&mut secret);sensitive(b,false,&mut secret);
 let mut r=Report{old_format:old.into(),new_format:new.into(),notes:vec!["Paths use JSON Pointer escaping; root is empty. Long paths and controls clipped/escaped.","Arrays compared by index, not identity.","Secret-like paths and credential-looking values masked. No unmask.","Redaction is heuristic; paths can be sensitive. Review before sharing."],..Default::default()};if paths_only{r.notes.push("Paths-only masks every value preview.")}
 let mut w=Walk{r,secret,cap,paths_only,cancel};w.walk(&mut vec![],Some(a),Some(b));serde_json::to_value(w.r).map_err(|_|"Report serialization failed".into())
}
pub fn compare_files(a:&Path,b:&Path,af:Option<&str>,bf:Option<&str>,cap:usize,paths_only:bool,cancel:Option<&AtomicBool>)->Res<Value>{let(af,a)=load_config(a,af)?;let(bf,b)=load_config(b,bf)?;diff(&a,&b,&af,&bf,cap,paths_only,cancel)}
pub fn format_report(r:&Value)->std::string::String{let mut s=format!("{} → {}\nAdded: {} · Removed: {} · Changed: {} · Redacted: {}\n",r["old_format"],r["new_format"],r["added"],r["removed"],r["changed"],r["redacted"]);if let Some(a)=r["changes"].as_array(){for c in a{s.push_str(&format!("[{}] {}\n  Before ({}): {}\n  After ({}): {}\n",c["kind"],c["path"],c["before_type"],c["before"],c["after_type"],c["after"]));}}for k in ["truncated","cancelled"]{if r[k]==true{s.push_str(&format!("WARNING: {k}\n"))}}s.push_str("Redaction is heuristic; review before sharing.\n");s}
pub fn save_report(p:&Path,v:&Value)->Res<()>{local(p)?;let b=serde_json::to_vec_pretty(v).map_err(|_|"Report serialization failed")?;let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(p).and_then(|mut f|f.write_all(&b)).map_err(|_|"Could not create new report; choose unused filename".into())}
