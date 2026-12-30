"""Native side-by-side image and physical-paper preview."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import compute,describe,PAPERS,MODES
from .images import pillow,open_image,render_page,export_png
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.image=None;self.plan=None;self.source_photo=None;self.paper_photo=None;self.loading=False
        self.results=queue.Queue()
        self.filename=tk.StringVar(value="No image selected")
        self.paper=tk.StringVar(value="A4");self.orientation=tk.StringVar(value="portrait");self.mode=tk.StringVar(value="fit")
        self.dpi=tk.StringVar(value="300");self.guide=tk.BooleanVar(value=True)
        self.margins=[tk.StringVar(value="5") for _ in range(4)]
        self.status=tk.StringVar(value="Local only  •  Computed geometry, not printer calibration")
        self.stats=tk.StringVar(value="Select an image to calculate the layout.")
        root.title("PrintProof");root.geometry("1120x780");root.minsize(890,640)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10")
        self.theme()
        frame=ttk.Frame(root,padding=20);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="PRINTPROOF",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="See the page before you print.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Compare the original image with exact calculated paper geometry.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(12,10));card.pack(fill="x")
        row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x")
        self.openbutton=ttk.Button(row,text="Open image…",command=self.open);self.openbutton.pack(side="left")
        ttk.Label(row,textvariable=self.filename,style="Card.TLabel").pack(side="left",padx=10)
        options=ttk.Frame(card,style="Card.TFrame");options.pack(fill="x",pady=(8,0))
        for label,var,values,width in (("Paper",self.paper,list(PAPERS),8),("Orientation",self.orientation,["portrait","landscape"],12),("Mode",self.mode,list(MODES),9)):
            ttk.Label(options,text=label,style="Card.TLabel").pack(side="left",padx=(0,4))
            box=ttk.Combobox(options,textvariable=var,values=values,state="readonly",width=width);box.pack(side="left",padx=(0,10));box.bind("<<ComboboxSelected>>",lambda _:self.refresh())
        ttk.Label(options,text="Source DPI",style="Card.TLabel").pack(side="left")
        dpi=ttk.Entry(options,textvariable=self.dpi,width=7);dpi.pack(side="left",padx=(5,0))
        dpi.bind("<Return>",lambda _:self.refresh())
        margins=ttk.Frame(card,style="Card.TFrame");margins.pack(fill="x",pady=(8,0))
        ttk.Label(margins,text="Margins (mm)",style="Card.TLabel").pack(side="left",padx=(0,8))
        for label,var in zip(("T","R","B","L"),self.margins):
            ttk.Label(margins,text=label,style="Card.TLabel").pack(side="left")
            entry=ttk.Entry(margins,textvariable=var,width=5);entry.pack(side="left",padx=(3,8));entry.bind("<Return>",lambda _:self.refresh())
        ttk.Checkbutton(margins,text="Show printable guides",variable=self.guide,command=self.refresh,style="Card.TCheckbutton").pack(side="right")
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,10))
        self.update=ttk.Button(toolbar,text="Update layout",command=self.refresh,style="Accent.TButton",state="disabled");self.update.pack(side="left",padx=(0,6))
        self.export=ttk.Button(toolbar,text="Export preview PNG",command=self.save,state="disabled");self.export.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        previews=ttk.Frame(frame);previews.pack(fill="both",expand=True)
        previews.columnconfigure(0,weight=1);previews.columnconfigure(1,weight=1);previews.rowconfigure(0,weight=1)
        self.left=self.preview_panel(previews,0,"ORIGINAL")
        self.right=self.preview_panel(previews,1,"COMPUTED PAGE")
        self.left.bind("<Configure>",lambda _:self.schedule_preview());self.right.bind("<Configure>",lambda _:self.schedule_preview())
        metrics=ttk.Frame(frame,style="Card.TFrame",padding=(12,8));metrics.pack(fill="x",pady=(10,0))
        ttk.Label(metrics,textvariable=self.stats,style="Card.TLabel",justify="left",wraplength=1050).pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        self.pending=None
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Card.TCheckbutton",background=PANEL,foreground=TEXT,indicatorbackground="#101620");s.map("Card.TCheckbutton",background=[("active",PANEL)])
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT);s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def preview_panel(self,parent,column,title):
        panel=ttk.Frame(parent,style="Card.TFrame",padding=8);panel.grid(row=0,column=column,sticky="nsew",padx=(0,5) if column==0 else (5,0))
        ttk.Label(panel,text=title,style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        canvas=tk.Canvas(panel,background="#0e131b",highlightthickness=0,width=300,height=270)
        canvas.pack(fill="both",expand=True)
        canvas.create_text(150,120,text="No preview",fill=MUTED,font=("Segoe UI",12),tags=("placeholder",))
        return canvas
    def open(self):
        selected=filedialog.askopenfilename(filetypes=[("Raster images","*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp *.gif"),("All files","*.*")])
        if not selected:return
        self.loading=True;self.openbutton.configure(state="disabled");self.update.configure(state="disabled");self.export.configure(state="disabled")
        self.progress.start(12);self.status.set("Decoding selected image locally…")
        def worker():
            try:self.results.put((True,open_image(Path(selected)),Path(selected).name))
            except Exception as exc:self.results.put((False,str(exc),""))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:ok,item,name=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.loading=False;self.progress.stop();self.openbutton.configure(state="normal")
        if ok:self.image=item;self.filename.set(f"{name}   |   {item.width} × {item.height} px")
        else:messagebox.showerror("PrintProof",item);self.status.set("Image not loaded")
        if self.image is not None:self.update.configure(state="normal");self.refresh()
    def schedule_preview(self):
        if self.image is None or self.plan is None:return
        if self.pending is not None:self.root.after_cancel(self.pending)
        self.pending=self.root.after(80,self.redraw)
    def refresh(self):
        if self.image is None or self.loading:return
        try:
            self.plan=compute(*self.image.size,self.paper.get(),self.orientation.get(),self.mode.get(),tuple(float(v.get()) for v in self.margins),float(self.dpi.get()))
            l=self.plan
            self.stats.set(f"{l.paper.w:g} × {l.paper.h:g} mm paper  |  {l.printable.w:.1f} × {l.printable.h:.1f} mm printable  |  {l.effective_dpi:.0f} effective DPI  |  {l.scale_percent:.1f}% physical scale  |  {l.retained_percent:.2f}% image retained\n"+(" • ".join(l.warnings) if l.warnings else "No calculated crop or resolution warning."))
            self.export.configure(state="normal");self.status.set("Computed preview • Printer hardware, driver and color not calibrated")
            self.redraw()
        except Exception as exc:
            self.plan=None;self.export.configure(state="disabled");self.stats.set(str(exc));self.right.delete("all")
            self.status.set("Invalid layout settings")
    def redraw(self):
        self.pending=None
        if self.image is None or self.plan is None:return
        Image,_,_=pillow()
        from PIL import ImageTk
        page=render_page(self.image,self.plan,96,self.guide.get())
        def place(canvas,image):
            w=max(20,canvas.winfo_width()-24);h=max(20,canvas.winfo_height()-24)
            # Original preview copies at most the screen-sized result, not a second full decoded image.
            scale=min(w/image.width,h/image.height,1.0)
            thumb=image.resize((max(1,round(image.width*scale)),max(1,round(image.height*scale))),Image.Resampling.LANCZOS)
            photo=ImageTk.PhotoImage(thumb)
            canvas.delete("all");canvas.create_image(canvas.winfo_width()//2,canvas.winfo_height()//2,image=photo)
            return photo
        self.source_photo=place(self.left,self.image);self.paper_photo=place(self.right,page)
    def save(self):
        self.refresh()
        if self.plan is None or self.image is None:return
        output=filedialog.asksaveasfilename(defaultextension=".png",filetypes=[("PNG preview","*.png")])
        if output:
            try:export_png(self.image,self.plan,Path(output),96,self.guide.get());self.status.set("PNG preview saved locally • Not a calibrated print-ready file")
            except Exception as exc:messagebox.showerror("PrintProof",str(exc))

def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
