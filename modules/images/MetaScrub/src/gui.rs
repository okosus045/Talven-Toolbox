use eframe::egui;
use metascrub::*;
use std::{
    path::PathBuf,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
};
enum Event {
    Audit(Result<Audit, String>),
    Export(Result<Export, String>),
}
#[derive(Default)]
struct App {
    path: String,
    out: String,
    report_path: String,
    status: String,
    confirm: bool,
    item: Option<Arc<Audit>>,
    texture: Option<egui::TextureHandle>,
    worker: Option<(Arc<AtomicBool>, mpsc::Receiver<Event>)>,
}
impl Drop for App {
    fn drop(&mut self) {
        if let Some((c, _)) = &self.worker {
            c.store(true, Ordering::Relaxed)
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        if let Some((_, rx)) = &self.worker {
            if let Ok(r) = rx.try_recv() {
                match r {
                    Event::Audit(Ok(a)) => {
                        let img = image::imageops::thumbnail(&a.image, 480, 480);
                        self.texture = Some(ctx.load_texture(
                            "local-preview",
                            egui::ColorImage::from_rgba_unmultiplied(
                                [img.width() as usize, img.height() as usize],
                                img.as_raw(),
                            ),
                            egui::TextureOptions::LINEAR,
                        ));
                        self.item = Some(Arc::new(a));
                        self.status = "Audit complete. Review preview and warnings.".into()
                    }
                    Event::Audit(Err(e)) | Event::Export(Err(e)) => self.status = e,
                    Event::Export(Ok(x)) => {
                        self.status = format!(
                            "New PNG verified: {} bytes, {} chunks",
                            x.bytes, x.chunk_count
                        )
                    }
                }
                self.worker = None;
            }
        }
        egui::CentralPanel::default().show(ctx,|ui|{ui.heading("META / SCRUB");ui.label("Presence-only image audit · No metadata values · Native 0.2");ui.separator();ui.label("Local PNG, JPEG or WebP path");ui.horizontal(|ui|{ui.text_edit_singleline(&mut self.path);if ui.add_enabled(self.worker.is_none()&&!self.path.is_empty(),egui::Button::new("Inspect")).clicked(){let p=PathBuf::from(&self.path);let c=Arc::new(AtomicBool::new(false));let cc=c.clone();let(tx,rx)=mpsc::channel();std::thread::spawn(move||{let _=tx.send(Event::Audit(audit(&p,&cc)));});self.worker=Some((c,rx));self.item=None;self.texture=None;self.confirm=false;self.status="Reading selected image…".into();}});if let Some((c,_))=&self.worker{if ui.button("Cancel").clicked(){c.store(true,Ordering::Relaxed);}ctx.request_repaint_after(std::time::Duration::from_millis(80));}ui.label(&self.status);
 egui::ScrollArea::vertical().max_height(380.).show(ui,|ui|{ui.columns(2,|cols|{if let Some(t)=&self.texture{cols[0].image(t);}if let Some(a)=&self.item{let r=&a.report;cols[1].heading(format!("{} · {} × {}",r.format,r.decoded_pixels[0],r.decoded_pixels[1]));cols[1].label(format!("Metadata fields: {:?}\nText fields: {:?}\nEXIF fields: {:?}\nGPS presence: {:?}\nUnknown fields: {}",r.known_info_keys,r.known_text_keys,r.exif_keys,r.gps_present,r.other_info_key_count+r.other_text_key_count+r.other_exif_key_count));for w in &r.warnings{cols[1].label(w);}}});});
 ui.separator();ui.label("New PNG destination");ui.text_edit_singleline(&mut self.out);ui.checkbox(&mut self.confirm,"I reviewed preview and accept RGBA8 PNG conversion");if ui.add_enabled(self.worker.is_none()&&self.confirm&&self.item.is_some()&&!self.out.is_empty(),egui::Button::new("Export verified PNG")).clicked(){let a=self.item.as_ref().unwrap().clone();let p=PathBuf::from(&self.out);let c=Arc::new(AtomicBool::new(false));let cc=c.clone();let(tx,rx)=mpsc::channel();std::thread::spawn(move||{let _=tx.send(Event::Export(export(&a,&p,true,&cc)));});self.worker=Some((c,rx));self.confirm=false;self.status="Encoding and verifying…".into();}
 ui.label("Optional new presence report JSON");ui.text_edit_singleline(&mut self.report_path);if ui.add_enabled(self.item.is_some()&&!self.report_path.is_empty(),egui::Button::new("Save report")).clicked(){self.status=report(&self.item.as_ref().unwrap().report,&PathBuf::from(&self.report_path)).map(|_|"Report saved".into()).unwrap_or_else(|e|e);}
 });
    }
}
pub fn start() -> eframe::Result {
    eframe::run_native(
        "MetaScrub",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([900., 720.]),
            ..Default::default()
        },
        Box::new(|_| Ok(Box::new(App::default()))),
    )
}
