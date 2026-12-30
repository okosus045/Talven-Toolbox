use quick_xml::{Reader,Writer,events::Event};use roxmltree::{Document,ParsingOptions};use serde_json::{json,Value};use std::{path::Path,fs::{OpenOptions,Metadata,symlink_metadata},io::{self,Read,Write},collections::{HashMap,BTreeMap}};
pub const MAX_BYTES:usize=1024*1024;pub const MAX_DEPTH:usize=64;pub const MAX_NODES:usize=10000;pub const MAX_ATTRS:usize=128;pub const MAX_FORMAT:usize=8*1024*1024;
const XML:&str="http://www.w3.org/XML/1998/namespace";const XSI:&str="http://www.w3.org/2001/XMLSchema-instance";const XI:&str="http://www.w3.org/2001/XInclude";
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]pub struct Node{pub number:usize,pub parent:Option<usize>,pub line:usize,pub name:String,pub attribute_count:usize}
#[derive(Clone,Debug)]pub struct Inspection{pub nodes:Vec<Node>,pub report:Value}
fn local(p:&Path)->Res<()>{let s=p.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Remote paths unsupported".into())}else{Ok(())}}
fn ordinary(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
pub fn read_document(path:&Path)->Res<Vec<u8>>{
 local(path)?;let m=symlink_metadata(path).map_err(|_|"Unable to read selected file")?;if !ordinary(&m)||m.len()>MAX_BYTES as u64{return Err("Choose regular local XML ≤1 MiB".into())}
 let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}
 let f=opts.open(path).map_err(|_|"Unable to read selected file")?;let before=f.metadata().map_err(|_|"Metadata unavailable")?;if !ordinary(&before)||before.len()!=m.len()||before.modified().ok()!=m.modified().ok(){return Err("Input changed before reading".into())}
 let mut b=vec![];(&f).take((MAX_BYTES+1)as u64).read_to_end(&mut b).map_err(|_|"Unable to read selected file")?;let after=f.metadata().map_err(|_|"Metadata unavailable")?;
 if b.len()>MAX_BYTES||before.len()!=after.len()||before.modified().ok()!=after.modified().ok(){return Err("XML exceeds 1 MiB or changed during reading".into())}Ok(b)
}
fn line_starts(s:&str)->Vec<usize>{let mut a=vec![0];let b=s.as_bytes();let mut i=0;while i<b.len(){if b[i]==b'\r'{i+=1;if b.get(i)==Some(&b'\n'){i+=1}a.push(i)}else if b[i]==b'\n'{i+=1;a.push(i)}else{i+=1}}a}
fn pos(lines:&[usize],offset:usize)->usize{lines.partition_point(|p|*p<=offset)}
fn failure(reason:&str,line:usize)->String{format!("{reason} (line {line})")}
fn preflight(text:&str,lines:&[usize])->Res<()>{
 let mut reader=Reader::from_str(text);reader.config_mut().check_comments=true;let mut depth=0usize;let mut nodes=0usize;let mut events=0;
 loop{let offset=reader.buffer_position() as usize;let line=pos(lines,offset);let ev=match reader.read_event(){Ok(v)=>v,Err(_)=>{let mut offset=(reader.error_position()as usize).min(text.len());while !text.is_char_boundary(offset){offset=offset.saturating_sub(1)}let row=pos(lines,offset);let col=text[lines[row.saturating_sub(1)]..offset].chars().count()+1;return Err(format!("Malformed XML at line {row}, column {col}"))}};
 events+=1;if events>200000{return Err(failure("XML token limit exceeded",line))}
 match ev{
 Event::DocType(_)=>return Err(failure("DOCTYPE, declared entities and external references are prohibited",line)),
 Event::PI(_)=>return Err(failure("Processing instructions are prohibited",line)),
 Event::Decl(d)=>{if let Some(e)=d.encoding(){let e=e.map_err(|_|failure("Malformed XML declaration",line))?;let enc=String::from_utf8_lossy(&e).to_ascii_lowercase().replace('-',"");if enc!="utf8"{return Err(failure("Only UTF-8 XML is supported",line))}}},
 Event::Start(ref e)|Event::Empty(ref e)=>{
 nodes+=1;if nodes>MAX_NODES{return Err(failure("XML exceeds 10000 elements",line))}if depth>=MAX_DEPTH{return Err(failure("XML nesting exceeds 64 levels",line))}
 let mut count=0;for a in e.attributes(){a.map_err(|_|format!("Malformed XML at line {line}, column 1"))?;count+=1;if count>MAX_ATTRS{return Err(failure("Element exceeds 128 attributes",line))}}
 if matches!(ev,Event::Start(_)){depth+=1}
 },
 Event::End(_)=>{depth=depth.saturating_sub(1)},
 Event::GeneralRef(r)=>{let b=r.as_ref();if !matches!(b,b"amp"|b"lt"|b"gt"|b"quot"|b"apos")&&!b.starts_with(b"#"){return Err(failure("Declared entities and external references are prohibited",line))}},
 Event::Eof=>break,_=>{}
 }
 }Ok(())
}
fn text(data:&[u8])->Res<&str>{if data.len()>MAX_BYTES{return Err("XML exceeds 1 MiB".into())}let t=std::str::from_utf8(data).map_err(|_|"Use UTF-8 XML")?;Ok(t.strip_prefix('\u{feff}').unwrap_or(t))}
pub fn inspect(data:&[u8])->Res<Inspection>{
 let text=text(data)?;let lines=line_starts(text);preflight(text,&lines)?;
 let doc=Document::parse_with_options(text,ParsingOptions{allow_dtd:false,nodes_limit:100001}).map_err(|e|{if matches!(e,roxmltree::Error::NodesLimitReached|roxmltree::Error::AttributesLimitReached|roxmltree::Error::NamespacesLimitReached){return "XML parser structural limit exceeded; no validity conclusion".into()}let p=e.pos();format!("Malformed XML at line {}, column {}",p.row,p.col)})?;
 let mut nodes=vec![];let mut by_id=HashMap::new();let mut depths=vec![];let mut deepest=0usize;let mut attrs_total=0usize;let mut ids=BTreeMap::<String,Vec<usize>>::new();
 for n in doc.descendants(){if n.is_pi(){return Err(failure("Processing instructions are prohibited",pos(&lines,n.range().start)))}if !n.is_element(){continue}
 let line=pos(&lines,n.range().start);let number=nodes.len();let parent=n.parent_element().and_then(|p|by_id.get(&p.id()).copied());let depth=parent.map_or(1,|p:usize|depths[p]+1);
 if depth>MAX_DEPTH{return Err(failure("XML nesting exceeds 64 levels",line))}if number>=MAX_NODES{return Err(failure("XML exceeds 10000 elements",line))}
 let name=n.tag_name();if name.namespace()==Some(XI){return Err(failure("XInclude is prohibited",line))}let attrs=n.attributes();let attr_count=attrs.len();if attr_count>MAX_ATTRS{return Err(failure("Element exceeds 128 attributes",line))}
 for a in attrs{let ns=a.namespace();let key=a.name();let local=key.to_ascii_lowercase();let value=a.value();
 if (ns==Some(XSI)&&matches!(key,"schemaLocation"|"noNamespaceSchemaLocation"))||(ns==Some(XML)&&key=="base"){return Err(failure("Schema location and XML base references are prohibited",line))}
 if ["href","src","schemalocation","nonamespaceschemalocation","system","stylesheet"].contains(&local.as_str())&&!value.trim().is_empty()&&!value.trim().starts_with('#'){return Err(failure("External resource reference is prohibited",line))}
 if (ns.is_none()&&matches!(key,"id"|"ID"))||(ns==Some(XML)&&key=="id"){ids.entry(value.to_owned()).or_default().push(line)}
 }
 let name=if let Some(ns)=name.namespace(){format!("{ns}}}{}",name.name())}else{name.name().to_owned()};
 nodes.push(Node{number,parent,line,name,attribute_count:attr_count});by_id.insert(n.id(),number);depths.push(depth);deepest=deepest.max(depth);attrs_total+=attr_count;
 }
 let mut duplicates:Vec<_>=ids.into_values().filter(|v|v.len()>1).map(|v|json!({"occurrences":v.len(),"lines":v})).collect();duplicates.sort_by_key(|v|v["lines"][0].as_u64().unwrap_or(0));
 let report=json!({"status":"well-formed under local restrictions","byte_count":data.len(),"element_count":nodes.len(),"max_depth":deepest,"attribute_count":attrs_total,"duplicate_id_groups":duplicates.len(),"duplicate_id_evidence":duplicates,"notice":"Not schema validation. IDs checked only for exact id, ID and xml:id attribute names; no raw names or values in report."});Ok(Inspection{nodes,report})
}
struct Sink(Vec<u8>);
impl Write for Sink{fn write(&mut self,b:&[u8])->io::Result<usize>{if self.0.len().saturating_add(b.len())>MAX_FORMAT{return Err(io::Error::other("Pretty output limit"))}self.0.extend_from_slice(b);Ok(b.len())}fn flush(&mut self)->io::Result<()>{Ok(())}}
pub fn pretty(data:&[u8])->Res<Vec<u8>>{
 inspect(data)?;let text=text(data)?;let mut reader=Reader::from_str(text);let mut writer=Writer::new_with_indent(Sink(vec![]),b' ',2);
 loop{let ev=reader.read_event().map_err(|_|"Unable to produce a pretty copy")?;if matches!(ev,Event::Eof){break}writer.write_event(ev).map_err(|_|"Pretty output exceeds limit or formatting failed")?;}
 let mut b=writer.into_inner().0;if !b.ends_with(b"\n"){if b.len()>=MAX_FORMAT{return Err("Pretty output limit".into())}b.push(b'\n')}Ok(b)
}
pub fn save_new(path:&Path,b:&[u8])->Res<()>{local(path)?;if b.len()>MAX_FORMAT{return Err("Output too large".into())}let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path).and_then(|mut f|f.write_all(b)).map_err(|e|if e.kind()==io::ErrorKind::AlreadyExists{"Destination exists; select new filename".into()}else{"Unable to write selected destination".into()})}
