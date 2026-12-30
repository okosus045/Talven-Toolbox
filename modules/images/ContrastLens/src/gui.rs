use contrastlens::{self as core, Color, THRESHOLDS};
use eframe::egui::{self, Color32};
struct App {
    fg: String,
    bg: String,
    sample: String,
    adjust: String,
    target: usize,
    pal_target: usize,
    pal: String,
    tab: bool,
}
impl App {
    fn new() -> Self {
        Self {
            fg: "#777777".into(),
            bg: "#FFFFFF".into(),
            sample: "Make your interface readable".into(),
            adjust: "foreground".into(),
            target: 0,
            pal_target: 0,
            pal: "#FFFFFF #161F2E #777777 #83D1ED #BA4A48".into(),
            tab: false,
        }
    }
}
fn ec(c: Color) -> Color32 {
    Color32::from_rgb(c.0, c.1, c.2)
}
fn combo(ui: &mut egui::Ui, id: &str, v: &mut usize) {
    egui::ComboBox::from_id_salt(id)
        .selected_text(THRESHOLDS[*v].0)
        .show_ui(ui, |ui| {
            for (i, (n, t)) in THRESHOLDS.into_iter().enumerate() {
                ui.selectable_value(v, i, format!("{n} ({t}:1)"));
            }
        });
}
fn field(ui: &mut egui::Ui, label: &str, v: &mut String) {
    ui.label(label);
    ui.add(egui::TextEdit::singleline(v).desired_width(85.));
    if let Ok(c) = core::parse(v) {
        let mut x = [c.0, c.1, c.2];
        if ui.color_edit_button_srgb(&mut x).changed() {
            *v = Color(x[0], x[1], x[2]).hex()
        }
    }
}
impl App {
    fn draw(&mut self, ctx: &egui::Context) {
        egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("ContrastLens");ui.weak("WCAG opaque sRGB text contrast • native 0.2");ui.horizontal(|ui|{ui.selectable_value(&mut self.tab,false,"Color pair");ui.selectable_value(&mut self.tab,true,"Palette matrix");});ui.separator();
 if !self.tab{ui.horizontal(|ui|{field(ui,"Foreground",&mut self.fg);field(ui,"Background",&mut self.bg);if ui.button("Swap").clicked(){std::mem::swap(&mut self.fg,&mut self.bg);}});ui.horizontal(|ui|{ui.label("Preview text");ui.text_edit_singleline(&mut self.sample);});
 match(core::parse(&self.fg),core::parse(&self.bg)){(Ok(f),Ok(b))=>{
 egui::Frame::new().fill(ec(b)).inner_margin(16).show(ui,|ui|{ui.set_min_width(ui.available_width());ui.label(egui::RichText::new(&self.sample).color(ec(f)).size(24.));ui.label(egui::RichText::new("Example body text · 12 pt").color(ec(f)).size(12.));});let r=core::ratio(f,b);
 ui.horizontal(|ui|{ui.heading(format!("{r:.3}:1"));if ui.button("Copy ratio").clicked(){ctx.copy_text(format!("{r:.3}:1"));}});
 ui.horizontal_wrapped(|ui|for(n,t)in THRESHOLDS{ui.group(|ui|{ui.label(format!("{n} · {t}:1"));ui.colored_label(if r>=t{Color32::LIGHT_GREEN}else{Color32::LIGHT_RED},if r>=t{"PASS"}else{"FAIL"});});});
 ui.separator();ui.horizontal(|ui|{ui.strong("Suggested colors");combo(ui,"target",&mut self.target);ui.selectable_value(&mut self.adjust,"foreground".into(),"Adjust foreground");ui.selectable_value(&mut self.adjust,"background".into(),"Adjust background");});
 let s=core::suggest(f,b,THRESHOLDS[self.target].1,&self.adjust).unwrap();if !s.attainable{ui.label(format!("Target unavailable; best {} ({:.3}:1)",s.best.hex(),s.best_ratio));}
 for a in s.alternatives{ui.horizontal(|ui|{ui.colored_label(ec(a.color),a.color.hex());ui.label(format!("{} · {:.3}:1 · {}",a.direction,a.ratio,if a.hue_preserved{"approx. hue retained"}else{"hue not retained"}));if ui.button("Apply").clicked(){if self.adjust=="foreground"{self.fg=a.color.hex()}else{self.bg=a.color.hex()}}if ui.button("Copy").clicked(){ctx.copy_text(a.color.hex())}});}
 },_=>{ui.colored_label(Color32::LIGHT_RED,"Enter two valid opaque HEX colors.");}}
 }else{
 ui.label("Palette HEX colors, separated by whitespace / comma / semicolon");ui.text_edit_multiline(&mut self.pal);combo(ui,"palette_target",&mut self.pal_target);match core::palette(&self.pal){Ok(colors)=>{let threshold=THRESHOLDS[self.pal_target].1;let mut selected=None;egui::ScrollArea::both().show(ui,|ui|{egui::Grid::new("palette_grid").show(ui,|ui|{ui.label("FG/BG");for c in&colors{ui.label(c.hex());}ui.end_row();for a in&colors{ui.label(a.hex());for b in&colors{let r=core::ratio(*a,*b);let t=egui::RichText::new(format!("{r:.2} {}",if r>=threshold{"OK"}else{"NO"})).color(ec(*a));if ui.add(egui::Button::new(t).fill(ec(*b))).clicked(){selected=Some((*a,*b));}}ui.end_row();}});});if let Some((a,b))=selected{self.fg=a.hex();self.bg=b.hex();self.tab=false}},Err(e)=>{ui.colored_label(Color32::LIGHT_RED,e);}}
 }
 ui.weak("Threshold decisions use unrounded ratios. Opaque pairs only, not a full WCAG assessment.");
 });
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.draw(ctx)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn headless() {
        let mut a = App::new();
        let c = egui::Context::default();
        assert!(!c
            .run(egui::RawInput::default(), |ctx| a.draw(ctx))
            .shapes
            .is_empty());
        a.tab = true;
        assert!(!c
            .run(egui::RawInput::default(), |ctx| a.draw(ctx))
            .shapes
            .is_empty());
    }
}
pub fn launch() -> eframe::Result {
    eframe::run_native(
        "ContrastLens",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1000., 730.])
                .with_min_inner_size([760., 660.]),
            ..Default::default()
        },
        Box::new(|cc| {
            cc.egui_ctx.set_visuals(egui::Visuals::dark());
            Ok(Box::new(App::new()))
        }),
    )
}
