"""Native local palette extraction, swatch editing, clipboard copy and export."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,colorchooser
from pathlib import Path
import threading,queue
from .core import open_image,harvest,save_new,pillow,MAX_COLORS
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.image=None;self.palette=None;self.photo=None;self.file_name=None;self.results=queue.Queue();self.busy=False
        self.count=tk.StringVar(value="8");self.alpha=tk.StringVar(value="1");self.filename=tk.StringVar(value="No image selected")
        self.status=tk.StringVar(value="Local only  •  No image uploaded or modified")
        self.summary=tk.StringVar(value="SELECT AN IMAGE")
        self.pending=None
        root.title("PaletteHarvest");root.geometry("1080x720");root.minsize(800,520)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="PALETTEHARVEST",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Find the colors in your image.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Deterministic alpha-weighted palette extraction, editable swatches and local exports.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));card.pack(fill="x")
        row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x")
        self.openbutton=ttk.Button(row,text="Open image…",command=self.open);self.openbutton.pack(side="left")
        ttk.Label(row,textvariable=self.filename,style="Card.TLabel").pack(side="left",padx=8)
        options=ttk.Frame(card,style="Card.TFrame");options.pack(fill="x",pady=(8,0))
        ttk.Label(options,text="Max colors",style="Card.TLabel").pack(side="left")
        self.color_entry=ttk.Spinbox(options,from_=1,to=MAX_COLORS,textvariable=self.count,width=6);self.color_entry.pack(side="left",padx=(4,14))
        ttk.Label(options,text="Min alpha (1–255)",style="Card.TLabel").pack(side="left")
        self.alpha_entry=ttk.Entry(options,textvariable=self.alpha,width=7);self.alpha_entry.pack(side="left",padx=(5,10))
        self.extract=ttk.Button(options,text="Extract again",command=self.recalculate,style="Accent.TButton",state="disabled");self.extract.pack(side="left")
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.edit=ttk.Button(toolbar,text="Edit selected color",command=self.edit_color,state="disabled");self.edit.pack(side="left",padx=(0,6))
        self.copy=ttk.Button(toolbar,text="Copy HEX",command=self.copy_color,state="disabled");self.copy.pack(side="left",padx=(0,6))
        self.export=ttk.Button(toolbar,text="Export palette…",command=self.save,state="disabled");self.export.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        split=ttk.Panedwindow(frame,orient="horizontal");split.pack(fill="both",expand=True)
        left=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(left,weight=3)
        ttk.Label(left,text="LOCAL IMAGE PREVIEW",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.image_canvas=tk.Canvas(left,background="#0e131b",highlightthickness=0,width=500,height=320);self.image_canvas.pack(fill="both",expand=True)
        self.image_canvas.bind("<Configure>",lambda _:self.schedule())
        right=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(right,weight=2)
        ttk.Label(right,text="PALETTE / SAMPLED SHARE",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.bar=tk.Canvas(right,background="#0e131b",height=50,highlightthickness=0);self.bar.pack(fill="x",pady=(0,6))
        self.bar.bind("<Configure>",lambda _:self.draw_bar())
        self.bar.bind("<Button-1>",self.select_bar)
        wrapper=ttk.Frame(right,style="Card.TFrame");wrapper.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(wrapper,show="headings",columns=("hex","share","edited"),height=10)
        for key,label,width in (("hex","HEX",115),("share","Share",95),("edited","Edited",65)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=60)
        scroll=ttk.Scrollbar(wrapper,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.bind("<<TreeviewSelect>>",self.select);self.tree.bind("<Double-Button-1>",lambda _:self.edit_color())
        self.note=tk.StringVar(value="Transparent pixels excluded; partial alpha weights included colors.")
        ttk.Label(right,textvariable=self.note,style="Card.TLabel",wraplength=390,justify="left").pack(anchor="w",pady=(8,0))
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(9,0))
        self.image_canvas.create_text(150,120,text="No image",fill=MUTED,font=("Segoe UI",13))
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TSpinbox",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,arrowcolor=TEXT)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def params(self):
        count=int(self.count.get());alpha=int(self.alpha.get())
        if not 1<=count<=MAX_COLORS or not 1<=alpha<=255:raise ValueError("Colors must be 1–24, alpha threshold 1–255")
        return count,alpha
    def open(self):
        selected=filedialog.askopenfilename(filetypes=[("Raster images","*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp *.gif"),("All files","*.*")])
        if selected:self.run(Path(selected))
    def recalculate(self):
        if self.image is not None:self.run(None)
    def run(self,path):
        try:count,alpha=self.params()
        except ValueError as exc:messagebox.showwarning("PaletteHarvest",str(exc));return
        previous=self.image;self.busy=True
        for button in (self.openbutton,self.extract,self.edit,self.copy,self.export):button.configure(state="disabled")
        self.color_entry.configure(state="disabled");self.alpha_entry.configure(state="disabled")
        self.progress.start(12);self.status.set("Extracting palette locally…")
        def worker():
            try:
                image=open_image(path) if path is not None else previous
                palette=harvest(image,count,alpha)
                self.results.put((True,image,palette,path.name if path else self.file_name))
            except Exception as exc:self.results.put((False,None,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:ok,image,palette,label=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.busy=False;self.progress.stop();self.openbutton.configure(state="normal");self.color_entry.configure(state="normal");self.alpha_entry.configure(state="normal")
        if not ok:
            messagebox.showerror("PaletteHarvest",label);self.status.set("Extraction failed")
        else:
            self.image=image;self.palette=palette;self.file_name=label
            self.filename.set(f"{label}  |  {image.width} × {image.height} px")
            self.summary.set(f"{len(palette.colors)} COLORS   |   {palette.included_samples:,} VISIBLE SAMPLES   |   {palette.excluded_samples:,} EXCLUDED")
            self.note.set(f"Grid: {palette.sample_size[0]} × {palette.sample_size[1]} • Alpha ≥ {palette.alpha_min} • Shares approximate and alpha-weighted. Editing retains source cluster share.")
            self.refresh();self.draw_image();self.status.set("Palette extracted • Select a swatch to edit or copy HEX")
        if self.image is not None:self.extract.configure(state="normal")
        if self.palette is not None:self.export.configure(state="normal");self.select()
    def schedule(self):
        if self.image is None:return
        if self.pending is not None:self.root.after_cancel(self.pending)
        self.pending=self.root.after(80,self.draw_image)
    def draw_image(self):
        self.pending=None
        if self.image is None:return
        Image,_=pillow()
        from PIL import ImageTk,ImageDraw
        w=max(20,self.image_canvas.winfo_width()-20);h=max(20,self.image_canvas.winfo_height()-20)
        scale=min(w/self.image.width,h/self.image.height,1.0)
        tw=max(1,round(self.image.width*scale));th=max(1,round(self.image.height*scale))
        thumb=self.image.resize((tw,th),Image.Resampling.LANCZOS)
        checker=Image.new("RGB",(tw,th),"#b8b8b8");draw=ImageDraw.Draw(checker)
        for y in range(0,th,12):
            for x in range(0,tw,12):
                if (x//12+y//12)%2:draw.rectangle((x,y,min(tw-1,x+11),min(th-1,y+11)),fill="#e1e1e1")
        checker.paste(thumb,(0,0),thumb.getchannel("A"))
        self.photo=ImageTk.PhotoImage(checker);self.image_canvas.delete("all")
        self.image_canvas.create_image(self.image_canvas.winfo_width()//2,self.image_canvas.winfo_height()//2,image=self.photo)
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if self.palette is None:return
        for i,c in enumerate(self.palette.colors):
            self.tree.insert("","end",iid=str(i),values=(c.hex,f"{c.percentage:.2f}%", "yes" if c.edited else "—"))
        if self.palette.colors:self.tree.selection_set("0")
        self.draw_bar()
    def draw_bar(self):
        self.bar.delete("all")
        if self.palette is None:return
        width=max(1,self.bar.winfo_width());height=max(20,self.bar.winfo_height())
        x=0
        for i,color in enumerate(self.palette.colors):
            end=x+width*color.percentage/100
            self.bar.create_rectangle(x,0,end,height,fill=color.hex,width=1,outline=BG,tags=(f"c{i}",))
            if end-x>70:
                rgb=[int(color.hex[k:k+2],16) for k in (1,3,5)]
                lum=rgb[0]*0.299+rgb[1]*0.587+rgb[2]*0.114
                self.bar.create_text((x+end)/2,height/2,text=color.hex,fill="#111111" if lum>150 else "#ffffff",font=("Segoe UI",9,"bold"),tags=(f"c{i}",))
            x=end
    def select_bar(self,event):
        for item in reversed(self.bar.find_overlapping(event.x,event.y,event.x,event.y)):
            tags=self.bar.gettags(item)
            for tag in tags:
                if tag.startswith("c") and tag[1:].isdigit():
                    self.tree.selection_set(tag[1:]);self.tree.see(tag[1:]);return
    def select(self,_=None):
        state="normal" if not self.busy and self.palette and self.tree.selection() else "disabled"
        self.copy.configure(state=state);self.edit.configure(state=state)
    def edit_color(self):
        selected=self.tree.selection()
        if not selected or self.palette is None or self.busy:return
        idx=int(selected[0]);initial=self.palette.colors[idx].hex
        _,chosen=colorchooser.askcolor(color=initial,title="Choose replacement swatch")
        if chosen:
            self.palette.edit(idx,chosen)
            c=self.palette.colors[idx]
            self.tree.item(str(idx),values=(c.hex,f"{c.percentage:.2f}%","yes" if c.edited else "—"));self.draw_bar()
            self.status.set("Swatch edited • Displayed share refers to original sampled cluster")
    def copy_color(self):
        selected=self.tree.selection()
        if not selected or self.palette is None:return
        code=self.palette.colors[int(selected[0])].hex
        self.root.clipboard_clear();self.root.clipboard_append(code)
        self.status.set("Copied "+code+" to clipboard")
    def save(self):
        if self.palette is None:return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON palette","*.json"),("SVG swatch","*.svg"),("ASE swatches","*.ase")])
        if path:
            try:save_new(self.palette,Path(path));self.status.set("Palette saved locally • Original image not embedded")
            except Exception as exc:messagebox.showerror("PaletteHarvest",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
