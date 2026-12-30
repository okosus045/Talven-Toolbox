use csvnumericstabilitycheck::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    cols: String,
    trim: bool,
    range: bool,
    out: String,
    r: Option<Report>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("CSV / NUMERIC STABILITY CHECK");ui.label("Binary64 parseability · range/precision signals · no raw cells");ui.label("Selected local CSV with header");ui.text_edit_singleline(&mut self.path);ui.label("Column indices, comma separated");ui.text_edit_singleline(&mut self.cols);ui.checkbox(&mut self.trim,"Trim whitespace");ui.checkbox(&mut self.range,"Reveal approximate finite min/max");if ui.button("Audit numeric columns").clicked(){let c=self.cols.split(',').map(|s|s.trim().parse::<usize>().map_err(|_|"Invalid column index".to_owned())).collect::<Result<Vec<_>,_>>();match c.and_then(|columns|inspect(&PathBuf::from(&self.path),&Options{columns,trim:self.trim,include_range:self.range})){Ok(r)=>{self.r=Some(r);self.status="Numeric evidence ready".into()},Err(e)=>{self.r=None;self.status=e}}}ui.label(&self.status);if let Some(r)=&self.r{ui.label(format!("{} rows",r.rows));ui.label(r.notice);egui::ScrollArea::vertical().max_height(280.).show(ui,|ui|for c in &r.columns{ui.group(|ui|{ui.heading(format!("Column {}",c.index));ui.label(format!("Finite {} · invalid {} · empty {} · overflow {} · underflow {}",c.finite,c.invalid,c.empty,c.overflow,c.underflow_zero));ui.label(format!("Plain {} · scientific {} · mixed {} · outside safe int {} · >15 digits {}",c.plain,c.scientific,c.mixed_notation,c.lexical_integer_outside_safe,c.significant_digits_over_15));ui.label(format!("Approx range {:?} to {:?}",c.finite_min,c.finite_max));});});ui.label("New report path");ui.text_edit_singleline(&mut self.out);if ui.button("Save JSON").clicked(){self.status=save(&PathBuf::from(&self.out),r).map(|_|"Saved".into()).unwrap_or_else(|e|e);}}});
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "CsvNumericStabilityCheck",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
