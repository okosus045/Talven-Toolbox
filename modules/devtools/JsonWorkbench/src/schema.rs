//! Deliberately supported local schema subset; unsupported semantics are indeterminate.
use crate::parser::*;use num_bigint::BigInt;use serde_json::{json,Value};use std::{sync::atomic::{AtomicBool,Ordering},time::{Instant,Duration}};
const DIALECTS:[&str;6]=["http://json-schema.org/draft-07/schema#","http://json-schema.org/draft-07/schema","https://json-schema.org/draft/2019-09/schema","https://json-schema.org/draft/2019-09/schema#","https://json-schema.org/draft/2020-12/schema","https://json-schema.org/draft/2020-12/schema#"];
fn response(status:&str,valid:Option<bool>,issues:Vec<Value>)->Value{json!({"status":status,"valid":valid,"issues":issues,"engine":"Local bounded schema subset; unsupported keywords provide no conclusion."})}
fn policy(n:&Node,d:&Document,issues:&mut Vec<Value>){
 match &n.kind{Kind::Object(m)=>for m in m{let k=String::from_utf16_lossy(&m.key);let code=if matches!(k.as_str(),"$ref"|"$dynamicRef"|"$recursiveRef")&&!m.node.text().is_some_and(|s|s.starts_with('#')){Some("external-ref-blocked")}else if k=="$schema"&&!m.node.text().is_some_and(|s|DIALECTS.contains(&s.as_str())){Some("unsupported-dialect")}else{None};
 if let Some(c)=code{if issues.len()<100{let mut v=d.location(m.offset);v["code"]=json!(c);v["message"]=json!("Only supported local fragment schema policy is allowed.");issues.push(v);}}policy(&m.node,d,issues)},Kind::Array(a)=>for n in a{policy(n,d,issues)},_=>{}}
}
type SRes<T>=Result<T,&'static str>;
fn dec(s:&str)->SRes<(BigInt,i32)>{
 let (mant,exp)=if let Some((m,e))=s.split_once(['e','E']){(m,e.parse::<i32>().map_err(|_|"validation-unavailable")?)}else{(s,0)};
 let scale=mant.split_once('.').map_or(0,|(_,f)|f.len()as i32)-exp.clamp(-4096,4096);if exp.unsigned_abs()>1024||scale.unsigned_abs()>1024{return Err("validation-unavailable")}
 let raw=mant.replace('.',"");let n=raw.parse::<BigInt>().map_err(|_|"validation-unavailable")?;Ok((n,scale))
}
fn align(a:(BigInt,i32),b:(BigInt,i32))->(BigInt,BigInt){let scale=a.1.max(b.1);(a.0*BigInt::from(10).pow((scale-a.1)as u32),b.0*BigInt::from(10).pow((scale-b.1)as u32))}
fn number(n:&Node)->SRes<(BigInt,i32)>{if let Kind::Number(s)=&n.kind{dec(s)}else{Err("schema-invalid")}}
fn integer(n:&Node)->SRes<bool>{if let Kind::Number(s)=&n.kind{let(n,d)=dec(s)?;Ok(d<=0||n%BigInt::from(10).pow(d as u32)==BigInt::from(0))}else{Ok(false)}}
fn bound(n:&Node)->SRes<usize>{if !integer(n)?{return Err("schema-invalid")}let (n,d)=number(n)?;let v=if d>0{n/BigInt::from(10).pow(d as u32)}else{n*BigInt::from(10).pow((-d)as u32)};let v=v.to_string();if v.starts_with('-'){return Err("schema-invalid")}Ok(v.parse().unwrap_or(usize::MAX))}
fn equal(a:&Node,b:&Node,ctx:&mut Context)->SRes<bool>{ctx.tick()?;match(&a.kind,&b.kind){
 (Kind::Number(x),Kind::Number(y))=>{let(a,b)=align(dec(x)?,dec(y)?);Ok(a==b)}
 (Kind::String(a),Kind::String(b))=>Ok(a==b),(Kind::Bool(a),Kind::Bool(b))=>Ok(a==b),(Kind::Null,Kind::Null)=>Ok(true),
 (Kind::Array(a),Kind::Array(b))=>{if a.len()!=b.len(){return Ok(false)}for(x,y)in a.iter().zip(b){if !equal(x,y,ctx)?{return Ok(false)}}Ok(true)},
 (Kind::Object(a),Kind::Object(b))=>{if a.len()!=b.len(){return Ok(false)}for x in a{ctx.tick()?;let Some(y)=b.iter().find(|y|y.key==x.key)else{return Ok(false)};if !equal(&x.node,&y.node,ctx)?{return Ok(false)}}Ok(true)},_=>Ok(false)}}
