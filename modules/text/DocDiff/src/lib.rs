use serde_json::{json,Value};use std::{collections::HashMap,hash::Hash,path::Path,fs::{File,OpenOptions},io::{Read,Write}};
pub const MAX_BYTES:usize=4*1024*1024;pub const MAX_CHARS:usize=2_000_000;pub const MAX_LINES:usize=20_000;pub const MAX_PAIRS:usize=2_000_000;pub const MAX_CHAR_LINE:usize=4096;pub const MAX_CHAR_TOTAL:usize=10_000_000;
pub const ENCODINGS:[&str;6]=["utf-8","utf-16","utf-16-le","utf-16-be","cp1251","windows-1252"];pub type Res<T>=Result<T,String>;
#[derive(Clone,Copy,Debug,Default)]pub struct Options{pub ignore_whitespace:bool,pub ignore_line_endings:bool}
#[derive(Clone,Debug)]pub struct Op{pub kind:&'static str,pub i:usize,pub j:usize,pub k:usize,pub l:usize}
#[derive(Clone,Debug)]pub struct Character{pub left_line:usize,pub right_line:usize,pub left_spans:Vec<(usize,usize)>,pub right_spans:Vec<(usize,usize)>,pub coarse:bool}
#[derive(Clone,Debug)]pub struct Comparison{pub left:Vec<String>,pub right:Vec<String>,pub opcodes:Vec<Op>,pub characters:Vec<Character>,pub report:Value,pub options:Options}
pub fn split_lines(text:&str)->Res<Vec<String>>{
 if text.chars().count()>MAX_CHARS{return Err("Text exceeds 2 million code points".into())}
 let mut out=vec![];let mut pos=0;let b=text.as_bytes();let mut i=0;
 while i<b.len(){if b[i]==b'\n'||b[i]==b'\r'{i+=1;if b[i-1]==b'\r'&&b.get(i)==Some(&b'\n'){i+=1;}out.push(text[pos..i].to_owned());pos=i;if out.len()>MAX_LINES{return Err("Text exceeds 20,000 lines".into())}}else{i+=1}}
 if pos<text.len(){out.push(text[pos..].to_owned())}if out.len()>MAX_LINES{return Err("Text exceeds 20,000 lines".into())}Ok(out)
}
pub fn body_end(s:&str)->(&str,&str){for end in ["\r\n","\r","\n"]{if let Some(b)=s.strip_suffix(end){return(b,end)}}(s,"")}
pub fn from_bytes(raw:&[u8],enc:&str)->Res<(String,Value)>{
 if raw.len()>MAX_BYTES{return Err("File exceeds 4 MiB".into())}let bom=if raw.starts_with(b"\xef\xbb\xbf"){Some("UTF-8")}else if raw.starts_with(b"\xff\xfe"){Some("UTF-16 LE")}else if raw.starts_with(b"\xfe\xff"){Some("UTF-16 BE")}else{None};
 let t=match enc{"utf-8"=>String::from_utf8(raw.to_vec()).map_err(|_|"Invalid input encoding".to_string())?,
 "utf-16"|"utf-16-le"|"utf-16-be"=>{let (le,b)=if enc=="utf-16"{match bom{Some("UTF-16 LE")=>(true,&raw[2..]),Some("UTF-16 BE")=>(false,&raw[2..]),_=>return Err("BOM-aware UTF-16 requires BOM; use explicit LE/BE".into())}}else{(enc=="utf-16-le",raw)};if b.len()%2!=0{return Err("Invalid input encoding".into())}let v:Vec<_>=b.chunks_exact(2).map(|p|if le{u16::from_le_bytes([p[0],p[1]])}else{u16::from_be_bytes([p[0],p[1]])}).collect();String::from_utf16(&v).map_err(|_|"Invalid input encoding".to_string())?},
 "cp1251"|"windows-1252"=>{if raw.iter().any(|b|if enc=="cp1251"{*b==0x98}else{matches!(b,0x81|0x8d|0x8f|0x90|0x9d)}){return Err("Invalid input encoding".into())}let c=if enc=="cp1251"{encoding_rs::WINDOWS_1251}else{encoding_rs::WINDOWS_1252};c.decode_without_bom_handling_and_without_replacement(raw).ok_or("Invalid input encoding")?.into_owned()},_=>return Err("Unsupported encoding".into())};
 split_lines(&t)?;Ok((t,json!({"encoding":enc,"byte_length":raw.len(),"input_bom":bom})))
}
pub fn read_text(path:&Path,enc:&str)->Res<(String,Value)>{if !std::fs::metadata(path).map_err(|_|"Input unavailable")?.is_file(){return Err("Select ordinary file".into())}let f=File::open(path).map_err(|_|"Could not open source")?;let mut b=vec![];f.take((MAX_BYTES+1)as u64).read_to_end(&mut b).map_err(|_|"Read failed")?;from_bytes(&b,enc)}
fn normalize(s:&str,o:Options)->String{let(b,e)=body_end(s);let body=if o.ignore_whitespace{b.split_whitespace().collect::<Vec<_>>().join(" ")}else{b.to_owned()};body+if o.ignore_line_endings&&!e.is_empty(){"\n"}else{e}}
fn push_gap(out:&mut Vec<Op>,i:usize,j:usize,k:usize,l:usize){if i!=j||k!=l{out.push(Op{kind:if i==j{"insert"}else if k==l{"delete"}else{"replace"},i,j,k,l})}}
fn push_equal(out:&mut Vec<Op>,i:usize,j:usize,k:usize,l:usize){if i==j{return}if let Some(last)=out.last_mut(){if last.kind=="equal"&&last.j==i&&last.l==k{last.j=j;last.l=l;return}}out.push(Op{kind:"equal",i,j,k,l})}
#[derive(Clone,Copy)]struct Match{i:usize,j:usize,parent:Option<usize>}
pub fn align<T:Eq+Hash>(a:&[T],b:&[T])->(Vec<Op>,bool){
 let(n,m)=(a.len(),b.len());let mut prefix=0;while prefix<n.min(m)&&a[prefix]==b[prefix]{prefix+=1}let mut suffix=0;while suffix<n-prefix&&suffix<m-prefix&&a[n-1-suffix]==b[m-1-suffix]{suffix+=1}
 let ae=n-suffix;let be=m-suffix;let mut indices:HashMap<&T,Vec<usize>>=HashMap::new();for j in prefix..be{indices.entry(&b[j]).or_default().push(j)}
 let mut density=0usize;for x in &a[prefix..ae]{density=density.saturating_add(indices.get(x).map_or(0,Vec::len));if density>MAX_PAIRS{break}}
 let mut out=vec![];push_equal(&mut out,0,prefix,0,prefix);
 if density>MAX_PAIRS{push_gap(&mut out,prefix,ae,prefix,be);push_equal(&mut out,ae,n,be,m);return(out,true)}
 // Bounded Hunt–Szymanski/LIS match reconstruction, O(candidate pairs log L).
 let mut nodes:Vec<Match>=Vec::with_capacity(density);let mut tails:Vec<usize>=vec![];
 for i in prefix..ae{if let Some(js)=indices.get(&a[i]){for &j in js.iter().rev(){
 let pos=tails.partition_point(|&idx|nodes[idx].j<j);let parent=if pos>0{Some(tails[pos-1])}else{None};let idx=nodes.len();nodes.push(Match{i,j,parent});if pos==tails.len(){tails.push(idx)}else{tails[pos]=idx}
 }}}
 let mut matches=vec![];let mut p=tails.last().copied();while let Some(idx)=p{let x=nodes[idx];matches.push((x.i,x.j));p=x.parent}matches.reverse();
 let(mut i,mut j)=(prefix,prefix);for (x,y) in matches{push_gap(&mut out,i,x,j,y);push_equal(&mut out,x,x+1,y,y+1);i=x+1;j=y+1}push_gap(&mut out,i,ae,j,be);push_equal(&mut out,ae,n,be,m);(out,false)
}
fn endings(lines:&[String])->Value{let mut n=[0usize;4];for l in lines{n[match body_end(l).1{"\r\n"=>0,"\n"=>1,"\r"=>2,_=>3}]+=1}json!({"CRLF":n[0],"LF":n[1],"CR":n[2],"missing_final":n[3]})}
pub fn compare(left_text:&str,right_text:&str,o:Options,lmeta:Option<&Value>,rmeta:Option<&Value>)->Res<Comparison>{
 let left=split_lines(left_text)?;let right=split_lines(right_text)?;let a:Vec<_>=left.iter().map(|l|normalize(l,o)).collect();let b:Vec<_>=right.iter().map(|l|normalize(l,o)).collect();let (ops,coarse)=align(&a,&b);
 let mut changes=vec![];let mut characters=vec![];let(mut equal,mut ignored,mut lc,mut rc,mut insert,mut delete,mut replace,mut budget)=(0,0,0,0,0,0,0,0usize);let mut char_partial=false;
 for op in &ops{let Op{kind,i,j,k,l}=*op;if kind=="equal"{equal+=j-i;ignored+=left[i..j].iter().zip(&right[k..l]).filter(|(x,y)|x!=y).count();continue}
 lc+=j-i;rc+=l-k;match kind{"insert"=>insert+=1,"delete"=>delete+=1,_=>replace+=1}
 changes.push(json!({"kind":kind,"left_start":i+1,"left_count":j-i,"right_start":k+1,"right_count":l-k}));
 if kind=="replace"{for(x,y)in(i..j).zip(k..l){let aa=body_end(&left[x]).0;let bb=body_end(&right[y]).0;if aa==bb{continue}let al=aa.chars().count();let bl=bb.chars().count();let work=al.max(1).saturating_mul(bl.max(1));let mut c=Character{left_line:x+1,right_line:y+1,left_spans:vec![],right_spans:vec![],coarse:false};if coarse||al>MAX_CHAR_LINE||bl>MAX_CHAR_LINE||work>MAX_PAIRS||budget+work>MAX_CHAR_TOTAL{c.coarse=true;char_partial=true;if al>0{c.left_spans.push((0,al))}if bl>0{c.right_spans.push((0,bl))}}else{budget+=work;let aa:Vec<_>=aa.chars().collect();let bb:Vec<_>=bb.chars().collect();for o in align(&aa,&bb).0{if o.kind!="equal"{if o.i<o.j{c.left_spans.push((o.i,o.j))}if o.k<o.l{c.right_spans.push((o.k,o.l))}}}}characters.push(c)}}
 }
 let mut r=json!({"schema":1,"options":{"ignore_whitespace":o.ignore_whitespace,"ignore_line_endings":o.ignore_line_endings},"left":{"lines":left.len(),"codepoints":left_text.chars().count(),"line_endings":endings(&left)},"right":{"lines":right.len(),"codepoints":right_text.chars().count(),"line_endings":endings(&right)},"exact_decoded_text_equal":left_text==right_text,"equal_under_options":changes.is_empty(),"equal_lines":equal,"ignored_equivalent_lines":ignored,"changed_blocks":changes.len(),"left_changed_lines":lc,"right_changed_lines":rc,"insert_blocks":insert,"delete_blocks":delete,"replace_blocks":replace,"coarse_line_alignment":coarse,"coarse_character_spans":char_partial,"character_pairs":characters.len(),"detailed_changes":changes.iter().take(1000).collect::<Vec<_>>(),"detailed_changes_truncated":changes.len()>1000,"warning":"Metadata-only report. Line alignment is heuristic; decoded text is compared, not byte-level encoding identity."});
 for(k,m)in[("left",lmeta),("right",rmeta)]{if let Some(m)=m{for f in ["encoding","byte_length","input_bom"]{if let Some(v)=m.get(f){r[k][f]=v.clone()}}}}
 Ok(Comparison{left,right,opcodes:ops,characters,report:r,options:o})
}
pub fn render(r:&Value)->String{let mut s=format!("DocDiff | metadata-only report\nLeft: {} lines · Right: {} lines\nExact decoded text equal: {} · Equal under options: {}\nChanged blocks: {} | Left changed: {} | Right changed: {}\n",r["left"]["lines"],r["right"]["lines"],r["exact_decoded_text_equal"],r["equal_under_options"],r["changed_blocks"],r["left_changed_lines"],r["right_changed_lines"]);if let Some(a)=r["detailed_changes"].as_array(){for c in a{s.push_str(&format!("{} | left {} (+{}) | right {} (+{})\n",c["kind"],c["left_start"],c["left_count"],c["right_start"],c["right_count"]));}}s.push_str("Metadata only; line alignment heuristic.\n");s}
pub fn review_patch(r:&Comparison)->String{
 let norm=|a:&[String]|a.iter().map(|l|{let(b,e)=body_end(l);b.to_owned()+if e.is_empty(){""}else{"\n"}}).collect::<Vec<_>>();let a=norm(&r.left);let b=norm(&r.right);let ops=align(&a,&b).0;let mut out=String::new();
 let range=|s:usize,n:usize|if n==1{(s+1).to_string()}else{format!("{},{}",if n==0{s}else{s+1},n)};
 for op in ops{if op.kind=="equal"{continue}if out.is_empty(){out.push_str("--- LEFT\n+++ RIGHT\n")}out.push_str(&format!("@@ -{} +{} @@\n",range(op.i,op.j-op.i),range(op.k,op.l-op.k)));
 for(marker,rows)in[('-',&a[op.i..op.j]),('+',&b[op.k..op.l])]{for line in rows{out.push(marker);out.push_str(line);if !line.ends_with('\n'){out.push_str("\n\\ No newline at end of file\n")}}}}
 out
}
pub fn save_bytes(p:&Path,b:&[u8])->Res<()>{if b.len()>16*1024*1024{return Err("Output exceeds 16 MiB".into())}let mut opts=OpenOptions::new();opts.create_new(true).write(true);#[cfg(unix)]{use std::os::unix::fs::OpenOptionsExt;opts.mode(0o600);}opts.open(p).and_then(|mut f|f.write_all(b)).map_err(|_|"Could not create new output; choose unused filename".into())}
pub fn save_report(p:&Path,r:&Value)->Res<()>{let b=serde_json::to_vec_pretty(r).map_err(|_|"Report serialization failed")?;save_bytes(p,&b)}
pub fn save_patch(p:&Path,r:&Comparison,include:bool)->Res<()>{if !include{return Err("Explicit approval required; patch includes source text".into())}save_bytes(p,review_patch(r).as_bytes())}
