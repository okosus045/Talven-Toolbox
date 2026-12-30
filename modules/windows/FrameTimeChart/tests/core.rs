use frametimechart::*;
fn calc(s:&str,frame:usize,time:Option<usize>)->serde_json::Value{analyze(&parse(s,None).unwrap(),frame,time,"ms","s",50.,None).unwrap()}
#[test]fn stats(){let r=calc("time,frame\n0,10\n1,20\n2,30\n3,40\n",2,Some(1));assert_eq!(r["frames"],4);assert_eq!(r["p50_ms"],20.);assert_eq!(r["p95_ms"],40.);assert_eq!(r["p99_ms"],40.);assert_eq!(r["average_fps"],40.);assert_eq!(r["one_percent_low_fps"],25.)}
#[test]fn tail(){let s="frame\n".to_owned()+&(1..=101).map(|x|x.to_string()).collect::<Vec<_>>().join("\n");let r=calc(&s,1,None);assert_eq!(r["slow_frame_count"],2);assert!((r["one_percent_low_fps"].as_f64().unwrap()-1000./100.5).abs()<1e-10)}
#[test]fn invalid(){let r=calc("frame\n10\n0\n-1\nNaN\nInf\n1e100",1,None);assert_eq!(r["invalid_frames"],5)}
#[test]fn bad_time(){let r=calc("time,frame\n0,10\nbad,20\n2,30",2,Some(1));assert_eq!(r["invalid_timestamps"],1);assert_eq!(r["plotted_samples"],2)}
#[test]fn time_reset(){assert!(analyze(&parse("time,frame\n1,10\n0,20",None).unwrap(),2,Some(1),"ms","s",50.,None).is_err())}
#[test]fn locale(){assert_eq!(calc("time;frame\n1,5;12,5\n2,5;20,5",2,Some(1))["mean_ms"],16.5)}
#[test]fn units(){let r=analyze(&parse("time,frame\n1000,.01\n2000,.02",None).unwrap(),2,Some(1),"s","ms",50.,None).unwrap();assert_eq!(r["peak_ms"],20.);assert_eq!(r["axis_span"],1.)}
#[test]fn hist(){let r=calc("frame\n3\n4\n50\n1000",1,None);assert_eq!(r["spikes"],2);assert_eq!(r["histogram_counts"][0],1);assert_eq!(r["histogram_counts"][1],1)}
#[test]fn comparison(){let r=compare(calc("f\n20",1,None),calc("f\n10",1,None)).unwrap();assert_eq!(r["b_minus_a"]["average_fps"],50.)}
#[test]fn quote(){assert_eq!(calc("\"metric,1\"\n\"1,2\"",1,None)["peak_ms"],1.2)}
#[test]fn privacy(){let r=calc("private_time,private_frame\n987654,10\n987655,15",2,Some(1));let s=r.to_string();assert!(!s.contains("private"));assert!(!s.contains("987654"))}
#[test]fn cancel(){use std::sync::atomic::AtomicBool;let a=AtomicBool::new(true);assert!(parse("f\n20",Some(&a)).is_err())}
#[test]fn width(){assert!(parse("f,g\n10",None).is_err())}
#[test]fn all_invalid(){assert!(analyze(&parse("f\n0",None).unwrap(),1,None,"ms","s",50.,None).is_err())}
#[test]fn bad_quotes(){assert!(parse("f\n\"1",None).is_err());assert!(parse("f\n\"1\"x",None).is_err());}
#[test]fn width_limit(){assert!(parse(&("f\n".to_owned()+&",".repeat(300)),None).is_err());}
#[test]fn utf16(){use std::io::Write;let path=std::env::temp_dir().join(format!("frametimechart-test-{}-utf16.csv",std::process::id()));let mut f=std::fs::OpenOptions::new().create_new(true).write(true).open(&path).unwrap();f.write_all(&[255,254]).unwrap();for w in "time\tframe\n1\t15000".encode_utf16(){f.write_all(&w.to_le_bytes()).unwrap()}drop(f);let l=load(&path,None).unwrap();assert_eq!(analyze(&l,2,Some(1),"us","s",50.,None).unwrap()["peak_ms"],15.);std::fs::remove_file(path).unwrap();}
#[test]fn cli(){use std::io::Write;let path=std::env::temp_dir().join(format!("frametimechart-test-{}-cli.csv",std::process::id()));let mut f=std::fs::OpenOptions::new().create_new(true).write(true).open(&path).unwrap();f.write_all(b"f\n20").unwrap();drop(f);let p=std::process::Command::new(env!("CARGO_BIN_EXE_frametimechart")).arg("analyze").arg(&path).args(["--frame","1"]).output().unwrap();std::fs::remove_file(path).unwrap();assert!(p.status.success(),"{:?}",p.stderr);assert_eq!(serde_json::from_slice::<serde_json::Value>(&p.stdout).unwrap()["average_fps"],50.);}
#[test]fn exclusive_report(){let p=std::env::temp_dir().join(format!("frametimechart-test-{}-report.json",std::process::id()));let a=calc("f\n20",1,None);write_report(&p,&a).unwrap();let before=std::fs::read(&p).unwrap();assert!(write_report(&p,&a).is_err());assert_eq!(before,std::fs::read(&p).unwrap());std::fs::remove_file(p).unwrap();}
#[test]fn bad_options(){let l=parse("f\n20",None).unwrap();assert!(analyze(&l,0,None,"ms","s",50.,None).is_err());assert!(analyze(&l,1,Some(1),"ms","s",50.,None).is_err());assert!(analyze(&l,1,None,"ms","s",f64::INFINITY,None).is_err());}