fn is_type(n:&Node,t:&str)->SRes<bool>{match t{"integer"=>integer(n),"object"|"array"|"string"|"boolean"|"null"|"number"=>Ok(n.kind()==t),_=>Err("schema-invalid")}}
fn member<'a>(n:&'a Node,key:&[u16])->Option<&'a Node>{if let Kind::Object(o)=&n.kind{o.iter().find(|m|m.key==key).map(|m|&m.node)}else{None}}
fn decode_fragment(s:&str)->Option<String>{let mut b=vec![];let mut pos=0;let raw=s.as_bytes();while pos<raw.len(){if raw[pos]==b'%'{let hi=(*raw.get(pos+1)?as char).to_digit(16)?;let lo=(*raw.get(pos+2)?as char).to_digit(16)?;b.push((hi*16+lo)as u8);pos+=3}else{b.push(raw[pos]);pos+=1}}String::from_utf8(b).ok()}
fn resolve<'a>(root:&'a Node,s:&str)->Option<&'a Node>{let s=decode_fragment(s.strip_prefix('#')?)?;if s.is_empty(){return Some(root)}let mut n=root;for p in s.strip_prefix('/')?.split('/'){let k=p.replace("~1","/").replace("~0","~");n=match &n.kind{Kind::Object(_)=>n.get(&k)?,Kind::Array(a)=>a.get(k.parse::<usize>().ok()?)?,_=>return None}}Some(n)}
fn check_shape(n:&Node,ctx:&mut Context,depth:usize)->SRes<()>{
 ctx.tick()?;if depth>128{return Err("validation-unavailable")}let Kind::Object(m)=&n.kind else{return if matches!(n.kind,Kind::Bool(_)){Ok(())}else{Err("schema-invalid")}};
 for x in m{ctx.tick()?;let k=String::from_utf16(&x.key).map_err(|_|"schema-invalid")?;let v=&x.node;
 match k.as_str(){
 "$schema"|"$ref"=>{if v.text().is_none(){return Err("schema-invalid")}},
 "$defs"|"definitions"|"properties"=>{let Kind::Object(o)=&v.kind else{return Err("schema-invalid")};for m in o{check_shape(&m.node,ctx,depth+1)?}},
 "items" if matches!(v.kind,Kind::Array(_))=>return Err("validation-unavailable"),
 "additionalProperties"|"items"|"not"|"if"|"then"|"else"=>check_shape(v,ctx,depth+1)?,
 "allOf"|"anyOf"|"oneOf"|"prefixItems"=>{let Kind::Array(a)=&v.kind else{return Err("schema-invalid")};if a.is_empty(){return Err("schema-invalid")}for n in a{check_shape(n,ctx,depth+1)?}},
 "type"=>{let validate=|v:&Node|if v.text().is_some_and(|s|["integer","object","array","string","boolean","null","number"].contains(&s.as_str())){Ok(())}else{Err("schema-invalid")};if let Kind::Array(a)=&v.kind{if a.is_empty(){return Err("schema-invalid")}let mut seen=std::collections::HashSet::new();for v in a{validate(v)?;if !seen.insert(v.text().unwrap()){return Err("schema-invalid")}}}else{validate(v)?}},
 "required"=>{let Kind::Array(a)=&v.kind else{return Err("schema-invalid")};let mut seen=std::collections::HashSet::new();for v in a{if let Kind::String(s)=&v.kind{if !seen.insert(s){return Err("schema-invalid")}}else{return Err("schema-invalid")}}},
 "enum"=>{if !matches!(&v.kind,Kind::Array(a) if !a.is_empty()){return Err("schema-invalid")}},
 "const"|"default"=>{},
 "title"|"description"|"$comment"=>{if v.text().is_none(){return Err("schema-invalid")}},
 "examples"=>{if !matches!(v.kind,Kind::Array(_)){return Err("schema-invalid")}},
 "deprecated"|"readOnly"|"writeOnly"=>{if !matches!(v.kind,Kind::Bool(_)){return Err("schema-invalid")}},
 "minimum"|"maximum"|"exclusiveMinimum"|"exclusiveMaximum"=>{number(v)?;},
 "multipleOf"=>{if number(v)?.0<=BigInt::from(0){return Err("schema-invalid")}},
 "minLength"|"maxLength"|"minItems"|"maxItems"|"minProperties"|"maxProperties"=>{bound(v)?;},
 "uniqueItems"=>{if !matches!(v.kind,Kind::Bool(_)){return Err("schema-invalid")}},
 _=>return Err("validation-unavailable")
 }
 }Ok(())
}
struct Context<'a>{root:&'a Node,doc:&'a Document,cancel:Option<&'a AtomicBool>,steps:usize,deadline:Instant,draft7:bool,prefix_allowed:bool}
impl Context<'_>{
 fn tick(&mut self)->SRes<()>{self.steps+=1;if self.steps>200_000||self.cancel.is_some_and(|c|c.load(Ordering::Relaxed))||Instant::now()>self.deadline{Err("validation-unavailable")}else{Ok(())}}
}
fn issue(ctx:&Context,n:&Node,k:&str)->Value{let mut v=ctx.doc.location(n.offset);v["keyword"]=json!(k);v["code"]=json!("schema-violation");v["message"]=json!("Instance does not satisfy schema keyword; values and property path omitted.");v}
fn push(issues:&mut Vec<Value>,ctx:&Context,n:&Node,key:&str){if issues.len()<100{issues.push(issue(ctx,n,key))}}
fn validate(n:&Node,s:&Node,ctx:&mut Context,issues:&mut Vec<Value>,depth:usize)->SRes<()>{
 ctx.tick()?;if depth>128{return Err("validation-unavailable")}if let Kind::Bool(v)=s.kind{if !v{push(issues,ctx,n,"false-schema")}return Ok(())}
 let Kind::Object(m)=&s.kind else{return Err("schema-invalid")};
 if let Some(reference)=s.get("$ref"){let target=resolve(ctx.root,&reference.text().ok_or("schema-invalid")?).ok_or("validation-unavailable")?;check_shape(target,ctx,depth+1)?;validate(n,target,ctx,issues,depth+1)?;if ctx.draft7{return Ok(())}}
 for x in m{ctx.tick()?;let k=String::from_utf16_lossy(&x.key);let v=&x.node;
 let mut fail=false;match k.as_str(){
 "type"=>{let mut ok=false;if let Kind::Array(a)=&v.kind{for t in a{ok|=is_type(n,&t.text().ok_or("schema-invalid")?)?}}else{ok=is_type(n,&v.text().ok_or("schema-invalid")?)?}fail=!ok},
 "const"=>fail=!equal(n,v,ctx)?,"enum"=>{if let Kind::Array(a)=&v.kind{let mut found=false;for v in a{if equal(n,v,ctx)?{found=true;break}}fail=!found}},
 "minimum"|"maximum"|"exclusiveMinimum"|"exclusiveMaximum"|"multipleOf"=>if let Kind::Number(raw)=&n.kind{let(a,b)=align(dec(raw)?,number(v)?);fail=match k.as_str(){"minimum"=>a<b,"maximum"=>a>b,"exclusiveMinimum"=>a<=b,"exclusiveMaximum"=>a>=b,_=>a%b!=BigInt::from(0)}},
 "minLength"|"maxLength"=>if let Kind::String(text)=&n.kind{let count=char::decode_utf16(text.iter().copied()).count();let limit=bound(v)?;fail=if k=="minLength"{count<limit}else{count>limit}},
 "minItems"|"maxItems"=>if let Kind::Array(a)=&n.kind{let limit=bound(v)?;fail=if k=="minItems"{a.len()<limit}else{a.len()>limit}},
 "minProperties"|"maxProperties"=>if let Kind::Object(a)=&n.kind{let limit=bound(v)?;fail=if k=="minProperties"{a.len()<limit}else{a.len()>limit}},
 "required"=>if let Kind::Object(_)=&n.kind{if let Kind::Array(req)=&v.kind{if let Kind::Object(o)=&n.kind{if o.len().saturating_mul(req.len())>1_000_000{return Err("validation-unavailable")}}for x in req{ctx.tick()?;if let Kind::String(key)=&x.kind{if member(n,key).is_none(){fail=true}}}}},
 "properties"=>if let Kind::Object(_)=&n.kind{if let Kind::Object(props)=&v.kind{if let Kind::Object(o)=&n.kind{if o.len().saturating_mul(props.len())>1_000_000{return Err("validation-unavailable")}}for x in props{ctx.tick()?;if let Some(child)=member(n,&x.key){validate(child,&x.node,ctx,issues,depth+1)?}}}},
 "additionalProperties"=>if let Kind::Object(o)=&n.kind{let props=s.get("properties");if let Some(Node{kind:Kind::Object(p),..})=props{if o.len().saturating_mul(p.len())>1_000_000{return Err("validation-unavailable")}}for x in o{ctx.tick()?;if props.and_then(|p|member(p,&x.key)).is_none(){validate(&x.node,v,ctx,issues,depth+1)?}}},
 "items"=>if let Kind::Array(a)=&n.kind{let start=s.get("prefixItems").and_then(|n|if let Kind::Array(v)=&n.kind{Some(v.len())}else{None}).unwrap_or(0);for item in a.iter().skip(start){validate(item,v,ctx,issues,depth+1)?}},
 "prefixItems"=>{if !ctx.prefix_allowed{return Err("validation-unavailable")}if let (Kind::Array(a),Kind::Array(b))=(&n.kind,&v.kind){for (x,y) in a.iter().zip(b){validate(x,y,ctx,issues,depth+1)?}}},
 "uniqueItems"=>if matches!(v.kind,Kind::Bool(true)){if let Kind::Array(a)=&n.kind{for i in 0..a.len(){for j in 0..i{if equal(&a[i],&a[j],ctx)?{fail=true;break}}if fail{break}}}},
 "allOf"|"anyOf"|"oneOf"=>if let Kind::Array(a)=&v.kind{let mut passed=0;for child in a{let mut local=vec![];validate(n,child,ctx,&mut local,depth+1)?;if local.is_empty(){passed+=1}else if k=="allOf"{for i in local{if issues.len()<100{issues.push(i)}}}}
 fail=match k.as_str(){"anyOf"=>passed==0,"oneOf"=>passed!=1,_=>false}},
 "not"=>{let mut local=vec![];validate(n,v,ctx,&mut local,depth+1)?;fail=local.is_empty()},
 "if"=>{let mut local=vec![];validate(n,v,ctx,&mut local,depth+1)?;if let Some(child)=s.get(if local.is_empty(){"then"}else{"else"}){validate(n,child,ctx,issues,depth+1)?}},
 _=>{}
 }if fail{push(issues,ctx,n,&k)}
 }Ok(())
}
pub fn schema_check(instance:&Document,schema:&Document,cancel:Option<&AtomicBool>)->Value{
 if instance.report["valid"]!=true{return response("instance-invalid",None,vec![])}if schema.report["valid"]!=true{return response("schema-invalid",None,vec![])}
 let root=schema.root.as_ref().unwrap();let mut blocked=vec![];policy(root,schema,&mut blocked);if !blocked.is_empty(){return response("policy-blocked",None,blocked)}
 let dialect=root.get("$schema").and_then(Node::text);let draft7=dialect.as_ref().is_some_and(|s|s.contains("draft-07"));let prefix_allowed=dialect.as_ref().is_none_or(|s|s.contains("2020-12"));
 let mut ctx=Context{root,doc:instance,cancel,steps:0,deadline:Instant::now()+Duration::from_secs(12),draft7,prefix_allowed};if let Err(e)=check_shape(root,&mut ctx,0){return response(e,None,vec![])}
 let mut issues=vec![];if let Err(e)=validate(instance.root.as_ref().unwrap(),root,&mut ctx,&mut issues,0){return response(e,None,vec![])}if issues.is_empty(){response("valid",Some(true),issues)}else{response("violations",Some(false),issues)}
}
