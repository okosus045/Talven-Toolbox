use clap::Parser;
use csvrecorddiff::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    old: Option<PathBuf>,
    new: Option<PathBuf>,
    #[arg(long, default_value = "id")]
    old_key: String,
    #[arg(long, default_value = "id")]
    new_key: String,
    #[arg(long, default_value = "auto")]
    delimiter: String,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long)]
    include_keys: bool,
    #[arg(long)]
    json: bool,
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
    if a.gui || (a.old.is_none() && a.new.is_none()) {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let x = table::load(&a.old.ok_or("Select old table")?, &a.delimiter, &a.encoding)?;
    let y = table::load(&a.new.ok_or("Select new table")?, &a.delimiter, &a.encoding)?;
    let r = compare(&x, &y, &a.old_key, &a.new_key, a.include_keys)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "Matched {} • old only {} • new only {} • changed common fields {}",
            r.matched, r.old_only, r.new_only, r.changed_matched
        );
        for f in r.common_fields {
            println!(
                "{} • {} changed • {} blank→value • {} value→blank",
                f.header, f.changed, f.blank_to_value, f.value_to_blank
            )
        }
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        old: Option<PathBuf>,
        new: Option<PathBuf>,
        ak: String,
        bk: String,
        delimiter: String,
        encoding: String,
        details: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("CsvRecordDiff");ui.small("Stable-key field change profile • no raw cell values");for(label,p,k)in[("Old",&mut self.old,&mut self.ak),("New",&mut self.new,&mut self.bk)]{ui.horizontal(|ui|{if ui.button(format!("Select {label}")).clicked(){if let Some(x)=rfd::FileDialog::new().pick_file(){*p=Some(x);self.r=None}}ui.label(p.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());ui.label("Key header");if ui.text_edit_singleline(k).changed(){self.r=None}});}let old=(self.delimiter.clone(),self.encoding.clone(),self.details);ui.horizontal(|ui|{e::ComboBox::from_label("Delimiter").selected_text(&self.delimiter).show_ui(ui,|ui|{for n in["auto","comma","tab","semicolon","pipe"]{ui.selectable_value(&mut self.delimiter,n.into(),n);}});e::ComboBox::from_label("Encoding").selected_text(&self.encoding).show_ui(ui,|ui|{for n in table::ENCODINGS{ui.selectable_value(&mut self.encoding,n.into(),n);}});ui.checkbox(&mut self.details,"Include changed record keys");});if old!=(self.delimiter.clone(),self.encoding.clone(),self.details){self.r=None}if ui.button("Compare records").clicked(){self.r=None;match (||->Result<Report>{let x=table::load(self.old.as_ref().ok_or("Select old")?,&self.delimiter,&self.encoding)?;let y=table::load(self.new.as_ref().ok_or("Select new")?,&self.delimiter,&self.encoding)?;compare(&x,&y,&self.ak,&self.bk,self.details)})(){Ok(r)=>{self.msg=format!("{} matched • {} old-only • {} new-only • {} changed common fields",r.matched,r.old_only,r.new_only,r.changed_matched);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("Added headers {:?} • removed {:?}",r.added_headers,r.removed_headers));ui.horizontal(|ui|{ui.label("Filter field/key");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("record-diff.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});e::ScrollArea::vertical().show(ui,|ui|{let q=self.filter.to_lowercase();ui.heading("Common field changes");for f in r.common_fields.iter().filter(|f|f.header.to_lowercase().contains(&q)){ui.label(format!("{} • changed {} • blank→value {} • value→blank {} • nonblank changes {} • blank representation {}",f.header,f.changed,f.blank_to_value,f.value_to_blank,f.nonblank_changed,f.blank_repr_changed));}if let Some(v)=&r.rows{ui.heading("Changed record keys");for x in v.iter().filter(|x|x.key.to_lowercase().contains(&q)){ui.label(format!("{} • {} {:?}",x.key,x.kind,x.changed_fields));}}});ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "CsvRecordDiff",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                old: a.old,
                new: a.new,
                ak: a.old_key,
                bk: a.new_key,
                delimiter: a.delimiter,
                encoding: a.encoding,
                details: a.include_keys,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
