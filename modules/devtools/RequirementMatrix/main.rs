use clap::Parser;
use requirementmatrix::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    file: Option<PathBuf>,
    #[arg(long, default_value = "requirement")]
    requirement: String,
    #[arg(long, default_value = "test")]
    test: String,
    #[arg(long, default_value = "status")]
    status: String,
    #[arg(long, default_value = "auto")]
    delimiter: String,
    #[arg(long, default_value = "auto")]
    encoding: String,
    #[arg(long)]
    include_details: bool,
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
    if a.gui || a.file.is_none() {
        #[cfg(feature = "gui")]
        return gui(a);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let t = table::load(&a.file.unwrap(), &a.delimiter, &a.encoding)?;
    let r = analyze(&t, &a.requirement, &a.test, &a.status, a.include_details)?;
    if let Some(p) = a.output {
        common::write_new(&p, &serde_json::to_vec_pretty(&r)?)?
    }
    if a.json {
        println!("{}", serde_json::to_string_pretty(&r)?)
    } else {
        println!("Requirements {} • mappings {} • unmapped {} • all recorded tests pass {} • incomplete {}",r.requirements,r.distinct_mappings,r.unmapped_requirements,r.fully_passed_requirements,r.incomplete_requirements);
        println!("{}", r.note);
    }
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args) -> Result<()> {
    use eframe::egui as e;
    struct App {
        path: Option<PathBuf>,
        delimiter: String,
        encoding: String,
        req: String,
        test: String,
        status: String,
        detail: bool,
        r: Option<Report>,
        msg: String,
        filter: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("RequirementMatrix");ui.small("Trace recorded requirements to tests • local CSV");ui.separator();if ui.button("Select CSV/TSV").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){self.path=Some(p);self.r=None}}ui.label(self.path.as_ref().and_then(|p|p.file_name()).map(|s|s.to_string_lossy()).unwrap_or_default());let old=(self.req.clone(),self.test.clone(),self.status.clone(),self.delimiter.clone(),self.encoding.clone(),self.detail);for(label,s)in[("Requirement header",&mut self.req),("Test header",&mut self.test),("Status header",&mut self.status)]{ui.horizontal(|ui|{ui.label(label);ui.text_edit_singleline(s);});}ui.horizontal(|ui|{e::ComboBox::from_label("Delimiter").selected_text(&self.delimiter).show_ui(ui,|ui|{for n in["auto","comma","tab","semicolon","pipe"]{ui.selectable_value(&mut self.delimiter,n.into(),n);}});e::ComboBox::from_label("Encoding").selected_text(&self.encoding).show_ui(ui,|ui|{for n in table::ENCODINGS{ui.selectable_value(&mut self.encoding,n.into(),n);}});});ui.checkbox(&mut self.detail,"Include requirement identifiers in details/export");if old!=(self.req.clone(),self.test.clone(),self.status.clone(),self.delimiter.clone(),self.encoding.clone(),self.detail){self.r=None}if ui.button("Analyze matrix").clicked(){self.r=None;match (||{let t=table::load(self.path.as_ref().ok_or("Select table")?,&self.delimiter,&self.encoding)?;analyze(&t,&self.req,&self.test,&self.status,self.detail)})(){Ok(r)=>{self.msg=format!("{} requirements • {} mappings",r.requirements,r.distinct_mappings);self.r=Some(r)},Err(err)=>self.msg=err.to_string()}}ui.label(&self.msg);if let Some(r)=&self.r{ui.label(format!("Unmapped {} • recorded tests all pass {} • incomplete {}",r.unmapped_requirements,r.fully_passed_requirements,r.incomplete_requirements));ui.label(format!("Duplicate mapping rows {} • conflicts {} • unknown status {} • missing requirement rows {} • missing test rows {}",r.duplicate_mapping_rows,r.conflicting_mappings,r.unknown_status_rows,r.missing_requirement_rows,r.missing_test_rows));ui.horizontal(|ui|{ui.label("Filter requirement");ui.text_edit_singleline(&mut self.filter);if ui.button("Export JSON report").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("matrix.json").save_file(){self.msg=serde_json::to_vec_pretty(r).map_err(|e|e.into()).and_then(|b|common::write_new(&p,&b)).map(|_|"Saved new report".into()).unwrap_or_else(|e:Box<dyn std::error::Error+Send+Sync>|e.to_string());}}});if let Some(v)=&r.details{e::ScrollArea::vertical().show(ui,|ui|{for x in v.iter().filter(|x|x.id.to_lowercase().contains(&self.filter.to_lowercase())){ui.label(format!("{} • {} tests • pass {} fail {} pending {} blocked {} uncertain {} • {}",x.id,x.distinct_tests,x.passed,x.failed,x.pending,x.blocked,x.conflicting_or_unknown,x.state));}});}ui.small(r.note);} });
        }
    }
    eframe::run_native(
        "RequirementMatrix",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                path: a.file,
                delimiter: a.delimiter,
                encoding: a.encoding,
                req: a.requirement,
                test: a.test,
                status: a.status,
                detail: a.include_details,
                r: None,
                msg: String::new(),
                filter: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
