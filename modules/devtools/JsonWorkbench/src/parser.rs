use serde_json::{json,Value};use std::{collections::HashMap,sync::atomic::{AtomicBool,Ordering}};
pub const MAX_BYTES:usize=8*1024*1024;pub const MAX_DEPTH:usize=128;pub const MAX_NODES:usize=100000;pub const MAX_NUM:usize=256;pub const MAX_FORMAT:usize=32*1024*1024;
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]pub struct Member{pub key:Vec<u16>,pub offset:usize,pub node:Node}
#[derive(Clone,Debug)]pub enum Kind{Object(Vec<Member>),Array(Vec<Node>),String(Vec<u16>),Number(String),Bool(bool),Null}
#[derive(Clone,Debug)]pub struct Node{pub kind:Kind,pub offset:usize}
impl Node{pub fn kind(&self)->&'static str{match &self.kind{Kind::Object(_)=>"object",Kind::Array(_)=>"array",Kind::String(_)=>"string",Kind::Number(_)=>"number",Kind::Bool(_)=>"boolean",Kind::Null=>"null"}}
 pub fn get(&self,key:&str)->Option<&Node>{if let Kind::Object(o)=&self.kind{let k:Vec<_>=key.encode_utf16().collect();o.iter().find(|m|m.key==k).map(|m|&m.node)}else{None}}
 pub fn text(&self)->Option<String>{if let Kind::String(s)=&self.kind{String::from_utf16(s).ok()}else{None}}
}
#[derive(Clone,Debug)]pub struct Document{pub root:Option<Node>,pub report:Value,chars:Vec<u32>,lines:Vec<usize>}
impl Document{pub fn location(&self,byte:usize)->Value{loc(&self.chars,&self.lines,byte)}}
fn loc(chars:&[u32],lines:&[usize],byte:usize)->Value{let offset=chars.partition_point(|b|*b<byte as u32);let line=lines.partition_point(|p|*p<=offset);json!({"offset":offset,"line":line,"column":offset-lines[line.saturating_sub(1)]+1})}
#[derive(Clone,Copy)]pub struct Limits{pub bytes:usize,pub depth:usize,pub nodes:usize,pub number:usize}
impl Default for Limits{fn default()->Self{Self{bytes:MAX_BYTES,depth:MAX_DEPTH,nodes:MAX_NODES,number:MAX_NUM}}}
struct Problem{code:&'static str,msg:&'static str,pos:usize}
type PRes<T>=Result<T,Problem>;
struct Parser<'a>{s:&'a str,i:usize,nodes:usize,depth:usize,duplicates:usize,issues:Vec<Value>,chars:Vec<u32>,lines:Vec<usize>,limits:Limits,cancel:Option<&'a AtomicBool>}
fn check(c:Option<&AtomicBool>)->Res<()>{if c.is_some_and(|x|x.load(Ordering::Relaxed)){Err("Operation cancelled".into())}else{Ok(())}}
impl<'a> Parser<'a>{
 fn fail<T>(&self,code:&'static str,msg:&'static str)->PRes<T>{Err(Problem{code,msg,pos:self.i})}
 fn b(&self)->Option<u8>{self.s.as_bytes().get(self.i).copied()}
 fn ws(&mut self){while matches!(self.b(),Some(b' '|b'\t'|b'\r'|b'\n')){self.i+=1}}
 fn consume(&mut self,b:u8)->bool{if self.b()==Some(b){self.i+=1;true}else{false}}
 fn string(&mut self)->PRes<Vec<u16>>{
 let mut value=Vec::new();self.i+=1;
 loop{match self.b(){
 None=>return self.fail("string-syntax","Invalid JSON string or missing closing quote."),
 Some(b'"')=>{self.i+=1;return Ok(value)},
 Some(b'\\')=>{self.i+=1;let escaped=match self.b(){Some(b'"')=>34,Some(b'\\')=>92,Some(b'/')=>47,Some(b'b')=>8,Some(b'f')=>12,Some(b'n')=>10,Some(b'r')=>13,Some(b't')=>9,Some(b'u')=>{
 self.i+=1;let mut v=0u16;for _ in 0..4{let Some(d)=self.b().and_then(|b|(b as char).to_digit(16))else{return self.fail("string-syntax","Invalid Unicode escape.")};v=v*16+d as u16;self.i+=1;}value.push(v);continue
 },_=>return self.fail("string-syntax","Invalid JSON escape.")};value.push(escaped);self.i+=1},
 Some(b) if b<32=>return self.fail("string-syntax","Control character in JSON string."),
 Some(_)=>{let c=self.s[self.i..].chars().next().unwrap();value.extend_from_slice(c.encode_utf16(&mut [0u16;2]));self.i+=c.len_utf8();}
 }}
 }
 fn number(&mut self)->PRes<String>{
 let start=self.i;self.consume(b'-');
 if self.consume(b'0'){}else if matches!(self.b(),Some(b'1'..=b'9')){while matches!(self.b(),Some(b'0'..=b'9')){self.i+=1}}else{return self.fail("expected-value","Expected JSON number.")}
 if self.consume(b'.'){if !matches!(self.b(),Some(b'0'..=b'9')){return self.fail("expected-value","Expected decimal digits.")}while matches!(self.b(),Some(b'0'..=b'9')){self.i+=1}}
 if matches!(self.b(),Some(b'e'|b'E')){self.i+=1;if matches!(self.b(),Some(b'+'|b'-')){self.i+=1}if !matches!(self.b(),Some(b'0'..=b'9')){return self.fail("expected-value","Expected exponent digits.")}while matches!(self.b(),Some(b'0'..=b'9')){self.i+=1}}
 if self.i-start>self.limits.number{return Err(Problem{code:"number-limit",msg:"Number token exceeds supported bounds.",pos:start})}Ok(self.s[start..self.i].to_owned())
 }
 fn node(&mut self,depth:usize)->PRes<Node>{
 if check(self.cancel).is_err(){return self.fail("cancelled","Operation cancelled")}
 self.ws();let start=self.i;if depth>self.limits.depth{return self.fail("depth-limit","Document exceeds nesting limit.")}if self.nodes>=self.limits.nodes{return self.fail("node-limit","Document exceeds node limit.")}self.nodes+=1;self.depth=self.depth.max(depth);
 let kind=match self.b(){
 Some(b'{')=>{self.i+=1;self.ws();let mut members=vec![];let mut seen=HashMap::<Vec<u16>,usize>::new();if !self.consume(b'}'){loop{
 self.ws();let offset=self.i;if self.b()!=Some(b'"'){return self.fail("expected-key","Expected a quoted object key.")}let key=self.string()?;self.ws();if !self.consume(b':'){return self.fail("expected-colon","Expected a colon after the object key.")}let node=self.node(depth+1)?;
 if let Some(first)=seen.get(&key){self.duplicates+=1;if self.issues.len()<500{let mut issue=loc(&self.chars,&self.lines,offset);issue["code"]=json!("duplicate-key");issue["message"]=json!("Duplicate object key in the same object; key and values omitted.");issue["first_occurrence"]=loc(&self.chars,&self.lines,*first);self.issues.push(issue);}}else{seen.insert(key.clone(),offset);}
 members.push(Member{key,offset,node});self.ws();if self.consume(b'}'){break}if !self.consume(b','){return self.fail("expected-comma-object","Expected a comma or closing object brace.")}
 }}Kind::Object(members)},
 Some(b'[')=>{self.i+=1;self.ws();let mut items=vec![];if !self.consume(b']'){loop{items.push(self.node(depth+1)?);self.ws();if self.consume(b']'){break}if !self.consume(b','){return self.fail("expected-comma-array","Expected a comma or closing array bracket.")}}}Kind::Array(items)},
 Some(b'"')=>Kind::String(self.string()?),
 Some(b'-'|b'0'..=b'9')=>Kind::Number(self.number()?),
 _ if self.s[self.i..].starts_with("true")=>{self.i+=4;Kind::Bool(true)},
 _ if self.s[self.i..].starts_with("false")=>{self.i+=5;Kind::Bool(false)},
 _ if self.s[self.i..].starts_with("null")=>{self.i+=4;Kind::Null},
 _=>return self.fail("expected-value","Expected a JSON value; nonstandard constants/comments are not accepted.")
 };Ok(Node{kind,offset:start})
 }
}
pub fn parse_with(text:&str,limits:Limits,cancel:Option<&AtomicBool>)->Res<Document>{
 if text.len()>limits.bytes{return Err("Text exceeds input limit".into())}check(cancel)?;
 let mut chars=Vec::with_capacity(text.len());let mut lines=vec![0];let mut prev_cr=false;
 for (i,c) in text.char_indices(){let at=chars.len();chars.push(i as u32);if c=='\n'{if prev_cr{*lines.last_mut().unwrap()=at+1}else{lines.push(at+1)}}else if c=='\r'{lines.push(at+1)}prev_cr=c=='\r';}
 let mut p=Parser{s:text,i:0,nodes:0,depth:0,duplicates:0,issues:vec![],chars,lines,limits,cancel};
 let result=p.node(0).and_then(|n|{p.ws();if p.i!=text.len(){p.fail("trailing-content","Unexpected content after root JSON value.")}else{Ok(n)}});
 let mut complete=true;let mut syntax=Some(true);let root=match result{Ok(n)=>Some(n),Err(e)=>{if e.code=="cancelled"{return Err(e.msg.into())}if e.code.ends_with("-limit"){complete=false;syntax=None}else{syntax=Some(false)}let mut issue=loc(&p.chars,&p.lines,e.pos);issue["code"]=json!(e.code);issue["message"]=json!(e.msg);p.issues.push(issue);None}};
 let report=json!({"version":"0.2.0","complete":complete,"syntax_valid":syntax,"valid":syntax==Some(true)&&p.duplicates==0,"duplicate_keys":p.duplicates,"node_count":p.nodes,"maximum_depth":p.depth,"root_kind":root.as_ref().map(Node::kind),"issues":p.issues,"duplicate_diagnostics_truncated":p.duplicates>p.issues.iter().filter(|x|x["code"]=="duplicate-key").count(),"privacy":"No JSON property names, values, fragments or source paths in default diagnostics."});
 Ok(Document{root,report,chars:p.chars,lines:p.lines})
}
pub fn parse(text:&str,cancel:Option<&AtomicBool>)->Res<Document>{parse_with(text,Limits::default(),cancel)}
pub fn quote_utf16(s:&[u16])->String{
 let mut out=String::from("\"");for &c in s{match c{34=>out.push_str("\\\""),92=>out.push_str("\\\\"),8=>out.push_str("\\b"),12=>out.push_str("\\f"),10=>out.push_str("\\n"),13=>out.push_str("\\r"),9=>out.push_str("\\t"),32..=126=>out.push(char::from_u32(c as u32).unwrap()),_=>out.push_str(&format!("\\u{c:04x}"))}}out.push('"');out
}
fn add(out:&mut String,s:&str)->Res<()>{if out.len()+s.len()>MAX_FORMAT{return Err("Formatted output exceeds 32 MiB".into())}out.push_str(s);Ok(())}
fn render(n:&Node,out:&mut String,pretty:bool,indent:usize,depth:usize,cancel:Option<&AtomicBool>)->Res<()>{
 check(cancel)?;
 let newline=|out:&mut String,d:usize|if pretty{add(out,&format!("\n{}"," ".repeat(d*indent)))}else{Ok(())};
 match &n.kind{Kind::Object(m)=>{add(out,"{")?;for (i,m) in m.iter().enumerate(){if i>0{add(out,",")?}newline(out,depth+1)?;add(out,&quote_utf16(&m.key))?;add(out,if pretty{": "}else{":"})?;render(&m.node,out,pretty,indent,depth+1,cancel)?;}if !m.is_empty(){newline(out,depth)?}add(out,"}")},
 Kind::Array(a)=>{add(out,"[")?;for(i,v)in a.iter().enumerate(){if i>0{add(out,",")?}newline(out,depth+1)?;render(v,out,pretty,indent,depth+1,cancel)?;}if !a.is_empty(){newline(out,depth)?}add(out,"]")},
 Kind::String(s)=>add(out,&quote_utf16(s)),Kind::Number(s)=>add(out,s),Kind::Bool(v)=>add(out,if *v{"true"}else{"false"}),Kind::Null=>add(out,"null")}
}
pub fn format(doc:&Document,style:&str,indent:usize,cancel:Option<&AtomicBool>)->Res<String>{
 if doc.report["valid"]!=true{return Err("Formatting requires valid complete JSON with no duplicate keys".into())}if !["pretty","compact"].contains(&style)||![2,4].contains(&indent){return Err("Choose pretty/compact and indent 2 or 4".into())}
 let mut s=String::new();render(doc.root.as_ref().ok_or("Missing root")?,&mut s,style=="pretty",indent,0,cancel)?;if style=="pretty"{add(&mut s,"\n")?}Ok(s)
}
