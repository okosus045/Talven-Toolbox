use readabilitylens::*;
#[test]fn counts(){let r=analyze("One two. Three?\n\nFour five six!",200,25,3,false).unwrap();assert_eq!(r.report["words"],6);assert_eq!(r.report["sentences"],3);assert_eq!(r.report["paragraphs"],2);}
#[test]fn crlf(){assert_eq!(analyze("One.\r\n\r\nTwo.",200,25,3,false).unwrap().report["paragraphs"],2);assert_eq!(analyze("One\r\nTwo",200,25,3,false).unwrap().report["paragraphs"],1);}
#[test]fn unicode(){assert_eq!(analyze("Привет мир! 42 кота.",200,25,3,false).unwrap().report["words"],4)}
#[test]fn empty(){assert_eq!(analyze("",200,25,3,false).unwrap().report["words"],0)}
#[test]fn wpm(){assert_eq!(analyze(&"word ".repeat(100),100,25,3,false).unwrap().report["estimated_reading_seconds"],60.)}
#[test]fn highlight(){let t="A B C. D E.";let a=analyze(t,200,3,3,false).unwrap();assert_eq!(&t[a.long_sentences[0].start..a.long_sentences[0].end],"A B C.");}
#[test]fn repeated(){let t="Red Blue Green. Red BLUE green!";let a=analyze(t,200,25,3,false).unwrap();assert_eq!(a.repeated[0].text,"red blue green");assert_eq!(a.repeated[0].count,2);assert_eq!(&t[a.repeated[0].spans[1].0..a.repeated[0].spans[1].1],"Red BLUE green");}
#[test]fn no_cross(){assert_eq!(analyze("Red blue. Green Red. Blue Green.",200,25,3,false).unwrap().report["repeated_phrase_types"],0);}
#[test]fn flesch(){assert_eq!(analyze("A cat sat.",200,25,3,true).unwrap().report["flesch_reading_ease_approx"],119.19);assert!(analyze("Привет мир.",200,25,3,true).unwrap().report["flesch_reading_ease_approx"].is_null());}
#[test]fn bounds(){assert!(analyze(&"x".repeat(MAX_CHARS+1),200,25,3,false).is_err());assert!(analyze("a",0,25,3,false).is_err());assert!(analyze("a",200,25,9,false).is_err());}
#[test]fn punctuation_linear(){assert_eq!(analyze(&("!".repeat(50000)+"word"),200,25,3,false).unwrap().report["words"],1);}
#[test]fn privacy(){let a=analyze("Secret token.",200,25,3,false).unwrap();assert!(!a.report.to_string().contains("Secret"));}
#[test]fn cli(){use std::io::Write;use std::process::{Command,Stdio};let mut c=Command::new(env!("CARGO_BIN_EXE_readabilitylens")).args(["inspect","--stdin","--wpm","100"]).stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();c.stdin.take().unwrap().write_all(b"Secret example only.").unwrap();let p=c.wait_with_output().unwrap();assert!(p.status.success());let t=String::from_utf8(p.stdout).unwrap();assert!(!t.contains("Secret"));assert_eq!(serde_json::from_str::<serde_json::Value>(&t).unwrap()["words"],3);}
#[test]fn exclusive_report(){let p=std::env::temp_dir().join(format!("readabilitylens-test-{}-report.json",std::process::id()));let a=analyze("Private example. Private example.",200,25,2,false).unwrap();export_report(&p,&a).unwrap();let before=std::fs::read(&p).unwrap();assert!(export_report(&p,&a).is_err());assert_eq!(before,std::fs::read(&p).unwrap());assert!(!String::from_utf8(before).unwrap().to_lowercase().contains("private"));std::fs::remove_file(p).unwrap();}
