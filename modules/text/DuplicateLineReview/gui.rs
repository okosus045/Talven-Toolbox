use duplicatelinereview::*;
use eframe::egui;
use std::path::PathBuf;
#[derive(Default)]
struct App {
    path: String,
    trim: bool,
    fold: bool,
    out: String,
    report: String,
    confirm: bool,
    r: Option<Review>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("DUPLICATE / LINE REVIEW");
            ui.label("Position groups · no raw text in summary");
            ui.label("Selected local UTF-8 file");
            ui.text_edit_singleline(&mut self.path);
            ui.checkbox(&mut self.trim, "Ignore outer whitespace");
            ui.checkbox(&mut self.fold, "Unicode lowercase comparison");
            if ui.button("Review duplicate lines").clicked() {
                self.confirm = false;
                match inspect(
                    &PathBuf::from(&self.path),
                    &Options {
                        trim: self.trim,
                        ignore_case: self.fold,
                    },
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Unique-copy snapshot prepared".into()
                    }
                    Err(e) => {
                        self.r = None;
                        self.status = e
                    }
                }
            }
            ui.label(&self.status);
            if let Some(r) = &self.r {
                let s = &r.summary;
                ui.label(format!(
                    "{} lines · {} distinct · {} repeated · {} duplicate groups",
                    s.lines,
                    s.unique_lines,
                    s.repeated_lines,
                    s.groups.len()
                ));
                ui.label(s.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        for (i, g) in s.groups.iter().enumerate() {
                            ui.label(format!("Group {}: lines {:?}", i + 1, g.lines));
                        }
                    });
                ui.label("New unique-copy text path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm removal of later equivalent rows in a new copy.",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export unique copy"))
                    .clicked()
                {
                    self.status = export(&PathBuf::from(&self.out), r, true)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                    self.confirm = false;
                }
                ui.label("New metadata report");
                ui.text_edit_singleline(&mut self.report);
                if ui.button("Save JSON").clicked() {
                    self.status = save(&PathBuf::from(&self.report), s)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "DuplicateLineReview",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
