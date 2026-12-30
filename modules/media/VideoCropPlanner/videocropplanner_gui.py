"""Native Tk crop planner with an interactive focal point."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk
from videocropplanner import PRESETS,plan,read_still,render,preview_export
BG="#111822"; PANEL="#1a2432"; FG="#edf1f8"; MUTED="#a4b0bf"; ACCENT="#54dbc3"
class App:
    def __init__(self,root):
        self.root=root;self.image=None;self.photos=[];self.pending=None;self.bounds=None
        root.title("VideoCropPlanner · Reframe a still");root.geometry("1120x735");root.minsize(890,600);root.configure(bg=BG)
        s=ttk.Style(root);s.theme_use("clam");s.configure(".",background=BG,foreground=FG,font=("Segoe UI",10));s.configure("TButton",background=PANEL,padding=6);s.map("TButton",background=[("active","#345367")]);s.configure("TLabel",background=BG,foreground=FG);s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground=ACCENT);s.configure("Muted.TLabel",foreground=MUTED);s.configure("TEntry",fieldbackground=PANEL,foreground=FG);s.configure("TCombobox",fieldbackground=PANEL,foreground=FG);s.configure("TRadiobutton",background=BG,foreground=FG)
        head=ttk.Frame(root,padding=(18,12));head.pack(fill="x")
        ttk.Label(head,text="VideoCropPlanner",style="Title.TLabel").pack(anchor="w")
        ttk.Label(head,text="Plan crop / letterbox from dimensions or a local still. No video processing.",style="Muted.TLabel").pack(anchor="w")
        bar=ttk.Frame(root,padding=(18,0,18,8));bar.pack(fill="x")
        ttk.Button(bar,text="Open still…",command=self.open).pack(side="left")
        ttk.Button(bar,text="Dimensions only",command=self.clear).pack(side="left",padx=5)
        self.sw=tk.StringVar(value="1920");self.sh=tk.StringVar(value="1080");self.ow=tk.StringVar(value="1080");self.oh=tk.StringVar(value="1920")
        for label,var in (("Source W",self.sw),("H",self.sh),("Output W",self.ow),("H",self.oh)):
            ttk.Label(bar,text=label).pack(side="left",padx=(8,3));ttk.Entry(bar,textvariable=var,width=7).pack(side="left")
        self.preset=tk.StringVar(value="Portrait 9:16")
        presets=ttk.Combobox(bar,textvariable=self.preset,values=(*PRESETS,"Custom"),state="readonly",width=15);presets.pack(side="right");presets.bind("<<ComboboxSelected>>",self.choose)
        options=ttk.Frame(root,padding=(18,0,18,8));options.pack(fill="x")
        self.mode=tk.StringVar(value="crop");self.fx=tk.DoubleVar(value=.5);self.fy=tk.DoubleVar(value=.5)
        for label,val in (("Crop to fill","crop"),("Letterbox / fit","letterbox")):ttk.Radiobutton(options,text=label,variable=self.mode,value=val,command=self.schedule).pack(side="left",padx=(0,12))
        ttk.Button(options,text="Center focal point",command=self.center).pack(side="left")
        self.focal_label=tk.StringVar(value="Focal center: 50% / 50%");ttk.Label(options,textvariable=self.focal_label,style="Muted.TLabel").pack(side="left",padx=10)
        ttk.Button(options,text="Export new PNG…",command=self.save).pack(side="right")
        body=ttk.Frame(root,padding=(18,0));body.pack(fill="both",expand=True);body.columnconfigure(0,weight=1);body.columnconfigure(1,weight=1);body.rowconfigure(1,weight=1)
        ttk.Label(body,text="SOURCE · click or drag focal point").grid(row=0,column=0,sticky="w");ttk.Label(body,text="OUTPUT · preview").grid(row=0,column=1,sticky="w",padx=(6,0))
        self.source=tk.Canvas(body,width=260,height=180,bg=PANEL,highlightthickness=0);self.source.grid(row=1,column=0,sticky="nsew",padx=(0,5),pady=5)
        self.output=tk.Canvas(body,width=260,height=180,bg=PANEL,highlightthickness=0);self.output.grid(row=1,column=1,sticky="nsew",padx=(5,0),pady=5)
        self.source.bind("<Button-1>",self.drag);self.source.bind("<B1-Motion>",self.drag)
        self.source.bind("<Configure>",lambda _:self.schedule());self.output.bind("<Configure>",lambda _:self.schedule())
        footer=ttk.Frame(root,padding=(18,6,18,12));footer.pack(fill="x")
        self.details=tk.StringVar(value="");ttk.Label(footer,textvariable=self.details,style="Muted.TLabel",justify="left").pack(anchor="w")
        self.status=tk.StringVar(value="Ready.");ttk.Label(footer,textvariable=self.status).pack(anchor="w",pady=(4,0))
        for v in (self.sw,self.sh):v.trace_add("write",lambda *a:self.schedule())
        for v in (self.ow,self.oh):v.trace_add("write",lambda *a:self.output_changed())
        self.schedule()
    def output_changed(self):
        try: dims=int(self.ow.get()),int(self.oh.get())
        except ValueError: dims=None
        self.preset.set(next((name for name,p in PRESETS.items() if p==dims),"Custom"));self.schedule()
    def choose(self,_=None):
        if self.preset.get() in PRESETS:
            w,h=PRESETS[self.preset.get()];self.ow.set(str(w));self.oh.set(str(h))
    def open(self):
        path=filedialog.askopenfilename(filetypes=[("Still images","*.png *.jpg *.jpeg *.webp *.bmp *.tiff *.tif"),("All files","*.*")])
        if path:
            try:
                self.image=read_still(path);self.sw.set(str(self.image.width));self.sh.set(str(self.image.height));self.center()
            except Exception as e:messagebox.showerror("Open failed",str(e))
    def clear(self):self.image=None;self.schedule()
    def center(self):self.fx.set(.5);self.fy.set(.5);self.schedule()
    def schedule(self):
        if self.pending is not None:self.root.after_cancel(self.pending)
        self.pending=self.root.after(70,self.refresh)
    def current(self):
        p=plan(int(self.sw.get()),int(self.sh.get()),int(self.ow.get()),int(self.oh.get()),self.mode.get(),self.fx.get(),self.fy.get())
        if self.image is not None and p.source!=self.image.size:raise ValueError("Source dimensions differ from loaded image; choose Dimensions only to edit.")
        return p
    def frame(self,canvas,w,h):
        cw=max(canvas.winfo_width()-20,1);ch=max(canvas.winfo_height()-20,1);scale=min(cw/w,ch/h)
        dw=max(1,round(w*scale));dh=max(1,round(h*scale));x=(canvas.winfo_width()-dw)//2;y=(canvas.winfo_height()-dh)//2
        return x,y,dw,dh
    def refresh(self):
        self.pending=None
        try:p=self.current()
        except ValueError as e:self.status.set(str(e));self.source.delete("all");self.output.delete("all");self.bounds=None;return
        self.source.delete("all");self.output.delete("all");self.photos=[]
        sx,sy,sw,sh=self.frame(self.source,*p.source);self.bounds=(sx,sy,sw,sh)
        if self.image is not None:
            photo=ImageTk.PhotoImage(self.image.resize((sw,sh)));self.photos.append(photo);self.source.create_image(sx,sy,anchor="nw",image=photo)
        else:self.source.create_rectangle(sx,sy,sx+sw,sy+sh,fill="#324354",outline="")
        l,t,r,b=p.crop;left=sx+l*sw/p.source[0];top=sy+t*sh/p.source[1];right=sx+r*sw/p.source[0];bottom=sy+b*sh/p.source[1]
        for x1,y1,x2,y2 in ((sx,sy,sx+sw,top),(sx,bottom,sx+sw,sy+sh),(sx,top,left,bottom),(right,top,sx+sw,bottom)):
            if x2>x1 and y2>y1:self.source.create_rectangle(x1,y1,x2,y2,fill="#111822",stipple="gray50",outline="")
        self.source.create_rectangle(left,top,right,bottom,outline=ACCENT,width=2)
        cx=sx+self.fx.get()*sw;cy=sy+self.fy.get()*sh;self.source.create_oval(cx-5,cy-5,cx+5,cy+5,outline="#fff",width=2)
        ox,oy,dw,dh=self.frame(self.output,*p.output);self.output.create_rectangle(ox,oy,ox+dw,oy+dh,fill="black",outline="")
        x,y,r,b=p.placement;px=ox+round(dw*x/p.output[0]);py=oy+round(dh*y/p.output[1]);pr=ox+round(dw*r/p.output[0]);pb=oy+round(dh*b/p.output[1])
        if self.image is not None and pr>px and pb>py:
            photo=ImageTk.PhotoImage(self.image.crop(p.crop).resize((pr-px,pb-py)));self.photos.append(photo);self.output.create_image(px,py,anchor="nw",image=photo)
        else:self.output.create_rectangle(px,py,pr,pb,fill="#324354",outline=ACCENT)
        self.focal_label.set(f"Focal center: {self.fx.get():.0%} / {self.fy.get():.0%}")
        self.details.set(f"Crop [L,T,R,B]: {p.crop}    Output {p.output[0]} × {p.output[1]}    Content placement: {p.placement}\nScale x/y: {p.scale_x:.5f} / {p.scale_y:.5f} · {'Exact aspect' if p.exact_aspect else 'Rounded to nearest pixel'} · Right/bottom excluded")
        self.status.set("Focal point affects crop only. Still preview export is metadata-free." if self.image else "Dimensions-only plan; no image export.")
    def drag(self,event):
        if not self.bounds or self.mode.get()!="crop":return
        x,y,w,h=self.bounds;self.fx.set(max(0,min(1,(event.x-x)/w)));self.fy.set(max(0,min(1,(event.y-y)/h)));self.schedule()
    def save(self):
        if self.image is None:messagebox.showinfo("Local still needed","Open a local still to export a PNG preview.");return
        try:p=self.current()
        except ValueError as e:messagebox.showerror("Invalid plan",str(e));return
        path=filedialog.asksaveasfilename(defaultextension=".png",filetypes=[("PNG image","*.png")])
        if path:
            try:preview_export(self.image,p,path);self.status.set("New PNG exported.")
            except (OSError,ValueError) as e:messagebox.showerror("Export failed",str(e))
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
