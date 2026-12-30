use clap::Parser;
use std::path::PathBuf;
use unicodehealth::*;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    report: Option<PathBuf>,
    #[arg(long)]
    normalize: Option<String>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    gui: bool,
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{e}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let a = Args::parse();
    if a.gui || a.file.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let s = read(&a.file.unwrap())?;
    let r = analyze(&s)?;
    if let Some(form) = a.normalize {
        let p = a.output.ok_or("--normalize requires explicit --output")?;
        let out = normalize(&s, &form)?;
        write_new(out.as_bytes(), &p)?
    } else if a.output.is_some() {
        return Err("--output requires --normalize".into());
    }
    if let Some(p) = a.report {
        save_report(&r, &p)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "{} Unicode scalars, {} UTF-8 bytes; NFC={} NFD={} NFKC={} NFKD={}",
            r.scalars, r.bytes, r.nfc, r.nfd, r.nfkc, r.nfkd
        );
        for (k, v) in r.counts {
            println!("{k}: {v}")
        }
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        text: String,
        r: Option<Report>,
        form: String,
        preview: Option<String>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("UnicodeHealth");ui.small("Educational local Unicode inspection • no raw text in reports");ui.separator();ui.horizontal(|ui|{if ui.button("Select UTF-8 file").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match read(&p){Ok(s)=>{self.path=Some(p);self.text=s;self.r=None;self.preview=None},Err(e)=>self.msg=e.to_string()}}}if ui.button("Clear text").clicked(){self.path=None;self.text.clear();self.r=None;self.preview=None;}if ui.button("Analyze").clicked(){self.preview=None;match analyze(&self.text){Ok(r)=>{self.msg=format!("{} scalars; {} flagged characters",r.scalars,r.counts.values().sum::<usize>());self.r=Some(r)},Err(err)=>{self.r=None;self.msg=err.to_string()}}}});ui.label(&self.msg);ui.label("Paste/type text or select a file (visible locally)");if ui.add(e::TextEdit::multiline(&mut self.text).desired_rows(5).desired_width(f32::INFINITY).char_limit(4*1024*1024)).changed(){self.r=None;self.preview=None}if let Some(r)=&self.r{ui.label(format!("NFC {}  NFD {}  NFKC {}  NFKD {}",r.nfc,r.nfd,r.nfkc,r.nfkd));ui.horizontal(|ui|{ui.label("Filter category");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("unicode-report.json").save_file(){self.msg=save_report(r,&p).map(|_|"Saved new report".into()).unwrap_or_else(|e|e.to_string());}}});e::ScrollArea::vertical().max_height(220.).show(ui,|ui|{for f in r.findings.iter().filter(|f|f.category.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{}:{} • byte {} • {} • {}",f.line,f.column,f.byte_offset,f.codepoint,f.category));}});if r.truncated{ui.small("Showing first 10,000 findings; counts include all.");}}
ui.separator();ui.horizontal(|ui|{let old=self.form.clone();e::ComboBox::from_label("Normalization").selected_text(&self.form).show_ui(ui,|ui|{for n in["nfc","nfd","nfkc","nfkd"]{ui.selectable_value(&mut self.form,n.into(),n);}});if old!=self.form{self.preview=None}if ui.button("Generate normalized preview").clicked(){match normalize(&self.text,&self.form){Ok(s)=>self.preview=Some(s),Err(err)=>self.msg=err.to_string()}}if let Some(p)=&self.preview{if ui.button("Save NEW normalized text").clicked(){if let Some(dst)=rfd::FileDialog::new().set_file_name("normalized.txt").save_file(){self.msg=write_new(p.as_bytes(),&dst).map(|_|"New copy saved".into()).unwrap_or_else(|e|e.to_string());}}}});if let Some(p)=&self.preview{let mut visible:String=p.chars().take(4000).collect();ui.add(e::TextEdit::multiline(&mut visible).desired_rows(4).interactive(false));ui.small("Preview first 4000 scalars. Compatibility normalization may change meaning.");} });
        }
    }
    eframe::run_native(
        "UnicodeHealth",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            let (text, msg) = match a.file.as_ref().map(|p| read(p)) {
                Some(Ok(s)) => (s, String::new()),
                Some(Err(e)) => (String::new(), e.to_string()),
                None => (String::new(), String::new()),
            };
            Ok(Box::new(App {
                path: a.file,
                text,
                r: None,
                form: a.normalize.unwrap_or("nfc".into()),
                preview: None,
                msg,
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
