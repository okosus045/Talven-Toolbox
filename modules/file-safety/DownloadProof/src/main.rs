use clap::Parser;
use std::{path::PathBuf, sync::atomic::AtomicBool};
#[derive(Parser)]
#[command(version, about = "Local SHA-256/SHA-512 verification")]
struct Args {
    #[arg(required_unless_present = "gui")]
    files: Vec<PathBuf>,
    #[arg(long, conflicts_with = "manifest")]
    checksum: Option<String>,
    #[arg(long, conflicts_with = "checksum")]
    manifest: Option<PathBuf>,
    #[arg(long,default_value="auto",value_parser=["auto","sha256","sha512"])]
    algorithm: String,
    #[arg(long)]
    expected_bytes: Option<u64>,
    #[arg(long)]
    include_names: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() -> std::process::ExitCode {
    let a = Args::parse();
    if a.gui {
        #[cfg(feature = "gui")]
        {
            return if let Err(e) = gui::run() {
                eprintln!("{e}");
                2.into()
            } else {
                0.into()
            };
        }
        #[cfg(not(feature = "gui"))]
        {
            eprintln!("Rebuild with --features gui");
            return 2.into();
        }
    }
    let result = (|| -> Result<u8, String> {
        let reference = match (a.checksum, a.manifest) {
            (Some(d), None) => downloadproof::Reference::Digest(downloadproof::expected(
                &d,
                &a.algorithm,
                a.expected_bytes,
            )?),
            (None, Some(p)) if a.expected_bytes.is_none() => {
                downloadproof::Reference::Manifest(downloadproof::parse_manifest(&p)?, a.algorithm)
            }
            _ => {
                return Err(
                    "Choose checksum or manifest (expected size only with pasted checksum)".into(),
                )
            }
        };
        let r = downloadproof::report_files(
            &a.files,
            &reference,
            a.include_names,
            |_, _, _| {},
            &AtomicBool::new(false),
        )?;
        if let Some(p) = a.report {
            downloadproof::export(&r, &p)?
        }
        println!(
            "{}",
            serde_json::to_string_pretty(&r).map_err(|_| "Report encoding failed")?
        );
        Ok(if r.files.iter().all(|x| x.status == "match") {
            0
        } else {
            1
        })
    })();
    match result {
        Ok(n) => n.into(),
        Err(e) => {
            eprintln!("{e}");
            2.into()
        }
    }
}
#[cfg(feature = "gui")]
mod gui;
