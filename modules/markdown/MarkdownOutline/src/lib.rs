use regex::Regex;use serde::Serialize;use serde_json::{json,Value};use unicode_normalization::UnicodeNormalization;
use std::{collections::{HashSet,HashMap},path::Path,fs::{OpenOptions,symlink_metadata},io::{Read,Write},sync::{OnceLock,atomic::{AtomicBool,Ordering}}};
pub const MAX_BYTES:usize=2*1024*1024;pub const MAX_LINES:usize=100_000;pub const MAX_HEADINGS:usize=10_000;pub const MAX_TITLE:usize=4096;pub const MAX_FILES:usize=32;
pub type Res<T>=Result<T,String>;
#[derive(Clone,Debug,Serialize)]pub struct Heading{pub index:usize,pub level:usize,pub line:usize,pub end_line:usize,pub title:String,pub anchor:String,pub base_anchor:String,pub parent:Option<usize>,pub depth:usize,pub direct_words:usize,pub subtree_words:usize}
#[derive(Clone,Debug,Serialize)]pub struct Issue{pub line:usize,pub category:&'static str,pub level:Option<usize>,pub detail:String}
#[derive(Clone,Debug,Default)]pub struct Outline{pub file:String,pub headings:Vec<Heading>,pub issues:Vec<Issue>,pub total_lines:usize,pub word_count:usize,pub prose_words:usize,pub introduction_words:usize,pub duplicate_groups:usize,pub partial:bool,pub cancelled:bool,pub text:String}
impl Outline{pub fn report(&self,include:bool)->Value{
 let mut v=json!({"file":self.file,"heading_count":self.headings.len(),"total_lines":self.total_lines,"word_count":self.word_count,"prose_words":self.prose_words,"introduction_words":self.introduction_words,"duplicate_anchor_groups":self.duplicate_groups,"issues":self.issues,"partial":self.partial,"cancelled":self.cancelled,"notes":["Lightweight ATX/Setext outline, not a complete Markdown parser or renderer.","Anchors use a documented local slug approximation; a target renderer can use different anchors.","Word counts are approximate, exclude fenced/indented code and comments, and count headings separately from prose."]});if include{v["headings"]=json!(self.headings);}v}}
