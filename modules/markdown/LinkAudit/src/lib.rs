mod local;use local::Root;use regex::Regex;use serde_json::{json,Value};use std::{collections::{BTreeMap,HashMap,HashSet},path::Path,fs::OpenOptions,io::Write,sync::{OnceLock,atomic::{AtomicBool,Ordering}}};
pub const MAX_DOC_BYTES:usize=2*1024*1024;pub const MAX_ENTRIES:usize=50000;pub const MAX_DOCS:usize=5000;pub const MAX_LINKS:usize=100000;pub const MAX_TOTAL:usize=64*1024*1024;
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]pub struct Link{pub line:usize,pub target:String}
#[derive(Clone,Debug,Default)]pub struct Document{pub kind:&'static str,pub anchors:HashSet<String>,pub links:Vec<Link>,pub base_present:bool}
struct Patterns{tag:Regex,attr:Regex,entity:Regex,heading:Regex,setext:Regex,fence:Regex,definition:Regex,inline:Regex,reference:Regex,autolink:Regex,slug_link:Regex,slug_tag:Regex,slug_char:Regex,scheme:Regex}
fn p()->&'static Patterns{static P:OnceLock<Patterns>=OnceLock::new();P.get_or_init(||{let r=|s|Regex::new(s).unwrap();Patterns{
 tag:r(r"(?i)^\s*(/?)([a-z][a-z0-9:-]*)"),attr:r(r#"(?i)([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?"#),entity:r(r"&(?:#[xX][0-9a-fA-F]{1,6}|#\d{1,8}|[a-zA-Z]{2,16});"),
 heading:r(r"^ {0,3}#{1,6}[ \t]+(.+?)\s*#*\s*$"),setext:r(r"^ {0,3}(?:=+|-+)[ \t]*$"),fence:r(r"^ {0,3}(`{3,}|~{3,})"),definition:r(r"^ {0,3}\[([^\]]+)\]:\s*(.+)$"),inline:r(r"!?\[[^\]\n]*\]\("),reference:r(r"!?\[([^\]]+)\]\[([^\]]*)\]"),autolink:r(r"(?i)<((?:https?://|mailto:)[^<>\s]+)>"),slug_link:r(r"!?\[([^\]]+)\]\([^)]*\)"),slug_tag:r(r"<[^>]*>"),slug_char:r(r"[\p{L}\p{N}\p{M}]"),scheme:r(r"^[A-Za-z][A-Za-z0-9+.-]*:")
 }})}
