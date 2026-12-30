use serde_json::{json,Value};use std::{collections::{BTreeMap,HashMap},sync::atomic::{AtomicBool,Ordering},time::{Instant,Duration}};use base64::Engine;
pub const MAX_SIZE:usize=16*1024*1024;pub const MAX_PARTS:usize=2000;pub const MAX_DEPTH:usize=40;pub const MAX_HEADERS:usize=3000;pub const MAX_AUTH:usize=200;pub type Res<T>=Result<T,String>;
const KNOWN:&str="from sender to cc bcc reply-to subject date message-id mime-version content-type content-transfer-encoding content-disposition received return-path authentication-results arc-authentication-results dkim-signature arc-seal arc-message-signature received-spf list-unsubscribe";
const SINGLE:&str="from sender subject date message-id mime-version content-type content-transfer-encoding";
const MIME:&str="text/plain text/html text/csv text/markdown text/xml text/calendar text/rtf application/octet-stream application/pdf application/json application/xml application/zip application/x-zip-compressed application/gzip application/x-7z-compressed application/x-rar-compressed application/msword application/vnd.ms-excel application/vnd.ms-powerpoint application/vnd.openxmlformats-officedocument.wordprocessingml.document application/vnd.openxmlformats-officedocument.spreadsheetml.sheet application/vnd.openxmlformats-officedocument.presentationml.presentation application/pkcs7-mime application/pkcs7-signature application/pgp-encrypted application/pgp-signature image/png image/jpeg image/gif image/webp image/bmp image/tiff image/svg+xml audio/mpeg audio/wav audio/ogg video/mp4 video/mpeg video/webm video/quicktime multipart/mixed multipart/alternative multipart/related multipart/digest multipart/report multipart/signed multipart/encrypted multipart/parallel message/rfc822 message/delivery-status message/partial message/external-body";
const MAJOR:&str="text application image audio video multipart message font model example";
const EXT:&str="pdf png jpg jpeg gif webp bmp tiff svg txt csv html htm xml json zip rar 7z gz tar doc docx xls xlsx ppt pptx mp3 wav mp4 mkv mov eml exe dll msi bat cmd ps1 js jse vbs scr com lnk url apk jar sh iso hta wsf";
const EXEC:&str="exe dll msi bat cmd ps1 js jse vbs scr com lnk url apk jar sh hta wsf";
const AUTH_METHODS:&str="spf dkim dmarc arc iprev auth compauth";
const AUTH_STATUSES:&str="pass fail softfail neutral none temperror permerror policy hardfail bestguesspass nxdomain unknown";
fn in_list(s:&str,list:&str)->bool{list.split_whitespace().any(|v|v==s)}
fn safe_mime(s:&str)->String{let s=s.trim().to_ascii_lowercase();if in_list(&s,MIME){return s}if let Some((a,b))=s.split_once('/'){if !b.is_empty()&&b.len()<=60&&b.bytes().all(|c|c.is_ascii_alphanumeric()||b"!#$&^_.+-".contains(&c))&&in_list(a,MAJOR){return format!("{a}/other")}}"unknown/unknown".into()}
struct Context<'a>{cancel:Option<&'a AtomicBool>,deadline:Instant,steps:usize}
impl Context<'_>{fn ck(&mut self)->Res<()>{self.steps+=1;if self.cancel.is_some_and(|c|c.load(Ordering::Relaxed)){return Err("Audit cancelled".into())}if Instant::now()>=self.deadline||self.steps>4_000_000{return Err("EML audit timed out or work limit reached; result incomplete".into())}Ok(())}}
fn row(out:&mut Value,severity:&str,code:&str,message:&str,part:Option<&str>){let mut r=json!({"severity":severity,"code":code,"message":message});if let Some(p)=part{r["part"]=json!(p)}out["findings"].as_array_mut().unwrap().push(r);}
fn trim_ascii(s:&[u8])->&[u8]{let a=s.iter().position(|b|!b.is_ascii_whitespace()).unwrap_or(s.len());let e=s.iter().rposition(|b|!b.is_ascii_whitespace()).map_or(a,|i|i+1);&s[a..e]}
fn next_line(b:&[u8],i:&mut usize)->(usize,usize){
 let start=*i;while *i<b.len()&&!matches!(b[*i],b'\r'|b'\n'){*i+=1}let end=*i;if *i<b.len(){let c=b[*i];*i+=1;if c==b'\r'&&b.get(*i)==Some(&b'\n'){*i+=1}}(start,end)
}
struct Headers{rows:Vec<(String,String)>,body:usize,defects:usize,partial:bool}
impl Headers{fn get(&self,key:&str)->Option<&str>{self.rows.iter().find(|(k,_)|k==key).map(|(_,v)|v.as_str())}fn all<'a>(&'a self,key:&'a str)->impl Iterator<Item=&'a str>{self.rows.iter().filter(move|(k,_)|k==key).map(|(_,v)|v.as_str())}}
fn headers(b:&[u8],ctx:&mut Context)->Res<Headers>{
 let mut h=Headers{rows:vec![],body:b.len(),defects:0,partial:false};let mut i=0;
 while i<b.len(){if i%4096==0||h.rows.len()%64==0{ctx.ck()?}let(start,end)=next_line(b,&mut i);let line=&b[start..end];if line.is_empty(){h.body=i;return Ok(h)}if start>2*1024*1024{h.partial=true;h.defects+=1;h.body=b.len();return Ok(h)}
 if matches!(line.first(),Some(b' '|b'\t')){if let Some((_,last))=h.rows.last_mut(){let v=String::from_utf8_lossy(trim_ascii(line));if last.len()+v.len()<65536{last.push(' ');last.push_str(&v)}else{h.partial=true}}else{h.defects+=1}continue}
 let Some(colon)=line.iter().position(|&b|b==b':')else{h.defects+=1;h.body=start;return Ok(h)};
 let name=&line[..colon];if name.is_empty()||name.len()>128||name.iter().any(|c|!c.is_ascii_graphic()||*c==b':'){h.defects+=1;h.body=start;return Ok(h)}
 if h.rows.len()>=MAX_HEADERS{h.partial=true;h.body=b.len();return Ok(h)}
 let name=String::from_utf8_lossy(name).to_ascii_lowercase();let value=trim_ascii(&line[colon+1..]);let relevant=matches!(name.as_str(),"content-type"|"content-disposition"|"content-transfer-encoding"|"authentication-results"|"arc-authentication-results"|"received-spf");
 if relevant&&value.len()>65536{h.partial=true}
 let value=if relevant{String::from_utf8_lossy(&value[..value.len().min(65536)]).into_owned()}else{String::new()};
 h.rows.push((name,value));
 }h.defects+=1;Ok(h)
}
fn split_params(s:&str)->Vec<String>{let mut a=vec![];let mut buf=String::new();let(mut quote,mut esc,mut comment)=(false,false,0usize);for c in s.chars(){if esc{buf.push(c);esc=false;continue}if c=='\\'&&quote{esc=true;continue}if c=='"'&&comment==0{quote=!quote;continue}if !quote{if c=='(' {comment+=1;continue}if c==')'&&comment>0{comment-=1;continue}if comment>0{continue}if c==';'{a.push(std::mem::take(&mut buf));continue}}buf.push(c)}a.push(buf);a}
fn params(s:&str)->(String,HashMap<String,String>){let parts=split_params(s);let base=parts.first().map_or("",|s|s.trim()).to_ascii_lowercase();let mut map=HashMap::new();for p in parts.into_iter().skip(1){if let Some((k,v))=p.split_once('='){map.entry(k.trim().to_ascii_lowercase()).or_insert_with(||v.trim().to_owned());}}(base,map)}
fn percent(s:&str)->Option<Vec<u8>>{let b=s.as_bytes();let mut o=vec![];let mut i=0;while i<b.len(){if b[i]==b'%' {let a=(*b.get(i+1)?as char).to_digit(16)?;let c=(*b.get(i+2)?as char).to_digit(16)?;o.push((a*16+c)as u8);i+=3}else{o.push(b[i]);i+=1}}Some(o)}
fn decode_header(bytes:&[u8],charset:&str)->Option<String>{if charset.eq_ignore_ascii_case("utf-8")||charset.eq_ignore_ascii_case("us-ascii"){return String::from_utf8(bytes.to_vec()).ok()}let enc=encoding_rs::Encoding::for_label(charset.as_bytes())?;enc.decode_without_bom_handling_and_without_replacement(bytes).map(|s|s.into_owned())}
fn rfc2231(s:&str)->Option<String>{let mut t=s.splitn(3,'\'');let charset=t.next()?;t.next()?;let body=t.next()?;decode_header(&percent(body)?,charset)}
fn decode_word(s:&str)->String{
 // RFC 2047 encoded words only for explicit filename metadata; never body.
 let mut out=String::new();let mut tail=s;while let Some(i)=tail.find("=?"){out.push_str(&tail[..i]);let rest=&tail[i+2..];let Some((charset,r))=rest.split_once('?')else{out.push_str(&tail[i..]);return out};let Some((mode,r))=r.split_once('?')else{out.push_str(&tail[i..]);return out};let Some(end)=r.find("?=")else{out.push_str(&tail[i..]);return out};
 let payload=&r[..end];let decoded=if mode.eq_ignore_ascii_case("b"){base64::engine::general_purpose::STANDARD.decode(payload).ok()}else if mode.eq_ignore_ascii_case("q"){percent(&payload.replace('_'," ").replace('=',"%"))}else{None};
 if let Some(t)=decoded.and_then(|b|decode_header(&b,charset)){out.push_str(&t)}else{out.push_str("=?");out.push_str(charset);out.push('?');out.push_str(mode);out.push('?');out.push_str(payload);out.push_str("?=")}
 tail=&r[end+2..];}out.push_str(tail);out
}
fn filename(m:&HashMap<String,String>,key:&str)->Option<String>{
 if let Some(s)=m.get(&format!("{key}*")).and_then(|s|rfc2231(s)){return Some(s)}
 if m.contains_key(&format!("{key}*0"))||m.contains_key(&format!("{key}*0*")){let mut combined=String::new();let mut encoded=false;for n in 0..64{if let Some(v)=m.get(&format!("{key}*{n}*")){encoded=true;combined.push_str(v)}else if let Some(v)=m.get(&format!("{key}*{n}")){combined.push_str(v)}else{break}}if encoded{if let Some(s)=rfc2231(&combined){return Some(s)}}else{return Some(combined)}}
 m.get(key).map(|s|decode_word(s))
}
fn indicators(s:Option<&str>)->(Option<String>,bool,bool,bool){
 let Some(s)=s.filter(|s|!s.is_empty())else{return(None,false,false,false)};let s=s.replace('\\',"/").to_lowercase();let parts:Vec<_>=s.rsplit('/').next().unwrap_or("").split('.').collect();let suffix=if parts.len()>1{parts.last().copied().unwrap_or("")}else{""};let ext=if in_list(suffix,EXT){Some(format!(".{suffix}"))}else if !suffix.is_empty(){Some("other".into())}else{None};let exec=in_list(suffix,EXEC);let double=exec&&parts.len()>2&&in_list(parts[parts.len()-2],"pdf png jpg jpeg doc docx txt xlsx mp3 mp4");let path=s.starts_with('/')||s.as_bytes().get(1)==Some(&b':')||s.split('/').any(|p|p=="..");(ext,exec,double,path)
}
fn expected(ext:&str,mime:&str)->bool{let set=match ext{".pdf"=>"application/pdf",".png"=>"image/png",".jpg"|".jpeg"=>"image/jpeg",".gif"=>"image/gif",".webp"=>"image/webp",".svg"=>"image/svg+xml",".html"|".htm"=>"text/html",".zip"=>"application/zip application/x-zip-compressed",".txt"=>"text/plain",".csv"=>"text/csv text/plain application/csv",".eml"=>"message/rfc822",_=>return true};mime=="application/octet-stream"||in_list(mime,set)}
fn auth_segments(value:&str)->Vec<String>{let mut result=vec![];let mut buffer=String::new();let(mut depth,mut quote,mut escape)=(0usize,false,false);for ch in value.chars().take(65536){if escape{escape=false;continue}if ch=='\\'&&(depth>0||quote){escape=true;continue}if depth>0{if ch=='('{depth+=1}else if ch==')'{depth-=1}continue}if quote{if ch=='"'{quote=false}continue}if ch=='"'{quote=true;continue}if ch=='(' {depth=1;continue}if ch==';'{result.push(std::mem::take(&mut buffer))}else{buffer.push(ch)}}result.push(buffer);result}
fn auth(h:&Headers,out:&mut Value){let mut claims=vec![];let mut counts=BTreeMap::new();let mut limited=false;
 for name in ["authentication-results","arc-authentication-results","received-spf"]{let vals:Vec<_>=h.all(name).collect();counts.insert(name,vals.len());if vals.len()>MAX_AUTH{limited=true}
 for v in vals.into_iter().take(MAX_AUTH){if claims.len()>=MAX_AUTH{limited=true;break}let s=v.to_ascii_lowercase();if name=="received-spf"{let status=s.split_whitespace().next().unwrap_or("");if in_list(status,AUTH_STATUSES){claims.push(json!({"header":name,"method":"spf","claimed_result":status}));}}else{for seg in auth_segments(&s).iter().skip(1){if claims.len()>=MAX_AUTH{limited=true;break}if let Some((m,status))=seg.trim().split_once('='){let m=m.trim();let status=status.trim_start().split(|c:char|!(c.is_ascii_alphanumeric()||c=='-'||c=='_')).next().unwrap_or("");if in_list(m,AUTH_METHODS){claims.push(json!({"header":name,"method":m,"claimed_result":if in_list(status,AUTH_STATUSES){status}else{"unknown"}}));}}}}}
 }
 if limited{out["partial"]=json!(true);row(out,"warning","auth-limit","Authentication-result claim enumeration capped.",None)}if !claims.is_empty(){row(out,"info","unverified-auth","Authentication-result values are unverified header claims, not proof of sender authenticity.",None)}out["auth_claims"]=json!(claims);out["auth_header_counts"]=json!(counts)
}
fn base64_stats(body:&[u8],ctx:&mut Context)->Res<(usize,Option<usize>,bool)>{
 let(mut n,mut pads,mut invalid)=(0usize,0usize,false);for(i,&b)in body.iter().enumerate(){if i%65536==0{ctx.ck()?}if matches!(b,b'\r'|b'\n'|b'\t'|b' '){continue}n+=1;if b==b'='{pads+=1;if pads>2{invalid=true}}else if pads>0||!(b.is_ascii_alphanumeric()||matches!(b,b'+'|b'/')){invalid=true}}
 if n%4!=0||pads>n{invalid=true}Ok((body.len(),if invalid{None}else{Some(n/4*3-pads)},invalid))
}
fn children<'a>(body:&'a[u8],boundary:&str,cap:usize,ctx:&mut Context)->Res<(Vec<&'a[u8]>,bool,bool)>{
 if boundary.is_empty()||boundary.len()>200||boundary.contains(['\r','\n']){return Ok((vec![],false,false))}
 let marker=format!("--{boundary}");let mut ranges=vec![];let(mut pos,mut start,mut closed,mut overflow)=(0,None,false,false);let mut steps=0usize;
 while pos<body.len(){steps+=1;if steps%128==0{ctx.ck()?}let(a,b)=next_line(body,&mut pos);let line=trim_ascii(&body[a..b]);
 // Delimiter must begin at start of line; trailing ASCII whitespace allowed.
 if body[a..b].starts_with(marker.as_bytes()){
 let rest=&line[marker.len()..];if rest.is_empty()||rest==b"--"{
 if let Some(s)=start.take(){if ranges.len()>=cap{overflow=true;break}let mut e=a;if body.get(e.wrapping_sub(1))==Some(&b'\n'){e-=1;if body.get(e.wrapping_sub(1))==Some(&b'\r'){e-=1}}else if body.get(e.wrapping_sub(1))==Some(&b'\r'){e-=1}ranges.push(&body[s..e.max(s)]);}
 if rest==b"--"{closed=true;break}start=Some(pos);
 }}
 }
 if !closed&&!overflow{if let Some(s)=start{if ranges.len()<cap{ranges.push(&body[s..])}else{overflow=true}}}Ok((ranges,closed,overflow))
}
fn tidy(s:&str)->String{s.chars().take(300).map(|c|if c.is_control()||matches!(c,'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}'){'�'}else{c}).collect()}
pub fn audit_bytes(raw:&[u8],include:bool,timeout:f64,cancel:Option<&AtomicBool>)->Res<Value>{
 if raw.len()>MAX_SIZE{return Err("EML exceeds 16 MiB".into())}if !timeout.is_finite()||!(1. ..=60.).contains(&timeout){return Err("Timeout must be 1–60 seconds".into())}
 let mut ctx=Context{cancel,deadline:Instant::now()+Duration::from_secs_f64(timeout),steps:0};ctx.ck()?;
 let mut out=json!({"schema":1,"file_size":raw.len(),"status":"parsed","partial":false,"header_counts":{},"unknown_header_count":0,"auth_claims":[],"auth_header_counts":{},"parts":[],"mime_counts":{},"part_count":0,"leaf_count":0,"attachment_count":0,"parser_defect_count":0,"filename_disclosure":include,"findings":[]});
 let mut stack=vec![(raw,0usize,"1".to_owned(),false)];let(mut part_count,mut leaf_count,mut attachments,mut defects)=(0,0,0,0);let mut mime_counts=BTreeMap::new();
 while let Some((data,depth,id,digest_default))=stack.pop(){ctx.ck()?;if part_count>=MAX_PARTS{out["partial"]=json!(true);row(&mut out,"warning","part-limit","MIME part limit reached.",None);break}if depth>MAX_DEPTH{out["partial"]=json!(true);row(&mut out,"warning","depth-limit","Nested MIME depth limit reached.",Some(&id));continue}
 part_count+=1;let h=headers(data,&mut ctx)?;let body=&data[h.body.min(data.len())..];if h.partial{out["partial"]=json!(true);row(&mut out,"warning","header-limit","Header enumeration limit exceeded.",Some(&id))}
 if id=="1"{let mut counts=BTreeMap::<String,usize>::new();let mut unknown=0;for(k,_)in &h.rows{if in_list(k,KNOWN){*counts.entry(k.clone()).or_default()+=1}else{unknown+=1}}for k in SINGLE.split_whitespace(){if counts.get(k).copied().unwrap_or(0)>1{row(&mut out,"warning","duplicate-header",&format!("Duplicate {k} field; interpretation may vary."),None)}}if !counts.contains_key("from"){row(&mut out,"info","missing-from","Top-level From field is missing.",None)}
 out["header_counts"]=json!(counts);out["unknown_header_count"]=json!(unknown);auth(&h,&mut out);if !data.windows(2).any(|w|w==b"\n\n")&&!data.windows(4).any(|w|w==b"\r\n\r\n"){row(&mut out,"warning","header-body-separator","No ordinary CRLF/LF header-body separator found.",None)}}
 let (raw_typ,ct)=params(h.get("content-type").unwrap_or(if digest_default{"message/rfc822"}else{"text/plain"}));let typ=safe_mime(&raw_typ);*mime_counts.entry(typ.clone()).or_insert(0)+=1;
 let (disp,cd)=params(h.get("content-disposition").unwrap_or(""));let disposition=match disp.as_str(){""=>None,"inline"=>Some("inline"),"attachment"=>Some("attachment"),_=>Some("other")};
 let name=filename(&cd,"filename").or_else(||filename(&ct,"name"));let(ext,exec,double,path)=indicators(name.as_deref());let attachment=disposition==Some("attachment")||name.is_some();if attachment{attachments+=1;}
 let cte=h.get("content-transfer-encoding").unwrap_or("7bit").trim().to_ascii_lowercase();let safe_cte=if in_list(&cte,"7bit 8bit binary base64 quoted-printable x-uuencode uuencode"){cte.as_str()}else{"other"};
 let mut r=json!({"part":id,"depth":depth,"mime_type":typ,"disposition":disposition,"attachment":attachment,"filename_present":name.is_some(),"extension_hint":ext,"transfer_encoding":safe_cte});
 if include{if let Some(name)=&name{r["filename"]=json!(tidy(name));}}
 if h.defects>0{defects+=h.defects;row(&mut out,"warning","mime-defect","Parser reported MIME/header structure defect(s). Raw diagnostics omitted.",Some(&id))}
 if exec{row(&mut out,"warning","executable-name","Filename extension suggests an executable/script; content was not opened.",Some(&id))}
 if double{row(&mut out,"warning","double-extension","Filename ends with executable extension after a document/media-like extension.",Some(&id))}
 if path{row(&mut out,"warning","attachment-path","Filename contains path-like or traversal components.",Some(&id))}
 if ext.as_deref().is_some_and(|e|!expected(e,&typ))||exec&&(typ.starts_with("image/")||matches!(typ.as_str(),"application/pdf"|"text/plain")){row(&mut out,"warning","type-discrepancy","Filename extension and declared MIME type differ; this is not content identification.",Some(&id))}
 if typ=="text/html"{row(&mut out,"info","html","HTML part present. No rendering, links or remote resources loaded.",Some(&id))}
 let mut nested=false;
 if raw_typ.starts_with("multipart/")&&matches!(cte.as_str(),"7bit"|"8bit"|"binary"){
 let allowance=MAX_PARTS.saturating_sub(part_count+stack.len());let (children,closed,overflow)=children(body,ct.get("boundary").map(String::as_str).unwrap_or(""),allowance,&mut ctx)?;
 if overflow{out["partial"]=json!(true);row(&mut out,"warning","part-limit","Some MIME children omitted due to limit.",Some(&id))}
 if !closed||children.is_empty(){defects+=1;row(&mut out,"warning","mime-defect","Malformed or missing multipart boundary.",Some(&id));row(&mut out,"warning","multipart-boundary","Multipart type declared but boundaries are incomplete.",Some(&id))}
 if !children.is_empty(){nested=true;r["children"]=json!(children.len());for(i,c)in children.into_iter().enumerate().rev(){stack.push((c,depth+1,format!("{id}.{}",i+1),raw_typ=="multipart/digest"))}}
 }else if raw_typ=="message/rfc822"{row(&mut out,"info","embedded-message","Embedded message structure present. Nested header values not reported.",Some(&id));if matches!(cte.as_str(),"7bit"|"8bit"|"binary")&&!body.is_empty()&&part_count+stack.len()<MAX_PARTS{nested=true;r["children"]=json!(1);stack.push((body,depth+1,format!("{id}.1"),false))}else{out["partial"]=json!(true);row(&mut out,"warning","embedded-unchecked","Encoded or empty embedded message left unchecked; body never decoded.",Some(&id))}}
 if !nested{leaf_count+=1;if cte=="base64"{let(encoded,decoded,invalid)=base64_stats(body,&mut ctx)?;r["encoded_payload_bytes_approx"]=json!(encoded);r["base64_decoded_bytes_estimate"]=json!(decoded);if invalid{row(&mut out,"warning","invalid-base64-syntax","Base64 alphabet/padding/length is inconsistent; payload was not decoded.",Some(&id))}}else{r["encoded_payload_bytes_approx"]=json!(body.len());r["base64_decoded_bytes_estimate"]=Value::Null;}}
 out["parts"].as_array_mut().unwrap().push(r);
 }
 out["part_count"]=json!(part_count);out["leaf_count"]=json!(leaf_count);out["attachment_count"]=json!(attachments);out["parser_defect_count"]=json!(defects);out["mime_counts"]=json!(mime_counts);
 out["warning"]=json!("This is a MIME/header structure inspection only. Authentication results are unverified claims; not sender verification or malware scanning.");Ok(out)
}
