use eframe::egui;
use reportmergedesk::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    paths: String,
    names: bool,
    omit: bool,
    confirm: bool,
    out: String,
    r: Option<Plan>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("REPORT / MERGE DESK");ui.label("Top-level JSON merge · explicit conflict policy · no overwrite");ui.label("Selected local JSON object paths, one per line (2–16)");ui.text_edit_multiline(&mut self.paths);ui.checkbox(&mut self.names,"Reveal conflicting key names");if ui.button("Review merge").clicked(){self.confirm=false;match plan(&self.paths.lines().filter(|s|!s.trim().is_empty()).map(PathBuf::from).collect::<Vec<_>>(),self.names){Ok(r)=>{self.r=Some(r);self.status="Merge snapshot prepared".into()},Err(e)=>{self.r=None;self.status=e}}}ui.label(&self.status);if let Some(r)=&self.r{let s=&r.summary;ui.label(format!("{} reports · {} unique keys · {} identical duplicates · {} conflicts · {} output keys",s.reports,s.unique_keys,s.identical_duplicates,s.conflicts.len(),s.output_keys));ui.label(s.notice);egui::ScrollArea::vertical().max_height(280.).show(ui,|ui|for(i,c)in s.conflicts.iter().enumerate(){ui.label(format!("Conflict {} · {} · source rows {:?}",i+1,c.key.as_deref().unwrap_or("(hidden)"),c.sources));});ui.label("New merged JSON path");ui.text_edit_singleline(&mut self.out);ui.checkbox(&mut self.omit,"Omit every conflicting key (otherwise refuse export)");ui.checkbox(&mut self.confirm,"I confirm this local merge; values may be private.");if ui.add_enabled(self.confirm,egui::Button::new("Export new merged report")).clicked(){self.status=export(&PathBuf::from(&self.out),r,true,self.omit).map(|_|"Saved".into()).unwrap_or_else(|e|e);self.confirm=false;}}});
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "ReportMergeDesk",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
