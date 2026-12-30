"""Native local metadata presence audit with preview and reviewed PNG export."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import audit,export_png,render,save_report,pillow,Cancelled
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.item=None;self.photo=None;self.event=None;self.results=queue.Queue();self.pending=None;self.export_result=None
        self.filename=tk.StringVar(value="No image selected")
        self.status=tk.StringVar(value="Local only  •  Metadata names, never GPS coordinates or EXIF values")
        self.summary=tk.StringVar(value="SELECT AN IMAGE")
        root.title("MetaScrub");root.geometry("1080x720");root.minsize(800,520)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="METASCRUB",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Know what metadata is present.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Review a locally decoded preview, then explicitly export a fresh PNG without ancillary chunks.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));card.pack(fill="x")
        row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x")
        self.openbutton=ttk.Button(row,text="Open image…",command=self.open);self.openbutton.pack(side="left")
        ttk.Label(row,textvariable=self.filename,style="Card.TLabel").pack(side="left",padx=8)
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.export=ttk.Button(toolbar,text="Export fresh PNG…",command=self.save_png,style="Accent.TButton",state="disabled");self.export.pack(side="left",padx=(0,6))
        self.report_button=ttk.Button(toolbar,text="Save presence report",command=self.save_report,state="disabled");self.report_button.pack(side="left",padx=(0,6))
        self.cancel_button=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.cancel_button.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        split=ttk.Panedwindow(frame,orient="horizontal");split.pack(fill="both",expand=True)
        left=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(left,weight=3)
        ttk.Label(left,text="NORMALIZED RGBA8 PREVIEW",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.canvas=tk.Canvas(left,background="#0e131b",highlightthickness=0,width=500,height=320);self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda _:self.schedule())
        right=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(right,weight=2)
        ttk.Label(right,text="PRESENCE ONLY / NO VALUES",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.details=tk.Text(right,wrap="word",state="disabled",font=("Consolas",10),background="#0e131b",foreground=TEXT,insertbackground=TEXT,relief="flat",padx=8,pady=8,highlightthickness=0)
        bar=ttk.Scrollbar(right,command=self.details.yview);self.details.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.details.pack(side="left",fill="both",expand=True)
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(9,0))
        self.canvas.create_text(150,120,text="No image",fill=MUTED,font=("Segoe UI",13))
        self.detail("Select a local PNG, JPEG or WebP. This does not redact anything visibly drawn in the image.")
        root.protocol("WM_DELETE_WINDOW",self.close)
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def detail(self,text):
        self.details.configure(state="normal");self.details.delete("1.0","end");self.details.insert("1.0",text);self.details.configure(state="disabled")
    def start_operation(self,status):
        self.event=threading.Event()
        for button in (self.openbutton,self.export,self.report_button):button.configure(state="disabled")
        self.cancel_button.configure(state="normal");self.progress.start(12);self.status.set(status)
        return self.event
    def open(self):
        selected=filedialog.askopenfilename(filetypes=[("Supported images","*.png *.jpg *.jpeg *.webp")])
        if not selected:return
        path=Path(selected);event=self.start_operation("Inspecting metadata and decoding normalized pixels…")
        def worker():
            try:self.results.put(("audit",audit(path,event),path.name))
            except Cancelled:self.results.put(("error","Operation cancelled",""))
            except Exception:self.results.put(("error","Image could not be safely decoded; check its format, size and Pillow installation.",""))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:kind,data,label=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.openbutton.configure(state="normal");self.cancel_button.configure(state="disabled")
        if kind=="error":
            self.status.set(data);messagebox.showwarning("MetaScrub",data) if data!="Operation cancelled" else None
        elif kind=="audit":
            self.item=data;self.export_result=None
            self.filename.set(f"{label}  |  {data.report['format']}  |  {data.report['source_bytes']/1024**2:.2f} MiB")
            self.summary.set(f"{data.report['decoded_pixels'][0]} × {data.report['decoded_pixels'][1]} RGBA8   |   GPS FIELD {str(data.report['gps_present']).upper()}")
            self.detail(render(data.report));self.draw_preview();self.status.set("Audit ready • Review normalized preview before export")
        else:
            self.export_result=data
            self.detail(render(self.item.report)+"\nEXPORT VERIFIED\n"+"\n".join(f"{k}: {v}" for k,v in data.items()))
            self.status.set("Fresh PNG saved • Pixel checksum matched • Only IHDR/IDAT/IEND chunks")
        if self.item is not None:self.export.configure(state="normal");self.report_button.configure(state="normal")
    def schedule(self):
        if self.item is None:return
        if self.pending is not None:self.root.after_cancel(self.pending)
        self.pending=self.root.after(80,self.draw_preview)
    def draw_preview(self):
        self.pending=None
        if self.item is None:return
        Image,_=pillow();from PIL import ImageTk,ImageDraw
        image=self.item.image
        w=max(20,self.canvas.winfo_width()-20);h=max(20,self.canvas.winfo_height()-20)
        scale=min(w/image.width,h/image.height,1.0)
        tw=max(1,round(image.width*scale));th=max(1,round(image.height*scale))
        thumb=image.resize((tw,th),Image.Resampling.LANCZOS)
        checker=Image.new("RGB",(tw,th),"#b8b8b8");draw=ImageDraw.Draw(checker)
        for y in range(0,th,12):
            for x in range(0,tw,12):
                if (x//12+y//12)%2:draw.rectangle((x,y,min(tw-1,x+11),min(th-1,y+11)),fill="#e1e1e1")
        checker.paste(thumb,(0,0),thumb.getchannel("A"))
        self.photo=ImageTk.PhotoImage(checker);self.canvas.delete("all")
        self.canvas.create_image(self.canvas.winfo_width()//2,self.canvas.winfo_height()//2,image=self.photo)
    def save_png(self):
        if self.item is None:return
        if not messagebox.askyesno("Review conversion","Save a NEW PNG from the preview's normalized RGBA8 pixels? Original JPEG/WebP bytes, bit depth, metadata and ICC profile are not retained. Visible private information remains."):
            return
        selected=filedialog.asksaveasfilename(defaultextension=".png",filetypes=[("Fresh PNG","*.png")])
        if not selected:return
        path=Path(selected)
        if path.exists():messagebox.showwarning("MetaScrub","Output exists. Choose a new filename.");return
        item=self.item;event=self.start_operation("Writing and verifying fresh PNG…")
        def worker():
            try:self.results.put(("export",export_png(item,path,event),""))
            except Cancelled:self.results.put(("error","Operation cancelled",""))
            except Exception:self.results.put(("error","PNG export failed or verification did not match; original input unchanged.",""))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def save_report(self):
        if self.item is None:return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:
                report=dict(self.item.report)
                if self.export_result:report["export"]=self.export_result
                save_report(report,Path(path));self.status.set("Presence-only report saved locally")
            except Exception:messagebox.showerror("MetaScrub","Report not saved. Choose a new writable filename.")
    def cancel(self):
        if self.event is not None:self.event.set();self.cancel_button.configure(state="disabled");self.status.set("Cancellation requested…")
    def close(self):
        if self.event is not None:self.cancel();self.root.after(150,self.close_when_idle)
        else:self.root.destroy()
    def close_when_idle(self):
        if self.event is None:self.root.destroy()
        else:self.root.after(150,self.close_when_idle)
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
