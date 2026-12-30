use regex::Regex;
use serde_json::{json,Value};
use std::{collections::{HashMap},sync::OnceLock,fs::{File,OpenOptions},io::{Read,Write},path::Path};
pub const MAX_CHARS:usize=250_000;
pub const MAX_BYTES:usize=1_000_000;
type Res<T>=Result<T,String>;
#[derive(Clone,Debug)]
pub struct Span {pub start:usize,pub end:usize,pub words:usize}
#[derive(Clone,Debug)]
pub struct Phrase {pub text:String,pub count:usize,pub spans:Vec<(usize,usize)>}
#[derive(Clone,Debug)]
pub struct Analysis {pub report:Value,pub long_sentences:Vec<Span>,pub repeated:Vec<Phrase>}
fn word()->&'static Regex{
 static R:OnceLock<Regex>=OnceLock::new();
 R.get_or_init(||Regex::new(r"[\p{L}\p{Nl}\p{No}]+(?:['’\-][\p{L}\p{Nl}\p{No}]+)*|\p{Nd}+(?:[.,]\p{Nd}+)?").unwrap())
}
fn paragraphs(text:&str)->Vec<(usize,usize)>{
 let mut result=vec![]; let mut start=None; let mut last_end=0;let mut pos=0;
 // CRLF is one line ending, CR and LF separately otherwise.
 let bytes=text.as_bytes();
 while pos<bytes.len(){
  let line_start=pos;
  while pos<bytes.len()&&bytes[pos]!=b'\n'&&bytes[pos]!=b'\r'{pos+=1;}
  let line_end=pos;
  if pos<bytes.len(){if bytes[pos]==b'\r'&&bytes.get(pos+1)==Some(&b'\n'){pos+=2;}else{pos+=1;}}
  if text[line_start..line_end].trim().is_empty(){
   if let Some(a)=start.take(){result.push((a,last_end));}
  }else{if start.is_none(){start=Some(line_start);}last_end=line_end;}
 }
 if let Some(a)=start{result.push((a,last_end));}result
}
fn punctuation(c:char)->bool{matches!(c,'.'|'!'|'?'|'。'|'！'|'？')}
fn closing(c:char)->bool{matches!(c,'”'|'’'|'"'|'\''|')'|']')}
fn sentence_spans(text:&str,paras:&[(usize,usize)])->Vec<(usize,usize)>{
 let mut out=vec![];
 for &(a,b) in paras{
 let s=&text[a..b];let mut iter=s.char_indices().peekable();let mut start=0;
 while let Some((_,c))=iter.next(){
  if !punctuation(c){continue}
  while iter.peek().is_some_and(|(_,c)|punctuation(*c)){iter.next();}
  while iter.peek().is_some_and(|(_,c)|closing(*c)){iter.next();}
  let stop=iter.peek().map_or(s.len(),|(i,_)|*i);
  if iter.peek().is_none_or(|(_,c)|c.is_whitespace()){
    let t=&s[start..stop];let trimmed=t.trim_start();
    if word().is_match(trimmed){out.push((a+stop-trimmed.len(),a+stop));}
    start=stop;
  }
 }
 let rest=&s[start..];let t=rest.trim_start();if word().is_match(t){out.push((b-t.len(),b));}
 }out
}
fn round(n:f64,d:i32)->f64{let p=10f64.powi(d);(n*p).round_ties_even()/p}
fn english(s:&str)->bool{
 static R:OnceLock<Regex>=OnceLock::new();R.get_or_init(||Regex::new("(?i)^[a-z]+(?:['-][a-z]+)*$").unwrap()).is_match(s)&&s.is_ascii()
}
fn syllables(s:&str)->usize{
 let w=s.to_ascii_lowercase().replace(['-','\''],"");
 let mut groups=0;let mut before=false;for c in w.chars(){let vowel="aeiouy".contains(c);if vowel&&!before{groups+=1}before=vowel;}
 if w.ends_with('e')&&w.len()>2&&!w.ends_with("le")&&!w.ends_with("ye")&&groups>1{groups-=1;}groups.max(1)
}
pub fn analyze(text:&str,wpm:usize,long_at:usize,phrase_size:usize,flesch:bool)->Res<Analysis>{
 let chars=text.chars().count();if chars>MAX_CHARS||text.contains('\0'){return Err("Text limit or NUL violation".into())}
 if !(1..=2000).contains(&wpm)||!(1..=500).contains(&long_at)||!(2..=5).contains(&phrase_size){return Err("Invalid analysis settings".into())}
 let paras=paragraphs(text);let sentences=sentence_spans(text,&paras);let words:Vec<&str>=word().find_iter(text).map(|m|m.as_str()).collect();
 let mut lengths=vec![];let mut long_sentences=vec![];let mut counts:HashMap<Vec<String>,usize>=HashMap::new();let mut en_sentences=0;
 for &(a,b) in &sentences{
  let tokens:Vec<_>=word().find_iter(&text[a..b]).collect();let n=tokens.len();lengths.push(n);
  if n>=long_at{long_sentences.push(Span{start:a,end:b,words:n});}
  if tokens.iter().any(|m|english(m.as_str())){en_sentences+=1;}
  let normalized:Vec<_>=tokens.iter().map(|m|m.as_str().to_lowercase()).collect();
  for window in normalized.windows(phrase_size){*counts.entry(window.to_vec()).or_default()+=1;}
 }
 let mut repeated:Vec<_>=counts.iter().filter(|(_,n)|**n>=2).map(|(k,n)|(k.clone(),*n)).collect();
 repeated.sort_by(|(a,an),(b,bn)|bn.cmp(an).then(a.cmp(b)));
 let types=repeated.len();let occurrences:usize=repeated.iter().map(|x|x.1).sum();repeated.truncate(20);
 let selected:HashMap<Vec<String>,usize>=repeated.iter().enumerate().map(|(i,(k,_))|(k.clone(),i)).collect();
 let mut phrases:Vec<Phrase>=repeated.into_iter().map(|(k,count)|Phrase{text:k.join(" "),count,spans:vec![]}).collect();
 for &(a,b) in &sentences{
 let tokens:Vec<_>=word().find_iter(&text[a..b]).collect();let normalized:Vec<_>=tokens.iter().map(|m|m.as_str().to_lowercase()).collect();
 for (i,key) in normalized.windows(phrase_size).enumerate(){
 if let Some(&j)=selected.get(key){if phrases[j].spans.len()<200{phrases[j].spans.push((a+tokens[i].start(),a+tokens[i+phrase_size-1].end()));}}
 }
 }
 let n=words.len();let ns=sentences.len();let word_chars:Vec<_>=words.iter().map(|w|w.chars().count()).collect();
 let avg=|sum:usize,count:usize|if count==0{0.}else{round(sum as f64/count as f64,2)};
 let mut report=json!({"characters":chars,"words":n,"paragraphs":paras.len(),"sentences":ns,"average_word_characters":avg(word_chars.iter().sum(),n),"longest_word_characters":word_chars.iter().max().copied().unwrap_or(0),"average_sentence_words":avg(lengths.iter().sum(),ns),"longest_sentence_words":lengths.iter().max().copied().unwrap_or(0),"average_paragraph_words":avg(n,paras.len()),"long_sentence_threshold_words":long_at,"long_sentence_count":long_sentences.len(),"reading_speed_wpm":wpm,"estimated_reading_seconds":round(n as f64*60./wpm as f64,1),"phrase_words":phrase_size,"repeated_phrase_types":types,"repeated_phrase_occurrences":occurrences,"heuristic":true});
 if flesch{
  let en:Vec<_>=words.iter().filter(|w|english(w)).collect();
  report["flesch_reading_ease_approx"]=if en.is_empty()||en_sentences==0||text.chars().any(|c|c.is_alphabetic()&&!c.is_ascii()){Value::Null}else{json!(round(206.835-1.015*en.len() as f64/en_sentences as f64-84.6*en.iter().map(|s|syllables(s)).sum::<usize>() as f64/en.len() as f64,2))};
  report["flesch_note"]=json!("English-only approximate vowel groups; not a writing-quality or intelligence measure.");
 }
 Ok(Analysis{report,long_sentences,repeated:phrases})
}
pub fn load_text(path:&Path)->Res<String>{
 if !std::fs::metadata(path).map_err(|e|e.to_string())?.is_file(){return Err("Select ordinary file".into())}
 let f=File::open(path).map_err(|e|e.to_string())?;
 if !f.metadata().map_err(|e|e.to_string())?.is_file(){return Err("Select ordinary file".into())}
 read_text(f)
}
pub fn read_text(r:impl Read)->Res<String>{
 let mut data=vec![];r.take((MAX_BYTES+1) as u64).read_to_end(&mut data).map_err(|e|e.to_string())?;
 if data.len()>MAX_BYTES{return Err("File exceeds 1 MB".into())}
 let t=String::from_utf8(data).map_err(|_|"Use UTF-8".to_string())?;let t=t.strip_prefix('\u{feff}').unwrap_or(&t);
 if t.chars().count()>MAX_CHARS||t.contains('\0'){return Err("Text limit or NUL violation".into())}Ok(t.to_owned())
}
pub fn export_report(path:&Path,a:&Analysis)->Res<()>{
 if !path.extension().is_some_and(|e|e.eq_ignore_ascii_case("json")){return Err("Choose new JSON".into())}
 let mut bytes=serde_json::to_vec_pretty(&a.report).map_err(|e|e.to_string())?;bytes.push(b'\n');
 OpenOptions::new().write(true).create_new(true).open(path).and_then(|mut f|f.write_all(&bytes)).map_err(|e|e.to_string())
}