fn unescape(s:&str)->String{p().entity.replace_all(s,|c:&regex::Captures|{let a=&c[0][1..c[0].len()-1];let v=match a{"amp"=>Some('&'),"lt"=>Some('<'),"gt"=>Some('>'),"quot"=>Some('"'),"apos"=>Some('\''),"nbsp"=>Some('\u{a0}'),_=>if let Some(n)=a.strip_prefix("#x").or_else(||a.strip_prefix("#X")){u32::from_str_radix(n,16).ok().and_then(char::from_u32)}else if let Some(n)=a.strip_prefix('#'){n.parse::<u32>().ok().and_then(char::from_u32)}else{None}};v.map(|c|c.to_string()).unwrap_or_else(||c[0].to_owned())}).into_owned()}
fn add_link(d:&mut Document,line:usize,target:String,cap:usize)->Res<()>{if d.links.len()>=cap{return Err("Link observation limit reached".into())}d.links.push(Link{line,target});Ok(())}
pub fn parse_html(text:&str,cap:usize)->Res<Document>{
 let mut d=Document{kind:"html",..Default::default()};let mut i=0;let mut line=1;let mut raw_tag:Option<String>=None;let b=text.as_bytes();
 while i<b.len(){let Some(rel)=text[i..].find('<')else{break};let start=i+rel;line+=b[i..start].iter().filter(|x|**x==b'\n').count();i=start;
 if let Some(tag)=&raw_tag{let closing=format!("</{tag}");let end=(i+closing.len()).min(text.len());if !text.get(i..end).is_some_and(|s|s.eq_ignore_ascii_case(&closing)){i+=1;continue}raw_tag=None;}
 if text[i..].starts_with("<!--"){let end=text[i+4..].find("-->").map_or(text.len(),|j|i+4+j+3);line+=b[i..end].iter().filter(|x|**x==b'\n').count();i=end;continue}
 let mut q=None;let mut end=i+1;while end<b.len(){let c=b[end];if let Some(x)=q{if c==x{q=None}}else if c==b'\''||c==b'"'{q=Some(c)}else if c==b'>'{break}else if c==b'<'{break}end+=1}
 if end>=b.len(){break}if b[end]!=b'>'{i=end;continue}
 let inside=&text[i+1..end];if let Some(c)=p().tag.captures(inside){if &c[1]!="/"{let tag=c[2].to_ascii_lowercase();let tail=&inside[c.get(0).unwrap().end()..];let mut attrs=HashMap::<String,String>::new();
 for a in p().attr.captures_iter(tail){let name=a[1].to_ascii_lowercase();let value=(2..=4).find_map(|i|a.get(i).map(|m|unescape(m.as_str())));if let Some(v)=value{attrs.entry(name).or_insert(v);}}
 if tag=="base"&&attrs.contains_key("href"){d.base_present=true}
 for key in ["href","src"]{if let Some(v)=attrs.get(key){add_link(&mut d,line,v.clone(),cap)?}}
 if let Some(v)=attrs.get("id").filter(|v|!v.is_empty()){d.anchors.insert(v.clone());}
 if tag=="a"{if let Some(v)=attrs.get("name").filter(|v|!v.is_empty()){d.anchors.insert(v.clone());}}
 if matches!(tag.as_str(),"script"|"style")&&!inside.trim_end().ends_with('/') {raw_tag=Some(tag)}
 }}
 line+=b[i..=end].iter().filter(|x|**x==b'\n').count();i=end+1;
 }
 Ok(d)
}
fn mask_inline(line:&str)->String{
 let b=line.as_bytes();let mut runs=vec![];let mut i=0;while i<b.len(){if b[i]==b'`'&&(i==0||b[i-1]!=b'\\'){let a=i;while i<b.len()&&b[i]==b'`'{i+=1}runs.push((a,i));}else{i+=1}}
 let mut next=vec![None;runs.len()];let mut last=HashMap::new();for(i,(a,b))in runs.iter().enumerate().rev(){next[i]=last.insert(b-a,i);}
 let mut out=line.as_bytes().to_vec();let mut r=0;while r<runs.len(){if let Some(j)=next[r]{out[runs[r].0..runs[j].1].fill(b' ');r=j+1}else{r+=1}}String::from_utf8(out).unwrap_or_default()
}
fn slug(s:&str)->String{let s=p().slug_link.replace_all(s,"$1");let s=p().slug_tag.replace_all(&s,"");let s=unescape(&s).trim().to_lowercase();s.chars().filter_map(|c|if c.is_whitespace(){Some('-')}else if matches!(c,'-'|'_')||p().slug_char.is_match(c.encode_utf8(&mut[0u8;4])){Some(c)}else{None}).collect()}
fn dest(raw:&str)->Option<String>{let s=raw.trim_start();if let Some(s)=s.strip_prefix('<'){return s.find('>').map(|i|s[..i].to_owned()).filter(|s|!s.is_empty())}let mut depth=0;let mut esc=false;let mut out=String::new();for c in s.chars(){if esc{out.push(c);esc=false;continue}if c=='\\'{esc=true;continue}if c=='(' {depth+=1}if c==')'&&depth>0{depth-=1}if c.is_whitespace()&&depth==0{break}out.push(c)}(!out.is_empty()).then_some(out)}
fn inline_links(line:&str)->Vec<String>{let mut out=vec![];let mut pos=0;let mut scanned=0usize;while let Some(m)=p().inline.find_at(line,pos){if m.start()>0&&line.as_bytes()[m.start()-1]==b'\\'{pos=m.end();continue}
 let tail=&line[m.end()..];let mut depth=1;let mut escaped=false;let mut angle=false;let mut end=None;
 for(i,c)in tail.char_indices(){scanned+=1;if scanned>line.len()*4{break}if escaped{escaped=false;continue}if c=='\\'{escaped=true;continue}if i==0&&c=='<'{angle=true;continue}if angle{if c=='>'{angle=false}continue}if c=='('{depth+=1}else if c==')'{depth-=1;if depth==0{end=Some(i);break}}}
 if let Some(e)=end{if let Some(s)=dest(&tail[..e]){out.push(s)}pos=m.end()+e+1}else{break}}
 out}
