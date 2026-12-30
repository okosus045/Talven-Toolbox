use std::{path::Path,fs::{File,Metadata,OpenOptions,symlink_metadata},io::{self,Read}};
#[cfg(not(unix))]use std::path::PathBuf;
#[derive(Clone,Copy)]pub struct Stat{pub dir:bool,pub file:bool,pub size:u64,pub link:bool,#[cfg(unix)]pub dev:u64,#[cfg(unix)]pub ino:u64}
fn invalid()->io::Error{io::Error::new(io::ErrorKind::PermissionDenied,"Unsafe path or link")}
fn validate(parts:&[String])->io::Result<()>{if parts.iter().any(|p|p.is_empty()||p=="."||p==".."||!portable_component(p)){Err(invalid())}else{Ok(())}}
pub fn portable_component(p:&str)->bool{
 if p.ends_with(['.',' '])||p.contains(['/','\\',':','\0'])||p.chars().any(|c|c.is_control()){return false}
 let first=p.split('.').next().unwrap_or("").trim_end_matches(['.',' ']).to_ascii_uppercase();
 !matches!(first.as_str(),"CON"|"PRN"|"AUX"|"NUL"|"CONIN$"|"CONOUT$")&&!first.strip_prefix("COM").or_else(||first.strip_prefix("LPT")).is_some_and(|s|s.chars().count()==1&&s.chars().next().is_some_and(|c|c.is_ascii_digit()||matches!(c,'¹'|'²'|'³')))
}
fn reparse(m:&Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return true}}m.file_type().is_symlink()}
pub struct Root{#[cfg(unix)]file:File,#[cfg(not(unix))]path:PathBuf}
impl Root{
 pub fn new(path:&Path)->io::Result<Self>{let raw=path.to_string_lossy();if raw.starts_with("\\\\")||raw.starts_with("//"){return Err(invalid())}let m=symlink_metadata(path)?;if reparse(&m)||!m.is_dir(){return Err(invalid())}
 #[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;let f=OpenOptions::new().read(true).custom_flags(libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC).open(path)?;use std::os::unix::fs::MetadataExt;let actual=f.metadata()?;if (m.dev(),m.ino())!=(actual.dev(),actual.ino()){return Err(invalid())}Ok(Self{file:f})}
 #[cfg(not(unix))]{Ok(Self{path:path.to_owned()})}
 }
 #[cfg(unix)]fn directory(&self,parts:&[String])->io::Result<File>{use std::{ffi::CString,os::fd::{AsRawFd,FromRawFd}};validate(parts)?;let mut f=self.file.try_clone()?;for p in parts{let name=CString::new(p.as_bytes()).map_err(|_|invalid())?;let fd=unsafe{libc::openat(f.as_raw_fd(),name.as_ptr(),libc::O_RDONLY|libc::O_DIRECTORY|libc::O_NOFOLLOW|libc::O_CLOEXEC)};if fd<0{return Err(io::Error::last_os_error())}f=unsafe{File::from_raw_fd(fd)};}Ok(f)}
 #[cfg(not(unix))]fn path(&self,parts:&[String])->io::Result<PathBuf>{validate(parts)?;let mut p=self.path.clone();for part in parts{p.push(part);let m=symlink_metadata(&p)?;if reparse(&m){return Err(invalid())}}Ok(p)}
 pub fn stat(&self,parts:&[String])->io::Result<Stat>{validate(parts)?;
 #[cfg(unix)]{
 use std::{ffi::CString,os::fd::AsRawFd};
 if parts.is_empty(){let m=self.file.metadata()?;use std::os::unix::fs::MetadataExt;return Ok(Stat{dir:m.is_dir(),file:m.is_file(),size:m.len(),link:false,dev:m.dev(),ino:m.ino()})}
 let d=self.directory(&parts[..parts.len()-1])?;let name=CString::new(parts.last().unwrap().as_bytes()).map_err(|_|invalid())?;
 let mut s=std::mem::MaybeUninit::<libc::stat>::uninit();if unsafe{libc::fstatat(d.as_raw_fd(),name.as_ptr(),s.as_mut_ptr(),libc::AT_SYMLINK_NOFOLLOW)}<0{return Err(io::Error::last_os_error())}
 let s=unsafe{s.assume_init()};let kind=s.st_mode&libc::S_IFMT;Ok(Stat{dir:kind==libc::S_IFDIR,file:kind==libc::S_IFREG,size:s.st_size.max(0)as u64,link:kind==libc::S_IFLNK,dev:s.st_dev as u64,ino:s.st_ino as u64})
 }
 #[cfg(not(unix))]{let p=self.path(parts)?;let m=symlink_metadata(p)?;Ok(Stat{dir:m.is_dir(),file:m.is_file(),size:m.len(),link:reparse(&m)})}
 }
 pub fn read(&self,parts:&[String],size:u64)->io::Result<Vec<u8>>{
 validate(parts)?;if parts.is_empty(){return Err(invalid())}
 let before=self.stat(parts)?;if !before.file||before.link||before.size!=size{return Err(invalid())}
 #[cfg(unix)]let f={use std::{ffi::CString,os::fd::{AsRawFd,FromRawFd}};let d=self.directory(&parts[..parts.len()-1])?;let name=CString::new(parts.last().unwrap().as_bytes()).map_err(|_|invalid())?;let fd=unsafe{libc::openat(d.as_raw_fd(),name.as_ptr(),libc::O_RDONLY|libc::O_NOFOLLOW|libc::O_NONBLOCK|libc::O_CLOEXEC)};if fd<0{return Err(io::Error::last_os_error())}unsafe{File::from_raw_fd(fd)}};
 #[cfg(not(unix))]let f={let p=self.path(parts)?;let mut o=OpenOptions::new();o.read(true);#[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;o.custom_flags(0x00200000);}o.open(p)?};
 let m=f.metadata()?;if reparse(&m)||!m.is_file()||m.len()!=size{return Err(invalid())}
 #[cfg(unix)]{use std::os::unix::fs::MetadataExt;if (m.dev(),m.ino())!=(before.dev,before.ino){return Err(invalid())}}
 let mut b=vec![];(&f).take(size).read_to_end(&mut b)?;let after=f.metadata()?;if b.len() as u64!=size||after.len()!=size||after.modified().ok()!=m.modified().ok(){return Err(invalid())}
 let end=self.stat(parts)?;if end.link||!end.file||end.size!=size{return Err(invalid())}
 #[cfg(unix)]if (end.dev,end.ino)!=(before.dev,before.ino){return Err(invalid())}
 Ok(b)
 }
 // Enumerate only through the open directory descriptor on Unix.
 pub fn entries(&self,parts:&[String],cap:usize)->io::Result<(Vec<String>,usize,bool)>{
 #[cfg(unix)]{
 use std::{ffi::CStr,os::fd::IntoRawFd};let fd=self.directory(parts)?.into_raw_fd();let dir=unsafe{libc::fdopendir(fd)};if dir.is_null(){unsafe{libc::close(fd)};return Err(io::Error::last_os_error())}
 struct Guard(*mut libc::DIR);impl Drop for Guard{fn drop(&mut self){unsafe{libc::closedir(self.0);}}}let _guard=Guard(dir);
 let(mut out,mut skipped,mut seen)=(vec![],0,0);
 loop{
 #[cfg(any(target_os="linux",target_os="android"))]unsafe{*libc::__errno_location()=0;}
 #[cfg(any(target_os="macos",target_os="ios",target_os="freebsd"))]unsafe{*libc::__error()=0;}
 let ptr=unsafe{libc::readdir(dir)};if ptr.is_null(){
 #[cfg(any(target_os="linux",target_os="android"))]if unsafe{*libc::__errno_location()}!=0{return Err(io::Error::last_os_error())}
 #[cfg(any(target_os="macos",target_os="ios",target_os="freebsd"))]if unsafe{*libc::__error()}!=0{return Err(io::Error::last_os_error())}
 return Ok((out,skipped,false))}
 let raw=unsafe{CStr::from_ptr((*ptr).d_name.as_ptr())}.to_bytes();if raw==b"."||raw==b".."{continue}seen+=1;if seen>cap{return Ok((out,skipped,true))}
 if let Ok(s)=std::str::from_utf8(raw){out.push(s.to_owned())}else{skipped+=1}
 }
 }
 #[cfg(not(unix))]{let p=self.path(parts)?;let m=symlink_metadata(&p)?;if reparse(&m)||!m.is_dir(){return Err(invalid())}
 let(mut out,mut skipped)=(vec![],0);for (i,e) in std::fs::read_dir(p)?.enumerate(){if i>=cap{return Ok((out,skipped,true))}let name=e?.file_name();if let Ok(s)=name.into_string(){out.push(s)}else{skipped+=1}}Ok((out,skipped,false))}
 }
}
