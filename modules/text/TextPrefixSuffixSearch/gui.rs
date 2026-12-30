use eframe::egui;
use std::path::PathBuf;
use textprefixsuffixsearch::*;
#[derive(Default)]
struct App {
    path: String,
    prefix: String,
    suffix: String,
    trim: bool,
    fold: bool,
    preview: bool,
    out: String,
    r: Option<Review>,
    status: String,
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("TEXT / PREFIX SUFFIX SEARCH");
            ui.label("Literal beginning/end match · preview explicit");
            ui.label("Selected local UTF-8 text");
            ui.text_edit_singleline(&mut self.path);
            ui.label("Prefix (optional)");
            ui.text_edit_singleline(&mut self.prefix);
            ui.label("Suffix (optional)");
            ui.text_edit_singleline(&mut self.suffix);
            ui.checkbox(&mut self.trim, "Trim whitespace");
            ui.checkbox(&mut self.fold, "Unicode lowercase");
            ui.checkbox(
                &mut self.preview,
                "Reveal up to 100 matched lines (may contain private data)",
            );
            if ui.button("Search").clicked() {
                match search(
                    &PathBuf::from(&self.path),
                    &Options {
                        prefix: (!self.prefix.is_empty()).then(|| self.prefix.clone()),
                        suffix: (!self.suffix.is_empty()).then(|| self.suffix.clone()),
                        trim: self.trim,
                        ignore_case: self.fold,
                        preview: self.preview,
                    },
                ) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Counts prepared".into()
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
                    "{} lines · {} prefix · {} suffix · {} combined matches",
                    s.lines, s.prefix_matches, s.suffix_matches, s.matches
                ));
                ui.label(s.notice);
                egui::ScrollArea::vertical()
                    .max_height(280.)
                    .show(ui, |ui| {
                        if r.preview.is_empty() {
                            ui.label(format!("Matched line positions: {:?}", s.positions));
                        } else {
                            for p in &r.preview {
                                ui.label(format!(
                                    "Line {}: {}{}",
                                    p.line,
                                    p.text,
                                    if p.truncated { "…" } else { "" }
                                ));
                            }
                        }
                    });
                ui.label("New metadata-only report");
                ui.text_edit_singleline(&mut self.out);
                if ui.button("Save JSON").clicked() {
                    self.status = save(&PathBuf::from(&self.out), s)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                }
            }
        });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "TextPrefixSuffixSearch",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
