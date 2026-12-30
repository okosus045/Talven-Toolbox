pub mod parser;pub mod schema;pub use parser::*;
use std::{fs::{File,OpenOptions},io::{Read,Write},path::Path,sync::atomic::AtomicBool};
pub fn parse_file(path:&Path,cancel:Option<&AtomicBool>)->Res<Document>{
 let before=std::fs::metadata(path).map_err(|_|"Input unavailable")?;if !before.is_file()||before.len()>MAX_BYTES as u64{return Err("Select regular JSON ≤8 MiB".into())}
 let f=File::open(path).map_err(|_|"Input open failed")?;let mut b=vec![];(&f).take((MAX_BYTES+1)as u64).read_to_end(&mut b).map_err(|_|"Input read failed")?;if b.len()>MAX_BYTES{return Err("Input exceeds 8 MiB".into())}
 let after=f.metadata().map_err(|_|"Metadata unavailable")?;let end=std::fs::metadata(path).map_err(|_|"Metadata unavailable")?;
 if !after.is_file()||before.len()!=after.len()||before.modified().ok()!=after.modified().ok()||end.len()!=after.len()||end.modified().ok()!=after.modified().ok(){return Err("Source changed during reading".into())}
 let (text,enc)=decode(&b)?;let mut d=parse(&text,cancel)?;let latest=std::fs::metadata(path).map_err(|_|"Metadata unavailable")?;if latest.len()!=before.len()||latest.modified().ok()!=before.modified().ok(){return Err("Source changed during parsing".into())}d.report["input_encoding"]=serde_json::json!(enc);d.report["input_bytes"]=serde_json::json!(b.len());Ok(d)
}
fn decode(b:&[u8])->Res<(String,&'static str)>{
 let err=||"JSON must be UTF-8 or BOM-marked UTF-16/UTF-32".to_string();
 if b.starts_with(&[255,254,0,0])||b.starts_with(&[0,0,254,255]){if (b.len()-4)%4!=0{return Err(err())}let le=b[0]==255;let mut text=String::new();for p in b[4..].chunks_exact(4){let a=[p[0],p[1],p[2],p[3]];let c=if le{u32::from_le_bytes(a)}else{u32::from_be_bytes(a)};text.push(char::from_u32(c).ok_or_else(err)?);}return Ok((text,"utf-32"))}
 if b.starts_with(&[255,254])||b.starts_with(&[254,255]){if (b.len()-2)%2!=0{return Err(err())}let le=b[0]==255;let v:Vec<_>=b[2..].chunks_exact(2).map(|p|if le{u16::from_le_bytes([p[0],p[1]])}else{u16::from_be_bytes([p[0],p[1]])}).collect();return Ok((String::from_utf16(&v).map_err(|_|err())?,"utf-16"))}
 let (b,enc)=if b.starts_with(&[0xef,0xbb,0xbf]){(&b[3..],"utf-8-sig")}else{(b,"utf-8")};Ok((String::from_utf8(b.to_vec()).map_err(|_|err())?,enc))
}
pub fn save_new(path:&Path,bytes:&[u8])->Res<()>{if bytes.len()>MAX_FORMAT{return Err("Output too large".into())}let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}
 o.open(path).and_then(|mut f|f.write_all(bytes)).map_err(|e|if e.kind()==std::io::ErrorKind::AlreadyExists{"Output exists; choose new filename".into()}else{"Output write failed".into()})}
