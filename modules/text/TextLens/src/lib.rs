use serde_json::{json,Value};use std::{collections::{BTreeMap,BTreeSet},path::Path,fs::{File,OpenOptions},io::{Read,Write}};
use unicode_normalization::UnicodeNormalization;use unicode_general_category::{get_general_category as category,GeneralCategory as Cat};use unicode_script::{UnicodeScript,Script};
pub const MAX_BYTES:usize=8*1024*1024;pub const MAX_CHARS:usize=2_000_000;pub const MAX_FINDINGS:usize=300;pub const MAX_MIXED:usize=100;
pub const ENCODINGS:[&str;6]=["utf-8","utf-16","utf-16-le","utf-16-be","cp1251","windows-1252"];
pub type Res<T>=Result<T,String>;
const WARNING:&str="Metadata evidence only. Invisible characters and mixed scripts can be meaningful; do not remove them automatically.";
#[derive(Clone,Debug)]pub struct Cleanup{pub normalization:String,pub line_endings:String,pub remove_bidi:bool,pub remove_zero_width:bool,pub remove_controls:bool,pub normalize_nbsp:bool}
impl Default for Cleanup{fn default()->Self{Self{normalization:"none".into(),line_endings:"preserve".into(),remove_bidi:false,remove_zero_width:false,remove_controls:false,normalize_nbsp:false}}}
fn check(s:&str)->Res<()>{if s.chars().count()>MAX_CHARS{Err("Text exceeds 2 million code points".into())}else{Ok(())}}
fn bidi(c:char)->bool{matches!(c,'\u{061c}'|'\u{200e}'|'\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{206f}')}
fn zero(c:char)->bool{matches!(c,'\u{200b}'..='\u{200d}'|'\u{2060}'|'\u{feff}'|'\u{180e}')}
fn protected(c:char)->bool{matches!(c,'\n'|'\r'|'\t')}
pub fn from_bytes(raw:&[u8],enc:&str)->Res<(String,Value)>{
 if raw.len()>MAX_BYTES{return Err("Input exceeds 8 MiB".into())}
 let bom=if raw.starts_with(b"\xef\xbb\xbf"){Some("UTF-8")}else if raw.starts_with(b"\xff\xfe"){Some("UTF-16 LE")}else if raw.starts_with(b"\xfe\xff"){Some("UTF-16 BE")}else{None};
 let t=match enc{
 "utf-8"=>String::from_utf8(raw.to_vec()).map_err(|_|"Invalid input encoding".to_string())?,
 "utf-16"|"utf-16-le"|"utf-16-be"=>{let (le,bytes)=if enc=="utf-16"{match bom{Some("UTF-16 LE")=>(true,&raw[2..]),Some("UTF-16 BE")=>(false,&raw[2..]),_=>return Err("BOM-aware UTF-16 requires BOM; use explicit LE/BE".into())}}else{(enc=="utf-16-le",raw)};
 if bytes.len()%2!=0{return Err("Invalid input encoding".into())}let units:Vec<_>=bytes.chunks_exact(2).map(|p|if le{u16::from_le_bytes([p[0],p[1]])}else{u16::from_be_bytes([p[0],p[1]])}).collect();String::from_utf16(&units).map_err(|_|"Invalid input encoding".to_string())?},
 "cp1251"|"windows-1252"=>{
 if raw.iter().any(|b|if enc=="cp1251"{*b==0x98}else{matches!(b,0x81|0x8d|0x8f|0x90|0x9d)}){return Err("Invalid input encoding".into())}
 let codec=if enc=="cp1251"{encoding_rs::WINDOWS_1251}else{encoding_rs::WINDOWS_1252};codec.decode_without_bom_handling_and_without_replacement(raw).ok_or("Invalid input encoding")?.into_owned()},
 _=>return Err("Unsupported encoding".into())};check(&t)?;Ok((t,json!({"encoding":enc,"byte_length":raw.len(),"input_bom":bom})))
}
pub fn read_reader(r:impl Read,enc:&str)->Res<(String,Value)>{let mut raw=vec![];r.take((MAX_BYTES+1)as u64).read_to_end(&mut raw).map_err(|_|"Input read failed".to_string())?;from_bytes(&raw,enc)}
pub fn load(path:&Path,enc:&str)->Res<(String,Value)>{if !std::fs::metadata(path).map_err(|_|"Input unavailable".to_string())?.is_file(){return Err("Select ordinary file".into())}let f=File::open(path).map_err(|_|"Input open failed".to_string())?;if !f.metadata().map_err(|_|"Input unavailable".to_string())?.is_file(){return Err("Select ordinary file".into())}read_reader(f,enc)}
fn abbreviation(cat:Cat)->&'static str{use Cat::*;match cat{UppercaseLetter=>"Lu",LowercaseLetter=>"Ll",TitlecaseLetter=>"Lt",ModifierLetter=>"Lm",OtherLetter=>"Lo",NonspacingMark=>"Mn",SpacingMark=>"Mc",EnclosingMark=>"Me",DecimalNumber=>"Nd",LetterNumber=>"Nl",OtherNumber=>"No",ConnectorPunctuation=>"Pc",DashPunctuation=>"Pd",OpenPunctuation=>"Ps",ClosePunctuation=>"Pe",InitialPunctuation=>"Pi",FinalPunctuation=>"Pf",OtherPunctuation=>"Po",MathSymbol=>"Sm",CurrencySymbol=>"Sc",ModifierSymbol=>"Sk",OtherSymbol=>"So",SpaceSeparator=>"Zs",LineSeparator=>"Zl",ParagraphSeparator=>"Zp",Control=>"Cc",Format=>"Cf",Surrogate=>"Cs",PrivateUse=>"Co",Unassigned=>"Cn",_=>"Unknown"}}
fn kinds(c:char,cat:Cat)->Vec<&'static str>{
 let mut list=vec![];if bidi(c){list.push("bidi-control")}if zero(c){list.push("zero-width")}if c=='\u{feff}'{list.push("bom-codepoint")}if cat==Cat::Format{list.push("format")}if cat==Cat::Control&&!protected(c){list.push("control")}
 if matches!(cat,Cat::SpaceSeparator|Cat::LineSeparator|Cat::ParagraphSeparator)&&c!=' '{list.push("unusual-space")}
 if matches!(c,'\u{fe00}'..='\u{fe0f}'|'\u{e0100}'..='\u{e01ef}'){list.push("variation-selector")}
 if matches!(c,'\u{034f}'|'\u{115f}'|'\u{1160}'|'\u{17b4}'|'\u{17b5}'|'\u{3164}'|'\u{ffa0}'){list.push("invisible-mark")}
 if c=='\u{00ad}'{list.push("soft-hyphen")}if matches!(cat,Cat::Surrogate|Cat::Unassigned){list.push("surrogate-or-unassigned")}list.sort_unstable();list
}
pub fn analyze(text:&str,source:Option<&Value>)->Res<Value>{
 check(text)?;let mut counts=BTreeMap::new();let mut scripts=BTreeMap::new();let mut findings=vec![];let mut mixed=vec![];let mut finding_total=0;let mut mixed_total=0;
 let mut endings=BTreeMap::from([("CRLF",0),("LF",0),("CR",0),("NEL",0),("LS",0),("PS",0)]);
 let mut line=1;let mut col=1;let mut token=None;let mut token_scripts=BTreeSet::<String>::new();let mut previous_cr=false;let mut iter=text.chars().enumerate().peekable();
 let flush=|token:&mut Option<(usize,usize,usize)>,set:&mut BTreeSet<String>,mixed:&mut Vec<Value>,total:&mut usize|{if let Some((i,l,c))=token.take(){if set.len()>1{*total+=1;if mixed.len()<MAX_MIXED{mixed.push(json!({"index":i,"line":l,"column":c,"scripts":set}));}}}set.clear();};
 while let Some((idx,c))=iter.next(){let cat=category(c);let abbr=abbreviation(cat);
 let sc=if abbr.starts_with('L'){let s=c.script();Some(if matches!(s,Script::Common|Script::Inherited|Script::Unknown){"Other/unclassified".to_owned()}else{s.full_name().replace('_'," ")})}else{None};
 if let Some(s)=&sc{*scripts.entry(s.clone()).or_insert(0)+=1;}
 if abbr.starts_with(['L','M','N'])||cat==Cat::ConnectorPunctuation{if token.is_none(){token=Some((idx,line,col))}if let Some(s)=sc{if s!="Other/unclassified"{token_scripts.insert(s);}}}else{flush(&mut token,&mut token_scripts,&mut mixed,&mut mixed_total)}
 let flags=kinds(c,cat);if !flags.is_empty(){finding_total+=1;for k in &flags{*counts.entry(*k).or_insert(0)+=1;}if findings.len()<MAX_FINDINGS{findings.push(json!({"index":idx,"line":line,"column":col,"codepoint":format!("U+{:04X}",c as u32),"unicode_name":unicode_names2::name(c).map(|n|n.to_string()).unwrap_or("UNNAMED".into()),"category":abbr,"kinds":flags}));}}
 match c{
 '\r'=>{*endings.get_mut(if iter.peek().is_some_and(|(_,c)|*c=='\n'){"CRLF"}else{"CR"}).unwrap()+=1;line+=1;col=1;previous_cr=true},
 '\n'=>{if !previous_cr{*endings.get_mut("LF").unwrap()+=1;line+=1;col=1}previous_cr=false},
 _=>{previous_cr=false;if let Some(k)=match c{'\u{85}'=>Some("NEL"),'\u{2028}'=>Some("LS"),'\u{2029}'=>Some("PS"),_=>None}{*endings.get_mut(k).unwrap()+=1;line+=1;col=1}else{col+=1}}
 }}
 flush(&mut token,&mut token_scripts,&mut mixed,&mut mixed_total);
 let nfc:String=text.nfc().collect();let nfkc:String=text.nfkc().collect();
 let mut report=json!({"schema":1,"unicode_version":format!("{:?}",unicode_normalization::UNICODE_VERSION),"codepoints":text.chars().count(),"utf8_bytes":text.len(),"line_endings":endings,"character_categories":counts,"findings":findings,"findings_truncated":finding_total>findings.len(),"finding_codepoints":finding_total,"scripts":scripts,"mixed_script_tokens":mixed_total,"mixed_token_positions":mixed,"mixed_positions_truncated":mixed_total>mixed.len(),"normalization":{"NFC":{"changes":nfc!=text,"codepoints":nfc.chars().count()},"NFKC":{"changes":nfkc!=text,"codepoints":nfkc.chars().count()}},"warning":WARNING});
 if let Some(v)=source{let mut map=serde_json::Map::new();for k in ["encoding","byte_length","input_bom"]{if let Some(x)=v.get(k){map.insert(k.to_owned(),x.clone());}}report["source"]=Value::Object(map);}Ok(report)
}
pub fn cleanup(text:&str,o:&Cleanup)->Res<String>{
 check(text)?;if !["none","NFC","NFKC"].contains(&o.normalization.as_str())||!["preserve","lf","crlf"].contains(&o.line_endings.as_str()){return Err("Invalid cleanup option".into())}
 let mut s:String=text.chars().filter(|c|!(o.remove_bidi&&bidi(*c)||o.remove_zero_width&&zero(*c)||o.remove_controls&&category(*c)==Cat::Control&&!protected(*c))).map(|c|if o.normalize_nbsp&&matches!(c,'\u{a0}'|'\u{202f}'){' '}else{c}).collect();
 if o.line_endings!="preserve"{s=s.replace("\r\n","\n").replace('\r',"\n");if o.line_endings=="crlf"{s=s.replace('\n',"\r\n")}}
 if o.normalization=="NFC"{s=s.nfc().collect()}else if o.normalization=="NFKC"{s=s.nfkc().collect()}check(&s)?;Ok(s)
}
pub fn save_bytes(path:&Path,bytes:&[u8])->Res<()>{if bytes.len()>MAX_BYTES*2{return Err("Output exceeds 16 MiB".into())}{let mut o=OpenOptions::new();o.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;o.mode(0o600);}o.open(path)}.and_then(|mut f|f.write_all(bytes)).map_err(|e|if e.kind()==std::io::ErrorKind::AlreadyExists{"Output exists; choose new filename".into()}else{"Output write failed".into()})}
pub fn save_report(path:&Path,r:&Value)->Res<()>{let mut b=serde_json::to_vec_pretty(r).map_err(|_|"Report serialization failed")?;b.push(b'\n');save_bytes(path,&b)}
pub fn render(r:&Value)->String{
 let mut s=format!("TextLens | Unicode normalization tables {}\nCode points: {} | UTF-8 bytes: {}\nLine endings: {}\nCharacter indicators: {}\nLetter scripts: {}\nMixed-script tokens: {} (heuristic evidence only)\nNormalization: {}\n",r["unicode_version"],r["codepoints"],r["utf8_bytes"],r["line_endings"],r["character_categories"],r["scripts"],r["mixed_script_tokens"],r["normalization"]);
 if let Some(a)=r["findings"].as_array(){for f in a{s.push_str(&format!("L{}:{} {} {} {}\n",f["line"],f["column"],f["codepoint"],f["unicode_name"],f["kinds"]))}}
 if let Some(a)=r["mixed_token_positions"].as_array(){for t in a{s.push_str(&format!("L{}:{} mixed token: {}\n",t["line"],t["column"],t["scripts"]))}}
 if r["findings_truncated"]==true||r["mixed_positions_truncated"]==true{s.push_str("Detailed positions capped; aggregate counts include full input.\n")}s.push_str(WARNING);s.push('\n');s
}