struct Patterns{atx:Regex,setext:Regex,fence:Regex,thematic:Regex,block:Regex,words:Regex,slug:Regex,link:Regex,reference:Regex,tag:Regex,emphasis:Regex,escape:Regex,entity:Regex,hash:Regex,closing:Regex}
fn p()->&'static Patterns{static P:OnceLock<Patterns>=OnceLock::new();P.get_or_init(||{let r=|s|Regex::new(s).unwrap();Patterns{
 atx:r(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|[ \t]*$)"),setext:r(r"^ {0,3}(=+|-+)[ \t]*$"),fence:r(r"^ {0,3}(`{3,}|~{3,})(.*)$"),thematic:r(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"),block:r(r"^ {0,3}(?:>|[-+*][ \t]+|\d{1,9}[.)][ \t]+|\[[^]]+\]:|<[/!?A-Za-z])"),
 words:r(r"[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*"),slug:r(r"[\p{L}\p{N}\p{M}]"),link:r(r"!?\[([^]\n]{0,1024})\]\([^\n)]{0,1024}\)"),reference:r(r"!?\[([^]\n]{0,1024})\]\[[^]\n]{0,1024}\]"),tag:r(r"<[^>\n]{1,1024}>"),emphasis:r(r"(^|[^\p{L}\p{N}_])_{1,2}([^_\n]{1,2048})_{1,2}($|[^\p{L}\p{N}_])"),escape:r(r##"\\([!"#$%&'()*+,\-./:;<=>?@\[\]\\^_`{|}~])"##),entity:r(r"&(?:#[xX][0-9A-Fa-f]{1,6}|#\d{1,8}|[a-zA-Z]{2,16});"),hash:r(r"^#+$"),closing:r(r"[ \t]+#+[ \t]*$")}})}
fn decode_entity(s:&str)->String{let a=&s[1..s.len()-1];let value=match a{"amp"=>Some('&'),"lt"=>Some('<'),"gt"=>Some('>'),"quot"=>Some('"'),"apos"=>Some('\''),"nbsp"=>Some('\u{a0}'),"copy"=>Some('©'),"reg"=>Some('®'),"ndash"=>Some('–'),"mdash"=>Some('—'),_=>{
 if let Some(n)=a.strip_prefix("#x").or_else(||a.strip_prefix("#X")){u32::from_str_radix(n,16).ok().and_then(char::from_u32)}else if let Some(n)=a.strip_prefix('#'){n.parse::<u32>().ok().and_then(char::from_u32)}else{None}
 }};value.map(|c|c.to_string()).unwrap_or_else(||s.to_owned())}
pub fn plain_inline(s:&str)->String{let v=p().link.replace_all(s,"$1");let v=p().reference.replace_all(&v,"$1");let v=p().tag.replace_all(&v,"");let v=p().emphasis.replace_all(&v,"$1$2$3");let v=p().escape.replace_all(&v,"$1");let v=v.replace(['`','*','~'],"");p().entity.replace_all(&v,|c:&regex::Captures|decode_entity(&c[0])).trim().to_owned()}
pub fn words(s:&str)->usize{p().words.find_iter(&plain_inline(s)).count()}
pub fn slug(s:&str)->String{let mut result=String::new();let mut gap=false;for c in plain_inline(s).nfc().flat_map(char::to_lowercase){
 if c.is_whitespace(){gap=!result.is_empty();}else if c=='-'||c=='_'||p().slug.is_match(c.encode_utf8(&mut [0u8;4])){if gap{result.push('-');gap=false;}result.push(c);}
 }if result.is_empty(){"section".into()}else{result}}
fn issue(out:&mut Outline,line:usize,category:&'static str,level:Option<usize>,detail:&str){out.issues.push(Issue{line,category,level,detail:detail.into()})}
fn add(out:&mut Outline,heading_lines:&mut[bool],level:usize,first:usize,last:usize,title:String)->bool{
 if out.headings.len()>=MAX_HEADINGS{out.partial=true;issue(out,first,"HEADING_LIMIT",Some(level),"Remaining headings were not analyzed.");return false}
 let title=if title.chars().count()>MAX_TITLE{out.partial=true;issue(out,first,"TITLE_LIMIT",Some(level),"Heading title clipped; TOC generation disabled.");title.chars().take(MAX_TITLE).collect()}else{title};
 let index=out.headings.len();out.headings.push(Heading{index,level,line:first,end_line:last,title,anchor:String::new(),base_anchor:String::new(),parent:None,depth:0,direct_words:0,subtree_words:0});
 heading_lines[first-1..last].fill(true);true
}
fn strip_comments(raw:&str,in_comment:&mut bool)->String{
 let mut line=raw;let mut result=String::new();
 loop{
 if *in_comment{if let Some(i)=line.find("-->"){line=&line[i+3..];*in_comment=false;}else{return result}}
 else if let Some(i)=line.find("<!--"){result.push_str(&line[..i]);line=&line[i+4..];*in_comment=true;}else{result.push_str(line);return result}
 }
}
pub fn analyze(text:&str,file:&str,cancel:Option<&AtomicBool>)->Res<Outline>{
 if text.len()>MAX_BYTES{return Err("Markdown text exceeds 2 MiB".into())}
 let norm=text.replace("\r\n","\n").replace('\r',"\n");let all:Vec<_>=norm.split_terminator('\n').collect();let total=all.len();let mut out=Outline{file:file.into(),total_lines:total,..Default::default()};
 let lines=&all[..all.len().min(MAX_LINES)];if total>MAX_LINES{out.partial=true;issue(&mut out,MAX_LINES,"LINE_LIMIT",None,"Remaining lines were not analyzed.")}
 let mut total_words=vec![0usize;lines.len()];let mut heading_lines=vec![false;lines.len()];let mut paragraph:Vec<(usize,String)>=vec![];let mut fence:Option<(u8,usize)>=None;let mut in_comment=false;let mut processed=0;
 for (i,raw) in lines.iter().enumerate(){
 if cancel.is_some_and(|c|c.load(Ordering::Relaxed)){out.cancelled=true;out.partial=true;break}
 let n=i+1;processed=n;
 if let Some((ch,count))=fence{let s=raw.trim_start_matches(' ');if raw.len()-s.len()<=3{
 let k=s.bytes().take_while(|x|*x==ch).count();if k>=count&&s[k..].chars().all(|c|c==' '||c=='\t'){fence=None;}}
 paragraph.clear();continue}
 let line=strip_comments(raw,&mut in_comment);
 if line.is_empty()||line.trim().is_empty(){paragraph.clear();continue}
 if let Some(c)=p().fence.captures(&line){let marker=c.get(1).unwrap().as_str();let rest=c.get(2).unwrap().as_str();
 if !marker.starts_with('`')||!rest.contains('`'){fence=Some((marker.as_bytes()[0],marker.len()));paragraph.clear();continue}}
 if line.starts_with("    ")||line.starts_with('\t'){paragraph.clear();continue}
 if let Some(c)=p().atx.captures(&line){let level=c[1].len();let raw=c.get(2).map(|m|m.as_str()).unwrap_or("").trim();let title=if p().hash.is_match(raw){String::new()}else{p().closing.replace(raw,"").trim().to_owned()};total_words[i]=words(&title);
 if !add(&mut out,&mut heading_lines,level,n,n,title){break}paragraph.clear();continue}
 if let Some(c)=p().setext.captures(&line){if !paragraph.is_empty(){let title=paragraph.iter().map(|(_,x)|x.trim()).collect::<Vec<_>>().join(" ");let level=if c[1].starts_with('='){1}else{2};
 if !add(&mut out,&mut heading_lines,level,paragraph[0].0,n,title){break}paragraph.clear();continue}}
 if p().thematic.is_match(&line){paragraph.clear();continue}total_words[i]=words(&line);if p().block.is_match(&line){paragraph.clear()}else{paragraph.push((n,line))}
 }
 if fence.is_some()&&!out.cancelled{issue(&mut out,processed.max(1),"UNCLOSED_FENCE",None,"Code fence remained open at end of analyzed text.")}
 if in_comment&&!out.cancelled{issue(&mut out,processed.max(1),"UNCLOSED_COMMENT",None,"HTML comment remained open at end of analyzed text.")}
 let mut prefix=vec![0usize];for i in 0..processed{prefix.push(prefix[i]+if heading_lines[i]{0}else{total_words[i]});}
 out.word_count=total_words[..processed].iter().sum();out.prose_words=*prefix.last().unwrap();out.introduction_words=if let Some(h)=out.headings.first(){prefix[h.line-1]}else{out.prose_words};
 let mut stack:Vec<usize>=vec![];let mut used=HashSet::new();let mut groups:HashMap<String,usize>=HashMap::new();let mut suffixes:HashMap<String,usize>=HashMap::new();
 for i in 0..out.headings.len(){
 let (level,line)=(out.headings[i].level,out.headings[i].line);
 while stack.last().is_some_and(|&j|out.headings[j].level>=level){let j=stack.pop().unwrap();out.headings[j].subtree_words=prefix[line-1]-prefix[out.headings[j].end_line];}
 let parent=stack.last().copied();let parent_level=parent.map_or(0,|j|out.headings[j].level);let depth=parent.map_or(0,|j|out.headings[j].depth+1);
 if level>parent_level+1{issue(&mut out,line,"HEADING_GAP",Some(level),&format!("Nearest parent level {parent_level}; jumps to H{level}."))}
 let base=slug(&out.headings[i].title);*groups.entry(base.clone()).or_default()+=1;let mut candidate=base.clone();
 if used.contains(&candidate){issue(&mut out,line,"DUPLICATE_ANCHOR",Some(level),"Base anchor conflicts with an earlier assigned anchor; suffix allocated.");let suffix=suffixes.entry(base.clone()).or_insert(1);loop{candidate=format!("{base}-{suffix}");*suffix+=1;if !used.contains(&candidate){break}}}
 used.insert(candidate.clone());let h=&mut out.headings[i];h.parent=parent;h.depth=depth;h.base_anchor=base;h.anchor=candidate;stack.push(i);
 }
 for j in stack{out.headings[j].subtree_words=out.prose_words-prefix[out.headings[j].end_line];}
 for i in 0..out.headings.len(){let end=out.headings.get(i+1).map_or(processed,|h|h.line-1);out.headings[i].direct_words=prefix[end]-prefix[out.headings[i].end_line];}
 out.duplicate_groups=groups.values().filter(|n|**n>1).count();out.issues.sort_by_key(|i|(i.line,i.category));out.text=norm;Ok(out)
}
fn local(p:&Path)->Res<()>{let s=p.to_string_lossy();if s.starts_with("\\\\")||s.starts_with("//"){Err("Network/UNC path not supported".into())}else{Ok(())}}
fn ordinary(m:&std::fs::Metadata)->bool{#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return false}}m.file_type().is_file()}
fn ext(p:&Path)->String{p.extension().and_then(|e|e.to_str()).unwrap_or("").to_ascii_lowercase()}
pub fn load(path:&Path,cancel:Option<&AtomicBool>)->Res<Outline>{
 local(path)?;if !["md","markdown","mdown","mkd"].contains(&ext(path).as_str()){return Err("Choose Markdown file".into())}let m=symlink_metadata(path).map_err(|e|e.to_string())?;
 if !ordinary(&m)||m.len()>MAX_BYTES as u64{return Err("Choose ordinary local Markdown ≤2 MiB".into())}
 let mut options=OpenOptions::new();options.read(true);
 #[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;options.custom_flags(libc::O_NOFOLLOW|libc::O_NONBLOCK);}
 #[cfg(windows)]{use std::os::windows::fs::OpenOptionsExt;options.custom_flags(0x00200000);}
 let f=options.open(path).map_err(|e|e.to_string())?;let before=f.metadata().map_err(|e|e.to_string())?;if !ordinary(&before)||before.len()!=m.len()||before.modified().ok()!=m.modified().ok(){return Err("File changed before read".into())}
 let mut bytes=vec![];(&f).take((MAX_BYTES+1) as u64).read_to_end(&mut bytes).map_err(|e|e.to_string())?;let after=f.metadata().map_err(|e|e.to_string())?;
 if bytes.len()>MAX_BYTES||before.len()!=after.len()||before.modified().ok()!=after.modified().ok(){return Err("File size limit or changed during read".into())}
 let t=String::from_utf8(bytes).map_err(|_|"Invalid UTF-8".to_string())?;let t=t.strip_prefix('\u{feff}').unwrap_or(&t);let file=if path.is_absolute(){path.to_owned()}else{std::env::current_dir().map_err(|e|e.to_string())?.join(path)};analyze(t,&file.to_string_lossy(),cancel)
}
fn url_fragment(s:&str)->String{let mut out=String::new();for b in s.bytes(){if b.is_ascii_alphanumeric()||matches!(b,b'-'|b'_'|b'.'|b'~'){out.push(b as char)}else{out.push_str(&format!("%{b:02X}"))}}out}
pub fn toc(out:&Outline)->Res<String>{
 if out.partial||out.cancelled||out.headings.is_empty(){return Err("TOC needs complete outline with headings".into())}
 let mut rows=String::new();for h in &out.headings{let title=plain_inline(&h.title);let label=title.replace('&',"&amp;").replace('<',"&lt;").replace('>',"&gt;").replace('\\',"\\\\").replace('[',"\\[").replace(']',"\\]").replace('\n'," ");let label=if label.is_empty(){"Untitled heading"}else{&label};rows.push_str(&format!("{}- [{}](#{})\n","  ".repeat(h.depth),label,url_fragment(&h.anchor)));}Ok(rows)
}
pub fn write_toc(out:&Outline,path:&Path)->Res<()>{local(path)?;if !["md","markdown"].contains(&ext(path).as_str()){return Err("Choose new Markdown file".into())}
 let bytes=toc(out)?;OpenOptions::new().create_new(true).write(true).open(path).and_then(|mut f|f.write_all(bytes.as_bytes())).map_err(|e|e.to_string())}
pub fn format_report(out:&Outline,include:bool)->String{
 let mut s=format!("File: {}\nHeadings: {} · Words: {} · Prose words: {}\nPotential duplicate anchor groups: {}\n",out.file,out.headings.len(),out.word_count,out.prose_words,out.duplicate_groups);
 for i in &out.issues{s.push_str(&format!("Line {}: [{}] {}\n",i.line,i.category,i.detail));}
 if include{for h in &out.headings{s.push_str(&format!("{}H{} line {}: {} (#{})\n","  ".repeat(h.depth),h.level,h.line,h.title,h.anchor));}}
 if out.partial{s.push_str("WARNING: partial outline.\n")}s.push_str("Anchors and word counts are approximate; no original files changed.");s
}
