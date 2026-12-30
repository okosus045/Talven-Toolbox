use clap::Parser;
use labelsheet::*;
use std::{io::Read, path::PathBuf};
#[derive(Parser)]
#[command(version, about = "Preview printable local label sheets")]
struct Cli {
    #[arg(long)]
    gui: bool,
    #[arg(long, default_value = "A4")]
    paper: String,
    #[arg(long, default_value_t = 8)]
    rows: usize,
    #[arg(long, default_value_t = 3)]
    columns: usize,
    #[arg(long, default_value_t = 10.)]
    margin_mm: f64,
    #[arg(long, default_value_t = 2.)]
    gap_mm: f64,
    #[arg(long, default_value_t = 2.)]
    padding_mm: f64,
    #[arg(long, default_value_t = 12.)]
    font_pt: f64,
    #[arg(long, default_value_t = 300)]
    dpi: u32,
    #[arg(long)]
    label: Vec<String>,
    #[arg(long)]
    stdin: bool,
    #[arg(long)]
    output: Option<PathBuf>,
    #[arg(long)]
    allow_overflow: bool,
}
fn split_lines(s: &str) -> Vec<String> {
    let s = s.replace("\r\n", "\n").replace(
        [
            '\r', '\u{b}', '\u{c}', '\u{1c}', '\u{1d}', '\u{1e}', '\u{85}', '\u{2028}', '\u{2029}',
        ],
        "\n",
    );
    s.split_terminator('\n').map(str::to_owned).collect()
}
fn run(a: Cli) -> Result<()> {
    if a.gui {
        #[cfg(feature = "gui")]
        {
            return ui::run();
        }
        #[cfg(not(feature = "gui"))]
        {
            return Err("GUI feature not built".into());
        }
    }
    let layout = Layout {
        paper: a.paper,
        rows: a.rows,
        columns: a.columns,
        margin_mm: a.margin_mm,
        gap_mm: a.gap_mm,
        padding_mm: a.padding_mm,
        font_pt: a.font_pt,
        dpi: a.dpi,
    };
    let mut labels = a.label;
    if a.stdin {
        let bound = MAX_LABELS * (MAX_CHARS * 4 + 2);
        let mut bytes = vec![];
        std::io::stdin()
            .take(bound as u64 + 1)
            .read_to_end(&mut bytes)
            .map_err(|_| "Cannot read stdin")?;
        if bytes.len() > bound {
            return Err("Input too large".into());
        }
        let text = std::str::from_utf8(bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(&bytes))
            .map_err(|_| "Use UTF-8 input")?;
        labels.extend(split_lines(text));
    }
    let r = assess(&layout, &labels)?;
    if let Some(path) = a.output {
        let ext = path
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        let data = match ext.as_str() {
            "svg" => svg(&layout, &labels, a.allow_overflow)?,
            "png" => png(&layout, &labels, a.allow_overflow)?,
            _ => return Err("Output must be .svg or .png".into()),
        };
        save_new(&path, &data)?;
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
    );
    Ok(())
}
fn main() {
    if let Err(e) = run(Cli::parse()) {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    #[derive(Default)]
    struct App {
        layout: Layout,
        text: String,
        preview: Option<(Layout, Vec<String>, Report)>,
        allow: bool,
        status: String,
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("LabelSheet");
                ui.label("Printable A4 / Letter • Exact millimetre geometry • Local preview");
                ui.separator();
                ui.columns(2, |cols| {
                    let u = &mut cols[0];
                    u.label("One label per line");
                    let mut changed = u
                        .add(
                            egui::TextEdit::multiline(&mut self.text)
                                .desired_rows(10)
                                .desired_width(f32::INFINITY),
                        )
                        .changed();
                    egui::ComboBox::from_label("Paper")
                        .selected_text(&self.layout.paper)
                        .show_ui(u, |ui| {
                            for n in ["A4", "Letter"] {
                                changed |= ui
                                    .selectable_value(&mut self.layout.paper, n.into(), n)
                                    .changed();
                            }
                        });
                    u.horizontal(|ui| {
                        ui.label("Rows");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.layout.rows).range(1..=100))
                            .changed();
                        ui.label("Columns");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.layout.columns).range(1..=100))
                            .changed();
                    });
                    for (label, v) in [
                        ("Margin mm", &mut self.layout.margin_mm),
                        ("Gap mm", &mut self.layout.gap_mm),
                        ("Padding mm", &mut self.layout.padding_mm),
                        ("Font pt", &mut self.layout.font_pt),
                    ] {
                        u.horizontal(|ui| {
                            ui.label(label);
                            changed |= ui.add(egui::DragValue::new(v).speed(0.1)).changed();
                        });
                    }
                    u.horizontal(|ui| {
                        ui.label("PNG DPI");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.layout.dpi).range(72..=300))
                            .changed();
                    });
                    if changed {
                        self.preview = None;
                        self.allow = false;
                    }
                    if u.button("Preview sheet").clicked() {
                        let labels = split_lines(&self.text);
                        match assess(&self.layout, &labels) {
                            Ok(r) => {
                                self.preview = Some((self.layout.clone(), labels, r));
                                self.status = "Review geometry and possible text overflow.".into();
                            }
                            Err(e) => {
                                self.preview = None;
                                self.status = e
                            }
                        }
                    }
                    u.checkbox(
                        &mut self.allow,
                        "Explicitly allow clipping if text overflows",
                    );
                    if let Some((l, labels, r)) = &self.preview {
                        u.label(format!(
                            "{} / {} labels • {} possible overflow • {} extra",
                            r.label_count,
                            r.capacity,
                            r.overflow_labels.len(),
                            r.extra_labels
                        ));
                        u.label(format!(
                            "Cell {:.2} × {:.2} mm",
                            r.cell_width_mm, r.cell_height_mm
                        ));
                        u.horizontal(|ui| {
                            for (ext, name) in [("svg", "Save SVG…"), ("png", "Save PNG…")] {
                                if ui
                                    .add_enabled(
                                        r.extra_labels == 0
                                            && (r.overflow_labels.is_empty() || self.allow),
                                        egui::Button::new(name),
                                    )
                                    .clicked()
                                {
                                    if let Some(p) = rfd::FileDialog::new()
                                        .set_file_name(format!("labels.{ext}"))
                                        .add_filter(ext, &[ext])
                                        .save_file()
                                    {
                                        let content = if ext == "svg" {
                                            svg(l, labels, self.allow)
                                        } else {
                                            png(l, labels, self.allow)
                                        };
                                        self.status = content
                                            .and_then(|v| save_new(&p, &v))
                                            .map(|_| {
                                                "New sheet saved. Print actual size / 100%.".into()
                                            })
                                            .unwrap_or_else(|e| e);
                                    }
                                }
                            }
                        });
                    }
                    let u = &mut cols[1];
                    u.label("SHEET PREVIEW");
                    if let Some((l, labels, r)) = &self.preview {
                        let (w, h, _, _) = l.geometry().unwrap();
                        let max_w = u.available_width().max(80.);
                        let max_h = (u.available_height() - 32.).max(200.);
                        let scale = (max_w / w as f32).min(max_h / h as f32);
                        let (rect, _) = u.allocate_exact_size(
                            egui::vec2(w as f32 * scale, h as f32 * scale),
                            egui::Sense::hover(),
                        );
                        let painter = u.painter();
                        painter.rect_filled(rect, 0., egui::Color32::WHITE);
                        let labels = validate_labels(labels).unwrap_or_default();
                        for i in 0..l.rows * l.columns {
                            let (x, y, cw, ch) = l.cell(i).unwrap();
                            let cell = egui::Rect::from_min_size(
                                rect.min + egui::vec2(x as f32 * scale, y as f32 * scale),
                                egui::vec2(cw as f32 * scale, ch as f32 * scale),
                            );
                            let overflow = r.overflow_labels.contains(&(i + 1));
                            painter.rect_stroke(
                                cell,
                                0.,
                                egui::Stroke::new(
                                    1_f32,
                                    if overflow {
                                        egui::Color32::from_rgb(240, 130, 30)
                                    } else {
                                        egui::Color32::GRAY
                                    },
                                ),
                                egui::StrokeKind::Inside,
                            );
                            if let Some(s) = labels.get(i) {
                                let clip = cell.shrink(l.padding_mm as f32 * scale);
                                painter.with_clip_rect(clip).text(
                                    cell.center(),
                                    egui::Align2::CENTER_CENTER,
                                    s,
                                    egui::FontId::proportional(
                                        (l.font_pt as f32 * 25.4 / 72. * scale).max(1.),
                                    ),
                                    egui::Color32::BLACK,
                                );
                            }
                        }
                    } else {
                        u.label("Configure layout and click Preview.");
                    }
                });
                ui.separator();
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "LabelSheet",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([1040., 740.]),
                ..Default::default()
            },
            Box::new(|cc| {
                cc.egui_ctx.set_visuals(egui::Visuals::dark());
                Ok(Box::<App>::default())
            }),
        )
        .map_err(|e| e.to_string())
    }
}
