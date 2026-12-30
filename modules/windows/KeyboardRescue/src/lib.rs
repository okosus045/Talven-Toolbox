use serde::Serialize;
use std::{path::Path,fs::{OpenOptions,symlink_metadata},io::{Read,Write}};
pub const MAX_BYTES:usize=1024*1024;pub const MAX_CHARS:usize=1024*1024;
pub const EN:&str="`1234567890-=qwertyuiop[]\\asdfghjkl;'zxcvbnm,./~!@#$%^&*()_+QWERTYUIOP{}|ASDFGHJKL:\"ZXCVBNM<>?";
pub const RU:&str="ё1234567890-=йцукенгшщзхъ\\фывапролджэячсмитьбю.Ё!\"№;%:?*()_+ЙЦУКЕНГШЩЗХЪ/ФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,";
const KNOWN_EN:&str="hello hi hey world good morning evening night thank thanks you yes no please sorry how what where when why are is was am this that the a an and or to in on for from with it of my your i we they test text work computer keyboard file open save help today tomorrow love bye see not can will should need want";
const KNOWN_RU:&str="привет здравствуйте пока мир доброе утро вечер ночи спасибо пожалуйста да нет как что где когда почему это тот та так и или в на для от с из по к я мы вы ты они он она мой твой ваш текст тест работа компьютер клавиатура файл открыть сохранить помощь сегодня завтра люблю не могу надо будет хочу приветствую";
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug,Serialize)]pub struct Hint{pub direction:Option<&'static str>,pub message:String,pub source_hits:usize,pub converted_hits:usize}
#[derive(Clone,Debug,Serialize)]pub struct Preview{pub original:String,pub en_ru:String,pub ru_en:String,pub hint:Option<Hint>}
fn check(text:&str)->Res<()>{if text.chars().count()>MAX_CHARS{Err("Text exceeds 1 Mi characters".into())}else{Ok(())}}
pub fn convert(text:&str,direction:&str)->Res<String>{
 check(text)?;let (source,target)=match direction{"en-ru"=>(EN,RU),"ru-en"=>(RU,EN),_=>return Err("Direction must be en-ru or ru-en".into())};
 let map:std::collections::HashMap<_,_>=source.chars().zip(target.chars()).collect();Ok(text.chars().map(|c|map.get(&c).copied().unwrap_or(c)).collect())
}
fn russian(c:char)->bool{matches!(c,'А'..='Я'|'а'..='я'|'Ё'|'ё')}
fn counts(s:&str,ru:bool)->(usize,usize){
 let words=s.split(|c:char|if ru{!russian(c)}else{!c.is_ascii_alphabetic()}).filter(|w|!w.is_empty());
 let vocab=if ru{KNOWN_RU}else{KNOWN_EN};let mut count=0;let mut hits=0;
 for w in words{count+=1;let lower=w.to_lowercase();if vocab.split_whitespace().any(|v|v==lower){hits+=1}}
 (hits,count)
}
pub fn suggest(text:&str)->Res<Hint>{
 check(text)?;let sample:String=text.chars().take(8192).collect();let latin=sample.chars().filter(char::is_ascii_alphabetic).count();let cyr=sample.chars().filter(|c|russian(*c)).count();let total=latin+cyr;
 if total<3||latin.max(cyr)*5<total*4{return Ok(Hint{direction:None,message:"Uncertain: too little single-script text for a useful hint.".into(),source_hits:0,converted_hits:0})}
 let ru=cyr>latin;let direction=if ru{"ru-en"}else{"en-ru"};let (a,n)=counts(&sample,ru);let(b,m)=counts(&convert(&sample,direction)?,!ru);
 let source=a as f64/n.max(1) as f64;let target=b as f64/m.max(1) as f64;
 let useful=b>a&&target>=0.4&&target>=source+0.25;
 Ok(Hint{direction:useful.then_some(direction),message:if useful{format!("Uncertain hint: {direction} has more matches in a small built-in vocabulary. Review before copying.")}else{"Uncertain: no clearly better direction from the limited local vocabulary.".into()},source_hits:a,converted_hits:b})
}
pub fn preview(text:&str,hint:bool)->Res<Preview>{check(text)?;Ok(Preview{original:text.to_owned(),en_ru:convert(text,"en-ru")?,ru_en:convert(text,"ru-en")?,hint:if hint{Some(suggest(text)?)}else{None}})}
fn local(path:&Path)->Res<()>{let p=path.to_string_lossy();if p.starts_with("\\\\")||p.starts_with("//"){Err("Network/UNC paths not supported".into())}else{Ok(())}}
fn ordinary(meta:&std::fs::Metadata)->bool{
 #[cfg(windows)]{use std::os::windows::fs::MetadataExt;if meta.file_attributes()&0x400!=0{return false}}
 meta.file_type().is_file()
}
pub fn read_reader(r:impl Read)->Res<String>{
 let mut data=vec![];r.take((MAX_BYTES+1) as u64).read_to_end(&mut data).map_err(|e|e.to_string())?;
 if data.len()>MAX_BYTES{return Err("Input exceeds 1 MiB".into())}let t=String::from_utf8(data).map_err(|_|"Input is not UTF-8".to_string())?;Ok(t.strip_prefix('\u{feff}').unwrap_or(&t).to_owned())
}
pub fn read_local(path:&Path)->Res<String>{
 local(path)?;let m=symlink_metadata(path).map_err(|e|e.to_string())?;if !ordinary(&m)||m.len()>MAX_BYTES as u64{return Err("Choose ordinary local file ≤1 MiB".into())}
 let mut options=OpenOptions::new();options.read(true);
 #[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;options.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}
 #[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;options.custom_flags(0x00200000);}
 let f=options.open(path).map_err(|e|e.to_string())?;let before=f.metadata().map_err(|e|e.to_string())?;if !ordinary(&before)||before.len()!=m.len()||before.modified().ok()!=m.modified().ok(){return Err("File changed before read".into())}
 let t=read_reader(&f)?;let after=f.metadata().map_err(|e|e.to_string())?;if after.len()!=before.len()||after.modified().ok()!=before.modified().ok(){return Err("File changed during read".into())}Ok(t)
}
pub fn write_new(path:&Path,text:&str)->Res<()>{check(text)?;local(path)?;OpenOptions::new().create_new(true).write(true).open(path).and_then(|mut f|f.write_all(text.as_bytes())).map_err(|e|e.to_string())}
