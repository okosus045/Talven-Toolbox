use keyboardrescue::*;
#[test]fn exhaustive(){assert_eq!(EN.chars().count(),94);assert_eq!(RU.chars().count(),94);assert_eq!(convert(EN,"en-ru").unwrap(),RU);assert_eq!(convert(RU,"ru-en").unwrap(),EN);assert_eq!(EN.chars().collect::<std::collections::HashSet<_>>().len(),94);assert_eq!(RU.chars().collect::<std::collections::HashSet<_>>().len(),94);}
#[test]fn example(){assert_eq!(convert("Ghbdtn","en-ru").unwrap(),"Привет");assert_eq!(convert("Руддщ цщкдв!","ru-en").unwrap(),"Hello world!");}
#[test]fn punctuation(){assert_eq!(convert("Ghbdtn! Rfr ltkf&","en-ru").unwrap(),"Привет! Как дела?");}
#[test]fn emoji_crlf(){assert_eq!(convert("Ghbdtn\r\n😀\t","en-ru").unwrap(),"Привет\r\n😀\t");}
#[test]fn hint(){assert_eq!(suggest("Ghbdtn").unwrap().direction,Some("en-ru"));assert_eq!(suggest("Руддщ цщкдв").unwrap().direction,Some("ru-en"));assert_eq!(suggest("hello world").unwrap().direction,None);assert_eq!(suggest("!?").unwrap().direction,None);}
#[test]fn limits(){assert!(convert(&"x".repeat(MAX_CHARS+1),"en-ru").is_err());assert!(convert("x","other").is_err());assert!(read_reader(&vec![0u8;MAX_BYTES+1][..]).is_err());}
#[test]fn utf8_bom(){assert_eq!(read_reader(&b"\xef\xbb\xbfGhbdtn\r\n"[..]).unwrap(),"Ghbdtn\r\n");assert!(read_reader(&[255u8][..]).is_err());}
#[test]fn exclusive(){let p=std::env::temp_dir().join(format!("keyboardrescue-{}-new.txt",std::process::id()));write_new(&p,"Привет").unwrap();assert!(write_new(&p,"other").is_err());assert_eq!(read_local(&p).unwrap(),"Привет");std::fs::remove_file(p).unwrap();}
#[test]fn cli(){use std::io::Write;use std::process::{Command,Stdio};let mut c=Command::new(env!("CARGO_BIN_EXE_keyboardrescue")).args(["--stdin","--direction","en-ru"]).stdin(Stdio::piped()).stdout(Stdio::piped()).spawn().unwrap();c.stdin.take().unwrap().write_all(b"Ghbdtn\r\n").unwrap();let p=c.wait_with_output().unwrap();assert!(p.status.success());assert_eq!(p.stdout,"Привет\r\n".as_bytes());}
#[test]fn json_cli(){let p=std::process::Command::new(env!("CARGO_BIN_EXE_keyboardrescue")).args(["--text","Ghbdtn","--json","--suggest"]).output().unwrap();assert!(p.status.success());let v:serde_json::Value=serde_json::from_slice(&p.stdout).unwrap();assert_eq!(v["en_ru"],"Привет");assert_eq!(v["hint"]["direction"],"en-ru");}
#[test]fn ambiguous_hint(){assert_eq!(suggest("abc Привет").unwrap().direction,None);assert_eq!(suggest("zzzzzz").unwrap().direction,None);}
#[test]fn identity_chars(){assert_eq!(convert("😀\n\t \u{200b}漢","en-ru").unwrap(),"😀\n\t \u{200b}漢");}
#[test]fn roundtrip(){let t=EN.to_owned()+"\r\n😀漢";assert_eq!(convert(&convert(&t,"en-ru").unwrap(),"ru-en").unwrap(),t);}
#[test]fn no_hint_default(){assert!(preview("hello",false).unwrap().hint.is_none());}
#[cfg(unix)]#[test]fn symlink_refused(){let root=std::env::temp_dir().join(format!("keyboardrescue-link-{}",std::process::id()));std::fs::create_dir(&root).unwrap();let p=root.join("a");let l=root.join("link");write_new(&p,"x").unwrap();std::os::unix::fs::symlink(&p,&l).unwrap();assert!(read_local(&l).is_err());std::fs::remove_file(l).unwrap();std::fs::remove_file(p).unwrap();std::fs::remove_dir(root).unwrap();}
