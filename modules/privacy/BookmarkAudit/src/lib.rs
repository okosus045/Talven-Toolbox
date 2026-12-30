use regex::Regex;use serde_json::{json,Value};use std::{collections::{BTreeMap,HashMap},path::Path,fs::{OpenOptions,Metadata,symlink_metadata},io::{Read,Write},sync::{OnceLock,atomic::{AtomicBool,Ordering}},net::Ipv6Addr};
pub const MAX_FILE:usize=4*1024*1024;pub const MAX_ROWS:usize=5000;pub const MAX_FOLDERS:usize=5000;pub const MAX_DEPTH:usize=64;pub const MAX_URL:usize=4096;pub const MAX_TITLE:usize=300;pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]pub struct Bookmark{pub title:String,pub url:String,pub folders:Vec<String>,pub hints:Vec<&'static str>,pub duplicate_key:Option<String>}
#[derive(Clone,Debug)]pub struct Audit{pub bookmarks:Vec<Bookmark>,pub folder_count:usize,pub deepest_folder:usize,pub status:&'static str,pub skipped:BTreeMap<&'static str,usize>,pub recognized:bool}
impl Default for Audit{fn default()->Self{Self{bookmarks:vec![],folder_count:0,deepest_folder:0,status:"complete",skipped:BTreeMap::new(),recognized:false}}}
impl Audit{
 fn count(&mut self,k:&'static str){*self.skipped.entry(k).or_default()+=1;}
 pub fn duplicate_counts(&self)->HashMap<&str,usize>{let mut c=HashMap::new();for b in &self.bookmarks{if let Some(k)=&b.duplicate_key{*c.entry(k.as_str()).or_default()+=1}}c}
 pub fn report(&self)->Value{let mut titles=HashMap::<&str,usize>::new();let mut hints=BTreeMap::new();for b in &self.bookmarks{if !b.title.trim().is_empty(){*titles.entry(&b.title).or_default()+=1}for h in &b.hints{*hints.entry(*h).or_insert(0)+=1}}
 let mut sizes:Vec<_>=self.duplicate_counts().into_values().filter(|n|*n>1).collect();sizes.sort_unstable_by(|a,b|b.cmp(a));let nonempty:usize=titles.values().sum();json!({"format":1,"status":self.status,"recognized_netscape":self.recognized,"bookmark_count":self.bookmarks.len(),"folder_count":self.folder_count,"deepest_folder":self.deepest_folder,"nonempty_titles":nonempty,"unique_nonempty_titles":titles.len(),"missing_titles":self.bookmarks.len()-nonempty,"duplicate_title_groups":titles.values().filter(|n|**n>1).count(),"duplicate_url_groups":sizes.len(),"duplicate_url_members":sizes.iter().sum::<usize>(),"duplicate_url_extra_rows":sizes.iter().map(|n|n-1).sum::<usize>(),"duplicate_group_sizes":sizes,"structure_hints":hints,"skipped":self.skipped})}
}
struct Patterns{scheme:Regex,control:Regex,host:Regex,tag:Regex,attr:Regex}
fn p()->&'static Patterns{static P:OnceLock<Patterns>=OnceLock::new();P.get_or_init(||{let r=|s|Regex::new(s).unwrap();Patterns{scheme:r(r"^[A-Za-z][A-Za-z0-9+.-]*:"),control:r(r"[\p{Cc}\p{Cf}]"),host:r(r"^[A-Za-z0-9._-]+$"),tag:r(r"(?i)^\s*(/?)([a-z][a-z0-9:-]*)"),attr:r(r#"(?i)([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?"#)}})}
pub fn terminal_text(s:&str)->String{p().control.replace_all(s,|c:&regex::Captures|c[0].chars().map(|c|format!("\\u{:04x}",c as u32)).collect::<Vec<_>>().join("")).into_owned()}
pub fn analyze_url(url:&str)->(Vec<&'static str>,Option<String>){
 if url.is_empty(){return(vec!["missing_url"],None)}if p().control.is_match(url)||url.chars().any(char::is_whitespace){return(vec!["whitespace_or_control"],None)}
 let Some(m)=p().scheme.find(url)else{return(vec!["relative_or_missing_scheme"],None)};let scheme=url[..m.end()-1].to_ascii_lowercase();if !matches!(scheme.as_str(),"http"|"https"){return(vec!["non_http_scheme"],None)}
 let mut hints=vec![];if scheme=="http"{hints.push("http_plaintext_scheme")}
 let malformed=|mut h:Vec<&'static str>|{h.push("malformed_url");(h,None)};let unusual=|mut h:Vec<&'static str>|{h.push("unusual_authority");(h,None)};
 let Some(tail)=url[m.end()..].strip_prefix("//")else{return malformed(hints)};let i=tail.find(['/','?','#']).unwrap_or(tail.len());let authority=&tail[..i];let path=&tail[i..];if authority.is_empty(){return malformed(hints)}
 let (userinfo,hostport)=authority.rsplit_once('@').map_or((false,authority),|(_,hp)|(true,hp));if userinfo{hints.push("userinfo_present")}
 if hostport.is_empty(){return malformed(hints)}if url.contains('\\')||hostport.ends_with(':'){return unusual(hints)}
 let(bracket,hostname,port)=if let Some(s)=hostport.strip_prefix('['){
 let Some(end)=s.find(']')else{return malformed(hints)};let name=&s[..end];let suffix=&s[end+1..];if name.contains('%'){return unusual(hints)}if name.parse::<Ipv6Addr>().is_err(){return malformed(hints)}let port=if suffix.is_empty(){None}else if let Some(p)=suffix.strip_prefix(':'){Some(p)}else{return unusual(hints)};(true,name,port)
 }else{if hostport.contains(['[',']']){return malformed(hints)}let(h,p)=hostport.split_once(':').map_or((hostport,None),|(h,p)|(h,Some(p)));(false,h,p)};
 if hostname.is_empty(){return malformed(hints)}if hostname.contains('%'){return unusual(hints)}
 let port=if let Some(v)=port{if v.is_empty()||!v.bytes().all(|c|c.is_ascii_digit()){return malformed(hints)}match v.parse::<u16>(){Ok(n)=>Some(n),Err(_)=>return malformed(hints)}}else{None};
 if hostname.split('.').any(|p|p.to_ascii_lowercase().starts_with("xn--")){hints.push("punycode_hostname")}
 if !hostname.is_ascii(){hints.push("non_ascii_hostname")}else if !bracket&&!p().host.is_match(hostname){return unusual(hints)}
 if userinfo||!hostname.is_ascii(){return(hints,Some(format!("exact:{url}")))}
 let mut host=if bracket{format!("[{}]",hostname.to_ascii_lowercase())}else{hostname.to_ascii_lowercase()};
 if let Some(n)=port{if !(scheme=="http"&&n==80||scheme=="https"&&n==443){host.push(':');host.push_str(&n.to_string())}}
 let suffix=if path.is_empty(){"/".into()}else if path.starts_with(['?','#']){format!("/{path}")}else{path.to_owned()};(hints,Some(format!("{scheme}://{host}{suffix}")))
}
struct Parser{r:Audit,stack:Vec<Option<String>>,pending:Option<String>,capture:Option<&'static str>,title:String,nchars:usize,url:Option<String>,bad:bool,ignored:Vec<String>}
impl Parser{
 fn new()->Self{Self{r:Audit::default(),stack:vec![],pending:None,capture:None,title:String::new(),nchars:0,url:None,bad:false,ignored:vec![]}}
 fn reset(&mut self){self.capture=None;self.title.clear();self.nchars=0;self.url=None;self.bad=false;}
 fn data(&mut self,s:&str){if self.capture.is_some()&&self.ignored.is_empty(){let s=html_escape::decode_html_entities(s);let remaining=MAX_TITLE-self.nchars;let piece:String=s.chars().take(remaining).collect();let n=piece.chars().count();self.title.push_str(&piece);self.nchars+=n;if s.chars().count()>remaining{self.r.count("truncated_title_chunks")}}}
 fn start(&mut self,tag:&str,tail:&str)->bool{
 let ign=["script","style","iframe","object","template"].contains(&tag);if !self.ignored.is_empty(){if ign{if self.ignored.len()>=MAX_DEPTH{self.r.status="depth_limit";return false}self.ignored.push(tag.into());}return true}
 if ign{self.ignored.push(tag.into());return true}
 match tag{
 "a"|"h3" if self.r.recognized=>{if self.capture.is_some(){self.r.count("unfinished_element");self.reset()}if tag=="a"{self.pending=None;self.capture=Some("a");let mut hrefs=0;for a in p().attr.captures_iter(tail){if a[1].eq_ignore_ascii_case("href"){hrefs+=1;let value=(2..=4).find_map(|i|a.get(i).map(|m|html_escape::decode_html_entities(m.as_str()).into_owned()));if value.as_ref().is_none_or(|s|s.chars().count()>MAX_URL){self.bad=true}else{self.url=value}}}if hrefs!=1{self.bad=true}}
 else{self.capture=Some("h3")}},
 "dt"=>self.pending=None,
 "dl"=>{if self.stack.len()>=MAX_DEPTH{self.r.status="depth_limit";return false}self.stack.push(self.pending.take());self.r.deepest_folder=self.r.deepest_folder.max(self.stack.iter().filter(|v|v.is_some()).count());},_=>{}
 }true
 }
 fn end(&mut self,tag:&str)->bool{
 if let Some(t)=self.ignored.last(){if t==tag{self.ignored.pop();}return true}
 if self.capture==Some(tag){let title=self.title.trim().to_owned();if tag=="h3"{if self.r.folder_count>=MAX_FOLDERS{self.r.status="folder_limit";return false}self.r.folder_count+=1;self.pending=Some(title)}
 else if self.bad{self.r.count("missing_or_oversized_href")}else{if self.r.bookmarks.len()>=MAX_ROWS{self.r.status="row_limit";return false}let url=self.url.take().unwrap_or_default();let(hints,key)=analyze_url(&url);self.r.bookmarks.push(Bookmark{title,url,folders:self.stack.iter().flatten().cloned().collect(),hints,duplicate_key:key})}self.reset()}
 else if tag=="dl"{if self.stack.pop().is_none(){self.r.count("unmatched_folder_end")}self.pending=None}true
 }
}
fn cancelled(c:Option<&AtomicBool>)->bool{c.is_some_and(|c|c.load(Ordering::Relaxed))}
pub fn audit_bytes(raw:&[u8],cancel:Option<&AtomicBool>)->Res<Audit>{
 if raw.len()>MAX_FILE{return Err("Bookmark export exceeds 4 MiB".into())}let t=std::str::from_utf8(raw).map_err(|_|"Bookmark export must be UTF-8")?;let t=t.strip_prefix('\u{feff}').unwrap_or(t);let mut parser=Parser::new();let mut i=0;let b=t.as_bytes();
 while i<t.len(){if cancelled(cancel){parser.r.status="cancelled";break}
 let Some(rel)=t[i..].find('<')else{parser.data(&t[i..]);break};let start=i+rel;parser.data(&t[i..start]);i=start;
 if let Some(tag)=parser.ignored.last().filter(|s|matches!(s.as_str(),"script"|"style")){let closing=format!("</{tag}");let end=(i+closing.len()).min(t.len());if !t.get(i..end).is_some_and(|s|s.eq_ignore_ascii_case(&closing)){i+=1;continue}}
 if t[i..].starts_with("<!--"){let Some(e)=t[i+4..].find("-->")else{parser.r.count("unclosed_comment");break};i+=4+e+3;continue}
 let(mut e,mut quote)=(i+1,None);while e<b.len(){let c=b[e];if let Some(q)=quote{if c==q{quote=None}}else if c==b'\''||c==b'"'{quote=Some(c)}else if c==b'>'||c==b'<'{break}e+=1}
 if e>=b.len(){parser.r.count("unfinished_element");break}if b[e]==b'<'{parser.data("<");i+=1;continue}
 let inside=&t[i+1..e];i=e+1;
 if inside.strip_prefix('!').is_some_and(|s|s.trim().eq_ignore_ascii_case("DOCTYPE NETSCAPE-BOOKMARK-FILE-1"))&&parser.ignored.is_empty(){parser.r.recognized=true;continue}
 if let Some(c)=p().tag.captures(inside){let name=c[2].to_ascii_lowercase();if &c[1]=="/"{if !parser.end(&name){break}}
 else{let tail=&inside[c.get(0).unwrap().end()..];let trim=inside.trim_end();let selfclose=trim.ends_with('/')&&(tail.trim()=="/"||trim[..trim.len()-1].chars().last().is_some_and(|c|c.is_whitespace()||matches!(c,'"'|'\'')));if !selfclose&&!parser.start(&name,tail){break}}}
 }
 if parser.r.status=="complete"{if parser.capture.is_some(){parser.r.count("unfinished_element")}if !parser.stack.is_empty(){parser.r.count("unclosed_folder_blocks")}if !parser.ignored.is_empty(){parser.r.count("unclosed_ignored_container")}if !parser.r.skipped.is_empty(){parser.r.status="partial"}}
 if !parser.r.recognized&&parser.r.status!="cancelled"{return Err("Missing Netscape bookmark export declaration".into())}Ok(parser.r)
}
fn local(p:&Path)->Res<()>{let s=p.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Remote paths unsupported".into())}else{Ok(())}}
fn ordinary(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}#[cfg(unix)]{use std::os::unix::fs::MetadataExt;if m.nlink()!=1{return false}}m.file_type().is_file()}
fn stable(a:&Metadata,b:&Metadata)->bool{#[cfg(unix)]{use std::os::unix::fs::MetadataExt;if (a.dev(),a.ino(),a.ctime(),a.ctime_nsec(),a.nlink())!=(b.dev(),b.ino(),b.ctime(),b.ctime_nsec(),b.nlink()){return false}}a.len()==b.len()&&a.modified().ok()==b.modified().ok()}
pub fn audit_file(path:&Path,cancel:Option<&AtomicBool>)->Res<Audit>{
 local(path)?;let m=symlink_metadata(path).map_err(|_|"Unable to read or save selected local path")?;if !ordinary(&m)||m.len()>MAX_FILE as u64{return Err("Select a small ordinary exported HTML file".into())}
 let mut o=OpenOptions::new();o.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;o.custom_flags(0x00200000);}
 let mut f=o.open(path).map_err(|_|"Unable to read or save selected local path")?;let before=f.metadata().map_err(|_|"Metadata unavailable")?;if !ordinary(&before)||!stable(&m,&before){return Err("File changed before reading".into())}
 let mut b=vec![];let mut buf=[0u8;65536];while b.len()<=MAX_FILE{if cancelled(cancel){return Ok(Audit{status:"cancelled",..Default::default()})}let cap=(MAX_FILE+1-b.len()).min(buf.len());let n=f.read(&mut buf[..cap]).map_err(|_|"Unable to read selected file")?;if n==0{break}b.extend_from_slice(&buf[..n]);}
 let after=f.metadata().map_err(|_|"Metadata unavailable")?;if b.len()>MAX_FILE||b.len()as u64!=after.len()||!stable(&before,&after){return Err("File changed while reading or byte limit".into())}audit_bytes(&b,cancel)
}
pub fn export_new(a:&Audit,path:&Path)->Res<()>{local(path)?;let bytes=serde_json::to_vec_pretty(&a.report()).map_err(|_|"Report serialization failed")?;let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path).and_then(|mut f|f.write_all(&bytes)).map_err(|_|"Unable to create new report; choose unused filename".into())}
