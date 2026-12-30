use eframe::egui;
use jsonstringlengthprofile::*;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    bytes: bool,
    paths: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("JSON / STRING LENGTH PROFILE");ui.label("Nested string values · lengths only");ui.label("Selected local JSON");ui.text_edit_singleline(&mut self.path);ui.checkbox(&mut self.bytes,"UTF-8 byte lengths (otherwise scalar counts)");ui.checkbox(&mut self.paths,"Reveal structural pointers of longest strings");if ui.button("Profile strings").clicked(){match inspect(&PathBuf::from(&self.path),self.bytes,self.paths){Ok(r)=>{self.r=Some(r);self.status="Distribution ready".into()},Err(e)=>{self.r=None;self.status=e}}}ui.label(&self.status);if let Some(r)=&self.r{ui.label(format!("{} nodes · {} strings · {} empty · min {:?} max {:?} P50 {:?} P95 {:?} P99 {:?}",r.nodes,r.strings,r.empty,r.min,r.max,r.p50,r.p95,r.p99));ui.label(r.notice);egui::ScrollArea::vertical().max_height(280.).show(ui,|ui|{for(i,v)in r.histogram.iter().enumerate(){ui.horizontal(|ui|{ui.label(r.labels[i]);ui.add(egui::ProgressBar::new(*v as f32/r.strings.max(1)as f32).text(v.to_string()));});}for p in &r.longest{ui.label(format!("String #{} · {} · {:?}",p.string_index,p.length,p.pointer));}});ui.label("New report path");ui.text_edit_singleline(&mut self.out);if ui.button("Save JSON").clicked(){self.status=save(&PathBuf::from(&self.out),r).map(|_|"Saved".into()).unwrap_or_else(|e|e);}}});
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "JsonStringLengthProfile",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