pub fn parse_markdown(text:&str,cap:usize)->Res<Document>{
 let normalized=text.replace("\r\n","\n").replace('\r',"\n");let mut lines=vec![];let mut fence:Option<(u8,usize)>=None;
 for line in normalized.lines(){if line.chars().count()>16384{return Err("Markdown line exceeds 16384 chars".into())}let found=p().fence.captures(line);if let Some((ch,n))=fence{if let Some(c)=found{let s=&c[1];if s.as_bytes()[0]==ch&&s.len()>=n&&line[c.get(0).unwrap().end()..].trim().is_empty(){fence=None}}lines.push(String::new())}
 else if let Some(c)=found{fence=Some((c[1].as_bytes()[0],c[1].len()));lines.push(String::new())}else if line.starts_with("    ")||line.starts_with('\t'){lines.push(String::new())}else{lines.push(mask_inline(line))}}
 let mut d=parse_html(&lines.join("\n"),cap)?;d.kind="markdown";let mut seen=HashSet::new();let mut suffix=HashMap::<String,usize>::new();let mut refs=HashSet::new();let mut definitions=HashSet::new();
 for(i,line)in lines.iter().enumerate(){let title=if let Some(c)=p().heading.captures(line){Some(c[1].to_owned())}else if i>0&&p().setext.is_match(line)&&!lines[i-1].trim().is_empty()&&!lines[i-1].trim_start().starts_with('#'){Some(lines[i-1].clone())}else{None};
 if let Some(title)=title{let base=slug(&title);if !base.is_empty(){let mut candidate=base.clone();if seen.contains(&candidate){let n=suffix.entry(base.clone()).or_insert(1);loop{candidate=format!("{base}-{n}");*n+=1;if !seen.contains(&candidate){break}}}seen.insert(candidate.clone());d.anchors.insert(candidate);}}
 if let Some(c)=p().definition.captures(line){let label=c[1].split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase();if let Some(target)=dest(&c[2]){refs.insert(label);definitions.insert(i);add_link(&mut d,i+1,target,cap)?}}
 }
 for(i,line)in lines.iter().enumerate(){if definitions.contains(&i){continue}for target in inline_links(line){add_link(&mut d,i+1,target,cap)?}for c in p().autolink.captures_iter(line){add_link(&mut d,i+1,c[1].into(),cap)?}for c in p().reference.captures_iter(line){let label=if c[2].is_empty(){&c[1]}else{&c[2]};if !refs.contains(&label.split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase()){add_link(&mut d,i+1,"\0missing-reference".into(),cap)?}}}
 Ok(d)
}
fn percent(s:&str)->Res<String>{let b=s.as_bytes();let mut out=vec![];let mut i=0;while i<b.len(){if b[i]==b'%'&&i+2<b.len(){if let(Some(a),Some(c))=((b[i+1]as char).to_digit(16),(b[i+2]as char).to_digit(16)){out.push((a*16+c)as u8);i+=3;continue}}out.push(b[i]);i+=1}String::from_utf8(out).map_err(|_|"Invalid percent encoding".into())}
fn unsafe_char(c:char)->bool{c.is_control()}
pub fn relative_target(source:&[String],raw:&str,site_root:bool)->(&'static str,Vec<String>,String){
 let no=|s| (s,vec![],String::new());if raw=="\0missing-reference"{return no("missing_reference")}let t=unescape(raw);let t=t.trim();if t.chars().any(unsafe_char){return no("invalid_target")}
 if t.starts_with('\\')||t.as_bytes().get(1)==Some(&b':')&&t.as_bytes().get(2).is_some_and(|c|matches!(c,b'/'|b'\\')){return no("escaping_path")}
 if t.starts_with("//")||p().scheme.is_match(t){return no("external_unchecked")}
 let(path,frag)=t.split_once('#').unwrap_or((t,""));let path=path.split('?').next().unwrap_or("");let(Ok(path),Ok(frag))=(percent(path),percent(frag))else{return no("invalid_target")};
 if path.chars().chain(frag.chars()).any(unsafe_char)||path.contains('\\'){return no("invalid_target")}
 if path.starts_with('/')&&!site_root{return no("absolute_unchecked")}if path.is_empty(){return("local",source.to_vec(),frag)}
 let mut parts=if path.starts_with('/'){vec![]}else{source[..source.len().saturating_sub(1)].to_vec()};
 for item in path.split('/'){match item{""|"."=>{},".."=>{if parts.pop().is_none(){return no("escaping_path")}},_=>{if item.as_bytes().get(1)==Some(&b':'){return no("escaping_path")}if !local::portable_component(item){return no("invalid_target")}parts.push(item.into())}}}("local",parts,frag)
}
fn status_level(s:&str)->&'static str{match s{"ok"=>"ok","missing_anchor"|"missing_target"|"escaping_path"|"invalid_target"=>"error","anchor_unresolved"|"missing_reference"|"read_error"|"scan_limit"=>"warning",_=>"unchecked"}}
fn record(rows:&mut Vec<Value>,source:&str,line:usize,status:&str,target:Option<String>){rows.push(json!({"source":source,"line":line,"status":status,"level":status_level(status),"target":target}))}
fn suffix(parts:&[String])->String{parts.last().and_then(|s|Path::new(s).extension()).and_then(|s|s.to_str()).unwrap_or("").to_ascii_lowercase()}
fn doc_ext(s:&str)->bool{["md","markdown","html","htm"].contains(&s)}
#[derive(Clone,Copy)]pub struct Limits{pub entries:usize,pub docs:usize,pub links:usize,pub total:usize}
impl Default for Limits{fn default()->Self{Self{entries:MAX_ENTRIES,docs:MAX_DOCS,links:MAX_LINKS,total:MAX_TOTAL}}}
fn stop(c:Option<&AtomicBool>)->Res<()>{if c.is_some_and(|c|c.load(Ordering::Relaxed)){Err("Scan cancelled".into())}else{Ok(())}}
pub fn audit(root:&Path,site_root:bool,limits:Limits,cancel:Option<&AtomicBool>)->Res<Value>{
 if limits.entries==0||limits.docs==0||limits.links==0||limits.total==0||limits.entries>MAX_ENTRIES||limits.docs>MAX_DOCS||limits.links>MAX_LINKS||limits.total>MAX_TOTAL{return Err("Invalid limits".into())}
 let root=Root::new(root).map_err(|_|"Select real local directory, not symlink/reparse")?;let mut rows=vec![];let mut docs=BTreeMap::<Vec<String>,Document>::new();let mut stack=vec![vec![]];let(mut entries,mut skips,mut errors,mut failed,mut scanned,mut cached)=(0,0,0,0,0usize,0usize);let mut limited=false;
 'scan:while let Some(prefix)=stack.pop(){stop(cancel)?;let (mut names,non_utf8,overflow)=match root.entries(&prefix,limits.entries.saturating_sub(entries)){Ok(x)=>x,Err(_)=>{errors+=1;record(&mut rows,&if prefix.is_empty(){".".into()}else{prefix.join("/")},0,"read_error",None);continue}};
 entries+=non_utf8;skips+=non_utf8;names.sort();
 for name in names{stop(cancel)?;entries+=1;if entries>limits.entries||docs.len()+failed>=limits.docs{limited=true;break 'scan}let mut part=prefix.clone();part.push(name.clone());let rel=part.join("/");
 let s=match root.stat(&part){Ok(s)=>s,Err(e)=>{if e.kind()==std::io::ErrorKind::PermissionDenied{skips+=1;continue}errors+=1;record(&mut rows,&rel,0,"read_error",None);continue}};
 if s.link{skips+=1;continue}if s.dir{if [".git","node_modules",".venv","__pycache__"].contains(&name.as_str()){skips+=1}else if part.len()<256{stack.push(part)}else{limited=true;}continue}
 let ext=suffix(&part);if !s.file||!doc_ext(&ext){continue}
 if s.size>MAX_DOC_BYTES as u64{failed+=1;errors+=1;record(&mut rows,&rel,0,"read_error",None);continue}if scanned+s.size as usize>limits.total{limited=true;break 'scan}
 scanned+=s.size as usize;
 let parsed=root.read(&part,s.size).map_err(|_|"Read failed".to_string()).and_then(|b|String::from_utf8(b).map_err(|_|"Invalid UTF-8".into())).and_then(|s|{let t=s.strip_prefix('\u{feff}').unwrap_or(&s);let cap=limits.links-cached;if matches!(ext.as_str(),"md"|"markdown"){parse_markdown(t,cap)}else{parse_html(t,cap)}});
 match parsed{Ok(d)=>{cached+=d.links.len();docs.insert(part,d);},Err(e) if e=="Link observation limit reached"=>{limited=true;break 'scan},Err(_)=>{failed+=1;errors+=1;record(&mut rows,&rel,0,"read_error",None);}}
 }
 if overflow{limited=true;break}
 }
 let mut count=0;for(source,d)in &docs{let rel=source.join("/");for link in &d.links{stop(cancel)?;count+=1;let(status,parts,frag)=relative_target(source,&link.target,site_root);if status!="local"{record(&mut rows,&rel,link.line,status,None);continue}if d.base_present{record(&mut rows,&rel,link.line,"base_unchecked",None);continue}
 let target=format!("{}{}",if parts.is_empty(){".".into()}else{parts.join("/")},if frag.is_empty(){String::new()}else{format!("#{frag}")});
 let status=match root.stat(&parts){Err(e) if e.kind()==std::io::ErrorKind::NotFound=>"missing_target",Err(_)=>"link_unchecked",Ok(s) if s.link=>"link_unchecked",Ok(s) if !s.dir&&!s.file=>"link_unchecked",Ok(s) if !frag.is_empty()=>{
 if s.dir{"directory_anchor_unchecked"}else if !doc_ext(&suffix(&parts)){"anchor_format_unchecked"}else if let Some(linked)=docs.get(&parts){if linked.anchors.contains(&frag){"ok"}else if linked.kind=="html"{"missing_anchor"}else{"anchor_unresolved"}}else{"anchor_unchecked"}},Ok(_)=>"ok"};
 record(&mut rows,&rel,link.line,status,Some(target));}}
 if limited{record(&mut rows,".",0,"scan_limit",None)}let mut counts=BTreeMap::<String,usize>::new();for r in &rows{*counts.entry(r["status"].as_str().unwrap_or("").to_owned()).or_default()+=1;}
 Ok(json!({"schema":1,"kind":"link_audit","documents":docs.len(),"scanned_bytes":scanned,"skipped_entries":skips,"scan_errors":errors,"bounded":limited,"links_checked":count,"site_root_links":site_root,"counts":counts,"records":rows,"notes":["External links unchecked; no DNS or network requests.","Absolute slash paths unchecked by default; optional site-root mode interprets them inside selected root.","Symlinks/reparse skipped; POSIX descriptor-relative traversal. Scan trusted stable trees.","Markdown heading slugs and inline/HTML parsing are approximate. No complete renderer or dynamic anchors.","No query parameters or external URL values in reports. Relative paths/fragments can be sensitive."]}))
}
pub fn redacted(r:&Value)->Value{let mut out=r.clone();out["kind"]=json!("link_audit_redacted");let mut ids=HashMap::new();let mut records=vec![];if let Some(rows)=r["records"].as_array(){for r in rows{let key=r["source"].as_str().unwrap_or("").to_owned();let next=ids.len()+1;let id=*ids.entry(key).or_insert(next);records.push(json!({"document":format!("D{id}"),"line":r["line"],"status":r["status"],"level":r["level"]}));}}out["records"]=json!(records);out}
pub fn describe(r:&Value)->String{let mut s=format!("{} documents · {} link observations · bounded={}\nCounts: {}\n",r["documents"],r["links_checked"],r["bounded"],r["counts"]);if let Some(a)=r["records"].as_array(){for x in a.iter().filter(|x|x["level"]!="ok").take(60){s.push_str(&format!("{}:{} {}{}\n",x.get("source").or_else(||x.get("document")).and_then(Value::as_str).unwrap_or(""),x["line"],x["status"].as_str().unwrap_or(""),x["target"].as_str().map(|t|format!(" → {t}")).unwrap_or_default()))}}s.push_str("External links are unchecked; no network activity.\n");s}
pub fn write_report(r:&Value,path:&Path)->Res<()>{let b=serde_json::to_vec_pretty(r).map_err(|_|"Report serialization failed")?;let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path).and_then(|mut f|f.write_all(&b)).map_err(|_|"Could not create new report; choose unused filename".into())}
