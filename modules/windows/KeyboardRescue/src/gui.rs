use eframe::egui;use keyboardrescue::*;
#[derive(Default)]struct App{input:String,result:Option<Preview>,hint:bool,status:String}
impl App{fn calculate(&mut self){match preview(&self.input,self.hint){Ok(r)=>{self.result=Some(r);self.status="Review both directions. Nothing is typed automatically.".into()},Err(e)=>{self.result=None;self.status=e}}}}
impl eframe::App for App{
 fn update(&mut self,ctx:&egui::Context,_:&mut eframe::Frame){
 egui::CentralPanel::default().show(ctx,|ui|{
 ui.heading("KeyboardRescue");ui.label("Standard physical US QWERTY ↔ Russian ЙЦУКЕН · local explicit preview");
 ui.horizontal_wrapped(|ui|{
 if ui.button("Open UTF-8…").clicked(){if let Some(p)=rfd::FileDialog::new().pick_file(){match read_local(&p){Ok(s)=>{self.input=s;self.result=None;},Err(e)=>self.status=e}}}
 if ui.button("Paste").clicked(){ctx.memory_mut(|m|m.request_focus(egui::Id::new("source_text")));ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaste);}
 if ui.button("Clear").clicked(){self.input.clear();self.result=None;}
 if ui.checkbox(&mut self.hint,"Uncertain vocabulary hint").changed(){self.result=None;}
 if ui.button("Preview both (Ctrl+Enter)").clicked(){self.calculate();}
 });
 let mut edit=false;egui::ScrollArea::vertical().id_salt("input").max_height(180.).show(ui,|ui|{edit=ui.add(egui::TextEdit::multiline(&mut self.input).id(egui::Id::new("source_text")).desired_width(f32::INFINITY).desired_rows(6).char_limit(MAX_CHARS)).changed();});if edit{self.result=None;}
 if ctx.input(|i|i.modifiers.ctrl&&i.key_pressed(egui::Key::Enter)){self.calculate();}
 if let Some(result)=&self.result{
 if let Some(h)=&result.hint{ui.label(&h.message);}
 ui.columns(2,|cols|for (i,ui) in cols.iter_mut().enumerate(){let (title,t)=if i==0{("EN → RU",&result.en_ru)}else{("RU → EN",&result.ru_en)};
 ui.heading(title);ui.horizontal(|ui|{
 if ui.button("Copy").clicked(){ctx.copy_text(t.clone());self.status="Copied selected direction.".into()}
 if ui.button("Save new UTF-8").clicked(){if let Some(p)=rfd::FileDialog::new().set_file_name("recovered.txt").save_file(){self.status=match write_new(&p,t){Ok(())=>"New text saved".into(),Err(e)=>e}}}
 });
 egui::ScrollArea::vertical().id_salt(("preview",i)).show(ui,|ui|{let mut view=t.as_str();ui.add(egui::TextEdit::multiline(&mut view).desired_width(f32::INFINITY).desired_rows(12));});
 });
 }else{ui.label("Paste with the ordinary system shortcut, then preview.");}
 ui.separator();ui.label(&self.status);
 ui.label("Physical key mapping can change punctuation; mixed layouts and nonstandard keyboards are ambiguous.");
 });
 }
}
pub fn launch()->Res<()>{eframe::run_native("KeyboardRescue",eframe::NativeOptions{viewport:egui::ViewportBuilder::default().with_inner_size([900.,700.]),..Default::default()},Box::new(|cc|{cc.egui_ctx.set_visuals(egui::Visuals::dark());Ok(Box::<App>::default())})).map_err(|e|e.to_string())}
