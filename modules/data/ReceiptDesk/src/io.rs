#![allow(dead_code)]
use std::{path::Path,fs::{OpenOptions,Metadata,symlink_metadata},io::{Read,Write},process::{Command,Stdio},sync::{Arc,atomic::{AtomicBool,Ordering}},thread,time::{Instant,Duration}};
pub type Res<T> = Result<T,String>;
pub const MAX_STDOUT:usize=4*1024*1024;
pub const MAX_SIZE:usize=24*1024*1024;
pub fn regular(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
pub fn local(path:&Path)->Res<()>{let s=path.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Remote paths unsupported".into())}else{Ok(())}}
pub fn meta(path:&Path)->Res<Metadata>{local(path)?;if !path.extension().and_then(|s|s.to_str()).is_some_and(|s|["png","jpg","jpeg","bmp","webp","tif","tiff"].contains(&s.to_ascii_lowercase().as_str())){return Err("Choose PNG/JPEG/BMP/WebP/TIFF".into())}let m=symlink_metadata(path).map_err(|_|"Selected image unavailable")?;if !regular(&m)||m.len()>MAX_SIZE as u64{return Err("Select regular local image ≤24 MiB, not link/reparse".into())}Ok(m)}
pub fn stable(a:&Metadata,b:&Metadata)->bool{#[cfg(unix)]{use std::os::unix::fs::MetadataExt;if (a.dev(),a.ino())!=(b.dev(),b.ino()){return false}}a.len()==b.len()&&a.modified().ok()==b.modified().ok()}
pub fn read_bytes(path:&Path,limit:usize)->Res<Vec<u8>>{
 let m=meta(path)?;if m.len()>limit as u64{return Err("image too large".into())}let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}
 let f=opts.open(path).map_err(|_|"Selected image unavailable")?;let before=f.metadata().map_err(|_|"Metadata unavailable")?;if !regular(&before)||!stable(&m,&before){return Err("image changed before read".into())}
 let mut b=vec![];(&f).take((limit+1)as u64).read_to_end(&mut b).map_err(|_|"Selected image read failed")?;let after=f.metadata().map_err(|_|"Metadata unavailable")?;if b.len()>limit||!stable(&before,&after){return Err("image changed or byte limit".into())}Ok(b)
}
#[cfg(unix)]pub fn worker_limits(){unsafe{for (resource,target) in [(libc::RLIMIT_AS,768u64*1024*1024),(libc::RLIMIT_CPU,60u64)]{let mut lim=std::mem::MaybeUninit::<libc::rlimit>::uninit();if libc::getrlimit(resource,lim.as_mut_ptr())==0{let mut lim=lim.assume_init();lim.rlim_cur=lim.rlim_cur.min(target as libc::rlim_t);let _=libc::setrlimit(resource,&lim);}}}}
#[cfg(not(unix))]pub fn worker_limits(){}
pub fn bounded_run(command:Command,timeout:f64,event:Option<&AtomicBool>,limit:usize)->Res<Vec<u8>>{bounded_run_input(command,timeout,event,limit,None)}
pub fn bounded_run_input(mut command:Command,timeout:f64,event:Option<&AtomicBool>,limit:usize,input:Option<Vec<u8>>)->Res<Vec<u8>>{
 if !timeout.is_finite()||!(1. ..=90.).contains(&timeout){return Err("Timeout must be 1–90 seconds".into())}if event.is_some_and(|e|e.load(Ordering::Relaxed)){return Err("Audit cancelled".into())}
 command.stdin(if input.is_some(){Stdio::piped()}else{Stdio::null()}).stdout(Stdio::piped()).stderr(Stdio::null());
 #[cfg(windows)]{use std::os::windows::process::CommandExt;command.creation_flags(0x08000000);}
 let mut child=command.spawn().map_err(|_|"Could not launch local parser worker")?;let Some(mut pipe)=child.stdout.take()else{let _=child.kill();let _=child.wait();return Err("Parser output unavailable".into())};
 let writer=input.and_then(|data|child.stdin.take().map(|mut p|thread::spawn(move||p.write_all(&data))));
 let overflow=Arc::new(AtomicBool::new(false));let flag=overflow.clone();let reader=thread::spawn(move||{let mut out=vec![];let mut b=[0u8;8192];loop{let remaining=limit.saturating_sub(out.len());let cap=(remaining+1).min(b.len());match pipe.read(&mut b[..cap]){Ok(0)=>break,Ok(n) if n>remaining=>{flag.store(true,Ordering::Relaxed);break},Ok(n)=>out.extend_from_slice(&b[..n]),Err(_)=>{flag.store(true,Ordering::Relaxed);break}}}out});
 let deadline=Instant::now()+Duration::from_secs_f64(timeout);let result=loop{
 if event.is_some_and(|e|e.load(Ordering::Relaxed)){break Err("Audit cancelled".to_owned())}if overflow.load(Ordering::Relaxed){break Err("Parser output exceeds safe limit".into())}if Instant::now()>=deadline{break Err("Operation timed out; result incomplete".into())}
 match child.try_wait(){Ok(Some(s)) if reader.is_finished()=>break if s.success(){Ok(())}else{Err("Local worker failed; result incomplete".into())},Ok(_)=>{},Err(_)=>break Err("Parser worker status unavailable".into())}
 thread::sleep(Duration::from_millis(15));
 };
 if result.is_err(){let _=child.kill();let _=child.wait();}
 let write_ok=writer.map_or(true,|w|w.join().is_ok_and(|r|r.is_ok()));
 let bytes=reader.join().map_err(|_|"Parser output unavailable")?;result?;if !write_ok{return Err("Worker input was not fully delivered".into())}if overflow.load(Ordering::Relaxed){return Err("Parser output exceeds safe limit".into())}Ok(bytes)
}

pub fn save_new(bytes:&[u8],path:&Path)->Res<()>{local(path)?;let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path).and_then(|mut f|f.write_all(bytes)).map_err(|_|"Could not create new output; a failed write may leave a partial new file".into())}

use image::{DynamicImage,ImageReader,ImageDecoder,ImageFormat,Limits};
use std::io::Cursor;
pub fn read_image(path:&Path,max_pixels:u64)->Res<DynamicImage>{let b=read_bytes(path,MAX_SIZE)?;let reader=||->Res<ImageReader<Cursor<&[u8]>>>{let mut r=ImageReader::new(Cursor::new(b.as_slice())).with_guessed_format().map_err(|_|"Invalid image signature")?;if !matches!(r.format(),Some(ImageFormat::Png|ImageFormat::Jpeg|ImageFormat::WebP|ImageFormat::Bmp|ImageFormat::Tiff)){return Err("Unsupported image format".into())}let mut lim=Limits::default();lim.max_alloc=Some(160*1024*1024);lim.max_image_width=Some(max_pixels.min(32768) as u32);lim.max_image_height=Some(max_pixels.min(32768) as u32);r.limits(lim);Ok(r)};let (w,h)=reader()?.into_dimensions().map_err(|_|"Invalid or unsupported image dimensions")?;if w==0||h==0||u64::from(w)*u64::from(h)>max_pixels{return Err("Image pixel limit exceeded".into())}let mut d=reader()?.into_decoder().map_err(|_|"Cannot decode image")?;let orient=d.orientation().map_err(|_|"Invalid image orientation metadata")?;let mut im=DynamicImage::from_decoder(d).map_err(|_|"Invalid or unsupported image")?;im.apply_orientation(orient);Ok(im)}
