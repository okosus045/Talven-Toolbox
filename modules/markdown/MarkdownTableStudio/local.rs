#![allow(dead_code)]
use std::{path::Path,fs::{OpenOptions,symlink_metadata},io::{Read,Write}};
pub type Res<T> = Result<T,String>;
fn local(p:&Path)->bool{let s=p.to_string_lossy();!s.starts_with("//")&&!s.starts_with("\\\\")}
pub fn read(p:&Path,limit:usize)->Res<Vec<u8>>{if !local(p){return Err("Remote paths unsupported".into())}let m=symlink_metadata(p).map_err(|_|"Selected input unavailable")?;if m.file_type().is_symlink()||!m.is_file()||m.len()>limit as u64{return Err("Select a regular local file within size limit".into())}
 #[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return Err("Reparse point refused".into())}}
 let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}let f=opts.open(p).map_err(|_|"Cannot open input")?;let a=f.metadata().map_err(|_|"Input metadata unavailable")?;if !a.is_file()||a.len()!=m.len()||a.modified().ok()!=m.modified().ok(){return Err("Input changed before opening".into())}
 #[cfg(unix)]{use std::os::unix::fs::MetadataExt;if (m.dev(),m.ino())!=(a.dev(),a.ino()){return Err("Input identity changed".into())}}
 let mut b=vec![];(&f).take((limit+1)as u64).read_to_end(&mut b).map_err(|_|"Input read failed")?;let end=f.metadata().map_err(|_|"Input metadata unavailable")?;if b.len()>limit||b.len()as u64!=a.len()||a.modified().ok()!=end.modified().ok()||a.len()!=end.len(){return Err("Input changed or exceeded limit".into())}Ok(b)}
pub fn text(p:&Path,limit:usize)->Res<String>{let b=read(p,limit)?;String::from_utf8(b.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&b).to_vec()).map_err(|_|"Expected UTF-8".into())}
pub fn save(p:&Path,b:&[u8])->Res<()>{if !local(p){return Err("Remote output paths unsupported".into())}let mut o=OpenOptions::new();o.write(true).create_new(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(p).and_then(|mut f|f.write_all(b)).map_err(|_|"Cannot create new output; failed write may leave partial new file".into())}
