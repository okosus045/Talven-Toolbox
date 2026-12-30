pub mod mime;pub use mime::{audit_bytes,MAX_SIZE,Res};
use serde_json::Value;use std::{path::Path,fs::{OpenOptions,Metadata,symlink_metadata},io::{Read,Write},process::{Command,Stdio},sync::{Arc,atomic::{AtomicBool,Ordering}},thread,time::{Instant,Duration}};
pub const MAX_STDOUT:usize=4*1024*1024;
fn regular(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
fn local(path:&Path)->Res<()>{let s=path.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Remote paths unsupported".into())}else{Ok(())}}
fn meta(path:&Path)->Res<Metadata>{local(path)?;if !path.extension().is_some_and(|s|s.eq_ignore_ascii_case("eml")){return Err("Choose an .eml file".into())}let m=symlink_metadata(path).map_err(|_|"Selected EML unavailable")?;if !regular(&m)||m.len()>MAX_SIZE as u64{return Err("Select regular local EML ≤16 MiB, not link/reparse".into())}Ok(m)}
fn stable(a:&Metadata,b:&Metadata)->bool{#[cfg(unix)]{use std::os::unix::fs::MetadataExt;if (a.dev(),a.ino())!=(b.dev(),b.ino()){return false}}a.len()==b.len()&&a.modified().ok()==b.modified().ok()}
pub fn worker_read(path:&Path,include:bool,timeout:f64)->Res<Value>{
 let m=meta(path)?;let mut opts=OpenOptions::new();opts.read(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;opts.custom_flags(0x00200000);}
 let f=opts.open(path).map_err(|_|"Selected EML unavailable")?;let before=f.metadata().map_err(|_|"Metadata unavailable")?;if !regular(&before)||!stable(&m,&before){return Err("EML changed before read".into())}
 let mut b=vec![];(&f).take((MAX_SIZE+1)as u64).read_to_end(&mut b).map_err(|_|"Selected EML read failed")?;let after=f.metadata().map_err(|_|"Metadata unavailable")?;if b.len()>MAX_SIZE||!stable(&before,&after){return Err("EML changed or byte limit".into())}audit_bytes(&b,include,timeout,None)
}
#[cfg(unix)]pub fn worker_limits(){unsafe{for (resource,target) in [(libc::RLIMIT_AS,512u64*1024*1024),(libc::RLIMIT_CPU,60u64)]{let mut lim=std::mem::MaybeUninit::<libc::rlimit>::uninit();if libc::getrlimit(resource,lim.as_mut_ptr())==0{let mut lim=lim.assume_init();lim.rlim_cur=lim.rlim_cur.min(target as libc::rlim_t);let _=libc::setrlimit(resource,&lim);}}}}
#[cfg(not(unix))]pub fn worker_limits(){}
pub fn bounded_run(mut command:Command,timeout:f64,event:Option<&AtomicBool>,limit:usize)->Res<Vec<u8>>{
 if !timeout.is_finite()||!(1. ..=60.).contains(&timeout){return Err("Timeout must be 1–60 seconds".into())}if event.is_some_and(|e|e.load(Ordering::Relaxed)){return Err("Audit cancelled".into())}
 command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
 #[cfg(windows)]{use std::os::windows::process::CommandExt;command.creation_flags(0x08000000);}
 let mut child=command.spawn().map_err(|_|"Could not launch local parser worker")?;let Some(mut pipe)=child.stdout.take()else{let _=child.kill();let _=child.wait();return Err("Parser output unavailable".into())};
 let overflow=Arc::new(AtomicBool::new(false));let flag=overflow.clone();let reader=thread::spawn(move||{let mut out=vec![];let mut b=[0u8;8192];loop{let remaining=limit.saturating_sub(out.len());let cap=(remaining+1).min(b.len());match pipe.read(&mut b[..cap]){Ok(0)=>break,Ok(n) if n>remaining=>{flag.store(true,Ordering::Relaxed);break},Ok(n)=>out.extend_from_slice(&b[..n]),Err(_)=>{flag.store(true,Ordering::Relaxed);break}}}out});
 let deadline=Instant::now()+Duration::from_secs_f64(timeout);let result=loop{
 if event.is_some_and(|e|e.load(Ordering::Relaxed)){break Err("Audit cancelled".to_owned())}if overflow.load(Ordering::Relaxed){break Err("Parser output exceeds safe limit".into())}if Instant::now()>=deadline{break Err("EML audit timed out; result incomplete".into())}
 match child.try_wait(){Ok(Some(s)) if reader.is_finished()=>break if s.success(){Ok(())}else{Err("EML parser worker failed; result incomplete".into())},Ok(_)=>{},Err(_)=>break Err("Parser worker status unavailable".into())}
 thread::sleep(Duration::from_millis(15));
 };
 if result.is_err(){let _=child.kill();let _=child.wait();}
 let bytes=reader.join().map_err(|_|"Parser output unavailable")?;result?;if overflow.load(Ordering::Relaxed){return Err("Parser output exceeds safe limit".into())}Ok(bytes)
}
pub fn inspect(path:&Path,timeout:f64,event:Option<&AtomicBool>,include:bool)->Res<Value>{
 let m=meta(path)?;let exe=std::env::current_exe().map_err(|_|"Worker executable unavailable")?;let mut command=Command::new(exe);command.arg("__worker").arg(path).arg(if include{"1"}else{"0"}).arg(timeout.to_string());
 let output=bounded_run(command,timeout,event,MAX_STDOUT)?;let after=meta(path)?;if !stable(&m,&after){return Err("EML changed during audit".into())}
 let r:Value=serde_json::from_slice(&output).map_err(|_|"Invalid parser report")?;if r["schema"]!=1{return Err("Invalid parser report".into())}Ok(r)
}
pub fn render(r:&Value)->String{let mut s=format!("MailInspect | {}\nFile bytes: {} | MIME parts: {} | Attachments/named parts: {}\nHeader counts: {}\nFilename mode: {}\n",r["status"],r["file_size"],r["part_count"],r["attachment_count"],r["header_counts"],if r["filename_disclosure"]==true{"explicitly revealed"}else{"redacted"});
 if let Some(a)=r["parts"].as_array(){for p in a{s.push_str(&format!("Part {}: {} / {} / attachment={} / extension={}\n",p["part"],p["mime_type"],p["transfer_encoding"],p["attachment"],p["extension_hint"]));if let Some(n)=p.get("filename"){s.push_str(&format!("  Filename: {n}\n"))}if let Some(n)=p.get("encoded_payload_bytes_approx"){s.push_str(&format!("  encoded bytes approx: {n}; base64 decoded estimate: {}\n",p["base64_decoded_bytes_estimate"]))}}}
 if let Some(a)=r["auth_claims"].as_array(){for c in a{s.push_str(&format!("UNVERIFIED CLAIM: {} {}={}\n",c["header"],c["method"],c["claimed_result"]))}}
 if let Some(a)=r["findings"].as_array(){for f in a{s.push_str(&format!("[{}] {} {}\n",f["severity"],f.get("part").and_then(Value::as_str).unwrap_or(""),f["message"].as_str().unwrap_or("")))}}if r["partial"]==true{s.push_str("Partial audit: some structure not inspected.\n")}s.push_str(r["warning"].as_str().unwrap_or(""));s.push('\n');s}
pub fn save_new(r:&Value,path:&Path)->Res<()>{local(path)?;let bytes=serde_json::to_vec_pretty(r).map_err(|_|"Report serialization failed")?;if bytes.len()>MAX_STDOUT{return Err("Report exceeds safe output limit".into())}let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path).and_then(|mut f|f.write_all(&bytes)).map_err(|_|"Could not create new report; choose unused filename".into())}
