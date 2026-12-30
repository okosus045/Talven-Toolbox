use eframe::egui;
use lineendingroundtrip::*;
use std::path::PathBuf;
struct App {
    path: String,
    to: String,
    out: String,
    report: String,
    confirm: bool,
    r: Option<Plan>,
    status: String,
}
impl Default for App {
    fn default() -> Self {
        Self {
            path: String::new(),
            to: "lf".into(),
            out: String::new(),
            report: String::new(),
            confirm: false,
            r: None,
            status: String::new(),
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("LINE ENDING / ROUND TRIP");
            ui.label("Byte split/reassembly proof · normalized payload verification");
            ui.label("Selected local UTF-8 text, no NUL");
            ui.text_edit_singleline(&mut self.path);
            egui::ComboBox::from_id_salt("target")
                .selected_text(&self.to)
                .show_ui(ui, |ui| {
                    for s in ["lf", "crlf"] {
                        ui.selectable_value(&mut self.to, s.into(), s);
                    }
                });
            if ui.button("Verify round trip").clicked() {
                self.confirm = false;
                match Mode::parse(&self.to).and_then(|m| plan(&PathBuf::from(&self.path), m)) {
                    Ok(r) => {
                        self.r = Some(r);
                        self.status = "Verified normalization snapshot".into()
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
                    "{} → {} bytes · {} lines · original LF {} / CRLF {} / CR {}",
                    s.input_bytes,
                    s.output_bytes,
                    s.lines,
                    s.original_lf,
                    s.original_crlf,
                    s.original_cr
                ));
                ui.label(format!(
                    "Original round trip: {} · payload equality: {} · target endings: {}",
                    s.original_split_roundtrip,
                    s.normalized_payloads_equal,
                    s.normalized_endings_valid
                ));
                ui.label(s.notice);
                ui.label("New normalized path");
                ui.text_edit_singleline(&mut self.out);
                ui.checkbox(
                    &mut self.confirm,
                    "I confirm this verified normalization snapshot.",
                );
                if ui
                    .add_enabled(self.confirm, egui::Button::new("Export new copy"))
                    .clicked()
                {
                    self.status = export(&PathBuf::from(&self.out), r, true)
                        .map(|_| "Saved".into())
                        .unwrap_or_else(|e| e);
                    self.confirm = false;
                }
                ui.label("New verification report");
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
        "LineEndingRoundTrip",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([850., 640.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
