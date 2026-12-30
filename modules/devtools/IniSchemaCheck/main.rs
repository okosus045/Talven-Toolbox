use clap::Parser;
use inischemacheck::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    ini: Option<PathBuf>,
    #[arg(long)]
    schema: Option<PathBuf>,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    json: bool,
    #[arg(long)]
    gui: bool,
}
fn main() {
    match run() {
        Ok(true) => {}
        Ok(false) => std::process::exit(2),
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(1)
        }
    }
}
fn run() -> Result<bool> {
    let a = Args::parse();
    if a.gui || a.ini.is_none() {
        #[cfg(feature = "gui")]
        {
            gui(a)?;
            return Ok(true);
        }
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let r = check(
        &read(&a.ini.unwrap())?,
        &parse_schema(&read(&a.schema.ok_or("--schema required")?)?)?,
    )?;
    if let Some(p) = a.output {
        save(&r, &p)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!(
            "valid={} sections={} keys={} issues={}",
            r.valid,
            r.sections,
            r.keys,
            r.issues.len()
        );
        for i in &r.issues {
            println!("{:?} [{}] {}: {}", i.line, i.section, i.key, i.code)
        }
    }
    Ok(r.valid)
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        ini: Option<PathBuf>,
        schema: Option<PathBuf>,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("IniSchemaCheck");ui.small("Strict local validation • no configuration values in report");ui.separator();for(label,p)in[("Select INI",&mut self.ini),("Select JSON schema",&mut self.schema)]{ui.horizontal(|ui|{if ui.button(label).clicked(){if let Some(x)=rfd::FileDialog::new().pick_file(){*p=Some(x);self.r=None}}ui.label(p.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());});}if ui.button("Validate configuration").clicked(){self.r=None;match (||check(&read(self.ini.as_ref().ok_or("Select INI")?)?,&parse_schema(&read(self.schema.as_ref().ok_or("Select schema")?)?)?))(){Ok(r)=>{self.msg=format!("{} • {} keys, {} issues",if r.valid{"Valid"}else{"Invalid"},r.keys,r.issues.len());self.r=Some(r)},Err(e)=>self.msg=e.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.horizontal(|ui|{ui.label("Filter issues");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("validation.json").save_file(){self.msg=save(r,&p).map(|_|"Saved new report".into()).unwrap_or_else(|e|e.to_string());}}});e::ScrollArea::vertical().show(ui,|ui|{let q=self.filter.to_lowercase();for i in r.issues.iter().filter(|i|format!("{} {} {}",i.section,i.key,i.code).to_lowercase().contains(&q)){ui.horizontal(|ui|{ui.label(i.line.map(|n|n.to_string()).unwrap_or_else(||"—".into()));ui.label(format!("[{}] {}",i.section,i.key));ui.colored_label(e::Color32::LIGHT_RED,i.code);});}});}ui.separator();ui.small("Use strict key=value syntax; no interpolation, includes, or inline comment stripping.");});
        }
    }
    eframe::run_native(
        "IniSchemaCheck",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                ini: a.ini,
                schema: a.schema,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
