use clap::Parser;
use licensenoticeassembler::*;
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about)]
struct Args {
    #[arg(long)]
    snippet: Vec<String>,
    #[arg(long, default_value = "Third-party notices")]
    title: String,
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
    let snippets = a
        .snippet
        .iter()
        .map(|s| parse_spec(s))
        .collect::<Result<Vec<_>>>()?;
    if a.gui || snippets.is_empty() {
        #[cfg(feature = "gui")]
        return gui(a, snippets);
        #[cfg(not(feature = "gui"))]
        return Err("GUI feature not built".into());
    }
    let text = assemble(&snippets, &a.title)?;
    let p = a.output.ok_or("--output required")?;
    export(&text, &p)?;
    println!("New notice assembled from {} supplied snippets ({} bytes). Review obligations independently.",snippets.len(),text.len());
    Ok(())
}
#[cfg(feature = "gui")]
fn gui(a: Args, snippets: Vec<Snippet>) -> Result<()> {
    use eframe::egui as e;
    struct App {
        items: Vec<Snippet>,
        title: String,
        preview: Option<String>,
        message: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &e::Context, _: &mut eframe::Frame) {
            e::SidePanel::left("input").default_width(430.).show(ctx,|ui|{ui.heading("LicenseNoticeAssembler");ui.small("Only your selected local snippets");ui.horizontal(|ui|{ui.label("Notice title");if ui.text_edit_singleline(&mut self.title).changed(){self.preview=None}});if ui.button("Add supplied license text").clicked(){if let Some(paths)=rfd::FileDialog::new().pick_files(){for p in paths.into_iter().take(100usize.saturating_sub(self.items.len())){let name=p.file_name().unwrap_or_default().to_string_lossy().into_owned();self.items.push(Snippet{label:name,path:p});}self.preview=None}}let mut action=None;e::ScrollArea::vertical().max_height(380.).show(ui,|ui|{for(i,s)in self.items.iter_mut().enumerate(){ui.group(|ui|{ui.small(s.path.file_name().unwrap_or_default().to_string_lossy());if ui.text_edit_singleline(&mut s.label).changed(){self.preview=None}ui.horizontal(|ui|{if ui.small_button("Up").clicked(){action=Some((i,1))}if ui.small_button("Down").clicked(){action=Some((i,2))}if ui.small_button("Remove").clicked(){action=Some((i,3))}});});}});if let Some((i,d))=action{if d==1&&i>0{self.items.swap(i,i-1)}else if d==2&&i+1<self.items.len(){self.items.swap(i,i+1)}else if d==3{self.items.remove(i);}self.preview=None}if ui.button("Assemble preview").clicked(){self.preview=None;match assemble(&self.items,&self.title){Ok(s)=>{self.message=format!("{} snippets, {} bytes",self.items.len(),s.len());self.preview=Some(s)},Err(e)=>self.message=e.to_string()}}if let Some(s)=&self.preview{if ui.button("Save NEW notice").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("THIRD-PARTY-NOTICES.txt").save_file(){self.message=export(s,&p).map(|_|"Saved new notice".into()).unwrap_or_else(|e|e.to_string());}}}ui.label(&self.message);ui.small("No legal conclusions, no license discovery; verify all required notices yourself.");});
            e::CentralPanel::default().show(ctx,|ui|{ui.heading("Notice preview");if let Some(s)=&self.preview{let mut visible:String=s.chars().take(50000).collect();e::ScrollArea::vertical().show(ui,|ui|{ui.add(e::TextEdit::multiline(&mut visible).desired_width(f32::INFINITY).desired_rows(25).interactive(false));});if s.chars().count()>50000{ui.small("Preview limited to first 50,000 characters; export includes complete text.");}}else{ui.label("Add selected snippets and assemble.");}});
        }
    }
    eframe::run_native(
        "LicenseNoticeAssembler",
        Default::default(),
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(e::Visuals::dark());
            Ok(Box::new(App {
                items: snippets,
                title: a.title,
                preview: None,
                message: String::new(),
            }))
        }),
    )
    .map_err(|e| e.to_string().into())
}
