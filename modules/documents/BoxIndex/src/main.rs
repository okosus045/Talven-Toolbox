use boxindex::*;
use clap::{Parser, Subcommand};
use std::path::PathBuf;
#[derive(Parser)]
#[command(version, about = "Local versioned box inventory")]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Command>,
}
#[derive(Subcommand)]
enum Command {
    Gui,
    New {
        output: PathBuf,
    },
    AddBox {
        input: PathBuf,
        output: PathBuf,
        box_id: String,
    },
    Item {
        input: PathBuf,
        output: PathBuf,
        id: String,
        name: String,
        qty: u32,
        category: String,
        box_id: String,
    },
    Search {
        input: PathBuf,
        #[arg(default_value = "")]
        query: String,
    },
    Labels {
        input: PathBuf,
        output: PathBuf,
    },
}
fn main() {
    if let Err(e) = run(Cli::parse()) {
        eprintln!("{e}");
        std::process::exit(2);
    }
}
fn run(c: Cli) -> Result<()> {
    match c.cmd.unwrap_or(Command::Gui) {
        Command::Gui => {
            #[cfg(feature = "gui")]
            {
                ui::run()
            }
            #[cfg(not(feature = "gui"))]
            {
                Err("GUI feature not built".into())
            }
        }
        Command::New { output } => save(&output, &Inventory::default()),
        Command::AddBox {
            input,
            output,
            box_id,
        } => save(&output, &add_box(&read(&input)?, box_id)?),
        Command::Item {
            input,
            output,
            id,
            name,
            qty,
            category,
            box_id,
        } => save(
            &output,
            &set_item(
                &read(&input)?,
                Item {
                    id,
                    name,
                    qty,
                    category,
                    box_id,
                },
            )?,
        ),
        Command::Search { input, query } => {
            println!(
                "{}",
                serde_json::to_string_pretty(&search(&read(&input)?, &query))
                    .map_err(|e| e.to_string())?
            );
            Ok(())
        }
        Command::Labels { input, output } => labels(&output, &read(&input)?),
    }
}
#[cfg(feature = "gui")]
mod ui {
    use super::*;
    use eframe::egui;
    #[derive(Default)]
    struct App {
        inv: Inventory,
        box_new: String,
        query: String,
        id: String,
        name: String,
        qty: String,
        category: String,
        box_id: String,
        editing: bool,
        dirty: bool,
        status: String,
    }
    impl App {
        fn clear(&mut self) {
            self.id.clear();
            self.name.clear();
            self.qty = "1".into();
            self.category.clear();
            self.box_id.clear();
            self.editing = false;
        }
        fn confirm(&self) -> bool {
            !self.dirty
                || rfd::MessageDialog::new()
                    .set_title("Unsaved inventory")
                    .set_description(
                        "Discard unsaved changes in this window? Saved files remain unchanged.",
                    )
                    .set_buttons(rfd::MessageButtons::YesNo)
                    .show()
                    == rfd::MessageDialogResult::Yes
        }
    }
    impl eframe::App for App {
        fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
            if ctx.input(|i| i.viewport().close_requested()) && !self.confirm() {
                ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            }
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.heading("BoxIndex");
                ui.label("Local household inventory • Search items • Versioned new-only saves");
                ui.separator();
                ui.horizontal(|ui| {
                    if ui.button("New empty inventory").clicked() && self.confirm() {
                        self.inv = Inventory::default();
                        self.clear();
                        self.dirty = true;
                        self.status = "New unsaved inventory.".into();
                    }
                    if ui.button("Open JSON…").clicked() && self.confirm() {
                        if let Some(p) = rfd::FileDialog::new()
                            .add_filter("JSON", &["json"])
                            .pick_file()
                        {
                            match read(&p) {
                                Ok(i) => {
                                    self.inv = i;
                                    self.clear();
                                    self.dirty = false;
                                    self.status = "Inventory loaded.".into()
                                }
                                Err(e) => self.status = e,
                            }
                        }
                    }
                    if ui.button("Save new version…").clicked() {
                        if let Some(p) = rfd::FileDialog::new()
                            .set_file_name("inventory-new.json")
                            .save_file()
                        {
                            match save(&p, &self.inv) {
                                Ok(()) => {
                                    self.dirty = false;
                                    self.status = "New inventory saved.".into()
                                }
                                Err(e) => self.status = e,
                            }
                        }
                    }
                    if ui.button("Export box labels SVG…").clicked() {
                        if let Some(p) = rfd::FileDialog::new()
                            .set_file_name("box-labels.svg")
                            .save_file()
                        {
                            self.status = labels(&p, &self.inv)
                                .map(|_| "New SVG saved; contains only box identifiers.".into())
                                .unwrap_or_else(|e| e);
                        }
                    }
                });
                ui.horizontal(|ui| {
                    ui.label(format!(
                        "{} boxes • {} items",
                        self.inv.boxes.len(),
                        self.inv.items.len()
                    ));
                    ui.text_edit_singleline(&mut self.box_new);
                    if ui.button("Add box ID").clicked() {
                        match add_box(&self.inv, self.box_new.clone()) {
                            Ok(i) => {
                                self.inv = i;
                                self.box_id = self.box_new.clone();
                                self.box_new.clear();
                                self.dirty = true;
                                self.status = "Box added.".into()
                            }
                            Err(e) => self.status = e,
                        }
                    }
                });
                ui.separator();
                ui.columns(2, |cols| {
                    cols[0].label("ITEM SEARCH");
                    cols[0].text_edit_singleline(&mut self.query);
                    let found = search(&self.inv, &self.query);
                    egui::ScrollArea::vertical()
                        .max_height(380.)
                        .show(&mut cols[0], |ui| {
                            for r in found {
                                if ui
                                    .selectable_label(
                                        self.editing && self.id == r.id,
                                        format!(
                                            "{} · {} ×{} [{}/{}]",
                                            r.id, r.name, r.qty, r.category, r.box_id
                                        ),
                                    )
                                    .clicked()
                                {
                                    self.id = r.id;
                                    self.name = r.name;
                                    self.qty = r.qty.to_string();
                                    self.category = r.category;
                                    self.box_id = r.box_id;
                                    self.editing = true;
                                }
                            }
                        });
                    cols[1].label(if self.editing {
                        "EDIT EXISTING ITEM"
                    } else {
                        "ADD OR UPDATE ITEM"
                    });
                    if cols[1].button("New item form").clicked() {
                        self.clear();
                    }
                    cols[1].label("Item ID");
                    cols[1].add_enabled(!self.editing, egui::TextEdit::singleline(&mut self.id));
                    cols[1].label("Name");
                    cols[1].text_edit_singleline(&mut self.name);
                    cols[1].label("Quantity");
                    cols[1].text_edit_singleline(&mut self.qty);
                    cols[1].label("Category");
                    cols[1].text_edit_singleline(&mut self.category);
                    egui::ComboBox::from_label("Box")
                        .selected_text(&self.box_id)
                        .show_ui(&mut cols[1], |ui| {
                            for b in &self.inv.boxes {
                                ui.selectable_value(&mut self.box_id, b.clone(), b.as_str());
                            }
                        });
                    if cols[1].button("Apply item changes").clicked() {
                        match self.qty.parse::<u32>() {
                            Ok(qty) => match set_item(
                                &self.inv,
                                Item {
                                    id: self.id.clone(),
                                    name: self.name.clone(),
                                    qty,
                                    category: self.category.clone(),
                                    box_id: self.box_id.clone(),
                                },
                            ) {
                                Ok(i) => {
                                    self.inv = i;
                                    self.editing = true;
                                    self.dirty = true;
                                    self.status =
                                        "Item saved in memory; save new version to persist.".into()
                                }
                                Err(e) => self.status = e,
                            },
                            Err(_) => self.status = "Invalid quantity.".into(),
                        }
                    }
                });
                ui.separator();
                ui.label(&self.status);
            });
        }
    }
    pub fn run() -> Result<()> {
        eframe::run_native(
            "BoxIndex",
            eframe::NativeOptions {
                viewport: egui::ViewportBuilder::default().with_inner_size([900., 620.]),
                ..Default::default()
            },
            Box::new(|cc| {
                cc.egui_ctx.set_visuals(egui::Visuals::dark());
                let mut app = App::default();
                app.clear();
                Ok(Box::new(app))
            }),
        )
        .map_err(|e| e.to_string())
    }
}
