"""Native Tk photo month timeline with optional local thumbnails."""
import queue,threading,tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import ImageTk
from photodatemap import scan,thumbnail,export,MAX_FILES
BG="#111822";PANEL="#1a2432";FG="#ecf1f8";MUTED="#a2afbf";ACC="#54dbc3"
class App:
    def __init__(self,root):
        self.root=root;self.folder=None;self.result=None;self.busy=False;self.cancel=threading.Event();self.events=queue.Queue();self.photos=[];self.groups=[]
        root.title("PhotoDateMap · Local month timeline");root.geometry("1120x735");root.minsize(890,600);root.configure(bg=BG);root.protocol("WM_DELETE_WINDOW",self.close)
        s=ttk.Style(root);s.theme_use("clam");s.configure(".",background=BG,foreground=FG,font=("Segoe UI",10));s.configure("TButton",background=PANEL,padding=6);s.map("TButton",background=[("active","#345367")]);s.configure("TLabel",background=BG,foreground=FG);s.configure("Muted.TLabel",foreground=MUTED);s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground=ACC);s.configure("TEntry",fieldbackground=PANEL,foreground=FG);s.configure("TCheckbutton",background=BG,foreground=FG);s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=26);s.configure("Treeview.Heading",background="#253447",foreground=FG)
        head=ttk.Frame(root,padding=(18,12));head.pack(fill="x")
        ttk.Label(head,text="PhotoDateMap",style="Title.TLabel").pack(anchor="w");ttk.Label(head,text="Local photo timeline · EXIF month is camera wall time, not verified evidence.",style="Muted.TLabel").pack(anchor="w")
        bar=ttk.Frame(root,padding=(18,0,18,8));bar.pack(fill="x")
        self.open_btn=ttk.Button(bar,text="Choose folder…",command=self.open);self.open_btn.pack(side="left")
        self.rec=tk.BooleanVar(value=False);self.fallback=tk.BooleanVar(value=False);self.limit=tk.StringVar(value=str(MAX_FILES))
        ttk.Checkbutton(bar,text="Subfolders",variable=self.rec).pack(side="left",padx=8)
        ttk.Checkbutton(bar,text="Modified fallback (UTC)",variable=self.fallback).pack(side="left",padx=6)
        ttk.Label(bar,text="Photo limit:").pack(side="left",padx=(8,3));ttk.Entry(bar,textvariable=self.limit,width=6).pack(side="left")
        self.cancel_btn=ttk.Button(bar,text="Cancel",command=self.cancel.set,state="disabled");self.cancel_btn.pack(side="right")
        self.scan_btn=ttk.Button(bar,text="Scan",command=self.start);self.scan_btn.pack(side="right",padx=6)
        body=ttk.Panedwindow(root,orient=tk.HORIZONTAL);body.pack(fill="both",expand=True,padx=18,pady=4)
        left=ttk.Frame(body,padding=8);right=ttk.Frame(body,padding=8);body.add(left,weight=2);body.add(right,weight=3)
        ttk.Label(left,text="Months and date provenance").pack(anchor="w")
        table=ttk.Frame(left);table.pack(fill="both",expand=True,pady=5)
        self.tree=ttk.Treeview(table,columns=("month","source","zone","count"),show="headings",height=6,selectmode="browse")
        for c,h,w in (("month","Month",90),("source","Source",125),("zone","Offset",90),("count","Count",65)):
            self.tree.heading(c,text=h);self.tree.column(c,width=w,minwidth=50,stretch=c!="count")
        scroll=ttk.Scrollbar(table,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");self.tree.pack(fill="both",expand=True)
        self.tree.bind("<<TreeviewSelect>>",lambda _:self.clear_preview())
        ttk.Label(left,text="Unknown dates stay unknown unless modified fallback is selected.",style="Muted.TLabel",wraplength=310).pack(anchor="w",pady=4)
        actions=ttk.Frame(left);actions.pack(fill="x")
        self.preview_btn=ttk.Button(actions,text="Preview selected group",command=self.preview,state="disabled");self.preview_btn.pack(side="left")
        self.export_btn=ttk.Button(actions,text="Export counts…",command=self.save,state="disabled");self.export_btn.pack(side="right")
        ttk.Label(right,text="Local thumbnails · explicit preview only").pack(anchor="w")
        self.preview_area=ttk.Frame(right);self.preview_area.pack(fill="both",expand=True,pady=5)
        for i in range(3):self.preview_area.columnconfigure(i,weight=1)
        for i in range(4):self.preview_area.rowconfigure(i,weight=1)
        self.summary=tk.StringVar(value="No folder selected.");ttk.Label(root,textvariable=self.summary,style="Muted.TLabel",padding=(18,6)).pack(fill="x")
        self.status=tk.StringVar(value="Choose a local folder. No files are moved or changed.");ttk.Label(root,textvariable=self.status,padding=(18,4,18,10)).pack(fill="x")
    def open(self):
        if self.busy:return
        path=filedialog.askdirectory()
        if path:
            self.folder=path;self.result=None;self.tree.delete(*self.tree.get_children());self.clear_preview();self.export_btn.configure(state="disabled");self.summary.set("Folder selected. Scan when ready.");self.status.set("Input stays local.")
    def clear_preview(self):
        self.photos=[]
        for w in self.preview_area.winfo_children():w.destroy()
        self.preview_btn.configure(state="normal" if self.result is not None and not self.busy and self.tree.selection() else "disabled")
    def set_busy(self,yes):
        self.busy=yes
        self.tree.state(["disabled"] if yes else ["!disabled"])
        self.open_btn.configure(state="disabled" if yes else "normal");self.scan_btn.configure(state="disabled" if yes else "normal");self.cancel_btn.configure(state="normal" if yes else "disabled");self.preview_btn.configure(state="normal" if not yes and self.result is not None and self.tree.selection() else "disabled");self.export_btn.configure(state="normal" if not yes and self.result is not None else "disabled")
    def start(self):
        if self.busy or not self.folder:return
        try:limit=int(self.limit.get())
        except ValueError:messagebox.showerror("Check limit","Enter 1–2000.");return
        folder=self.folder;recursive=self.rec.get();fallback=self.fallback.get();self.result=None
        self.tree.delete(*self.tree.get_children());self.clear_preview();self.cancel.clear();self.set_busy(True);self.status.set("Reading selected folder metadata…")
        def work():
            try:self.events.put(("scan",scan(folder,recursive,fallback,limit,self.cancel,lambda a,b:self.events.put(("progress",(a,b))))))
            except Exception as e:self.events.put(("error",str(e)))
        threading.Thread(target=work,daemon=True).start();self.root.after(70,self.poll)
    def poll(self):
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=="progress":self.status.set(f"Examined {data[0]} entries / {data[1]} photos.")
            elif kind=="error":self.set_busy(False);self.status.set(data);return
            elif kind=="scan":
                self.result=data;self.groups=data.report()["months"]
                for i,row in enumerate(self.groups):
                    source={"exif_capture":"EXIF capture","filesystem_modified":"Modified UTC","unknown":"Unknown"}[row["date_source"]]
                    self.tree.insert("", "end",iid=str(i),values=(row["month"],source,row["timezone"],row["count"]))
                self.summary.set(f"{len(data.items)} photos · {data.examined} entries · {data.skipped} skipped")
                self.status.set("Cancelled · partial results" if data.cancelled else "Limit reached · partial results" if data.truncated else "Complete. Select a group for optional local thumbnails.")
                self.set_busy(False);return
            elif kind=="thumb":
                self.clear_preview()
                for i,(img,caption) in enumerate(data):
                    card=ttk.Frame(self.preview_area,padding=4);card.grid(row=i//3,column=i%3,sticky="nsew")
                    if img:
                        photo=ImageTk.PhotoImage(img);self.photos.append(photo);ttk.Label(card,image=photo).pack()
                    ttk.Label(card,text=caption,style="Muted.TLabel",wraplength=145).pack()
                self.status.set("Thumbnail preview cancelled (partial)." if self.cancel.is_set() else "Local preview (up to 12 images, not saved).")
                self.set_busy(False);return
        if self.busy:self.root.after(70,self.poll)
    def preview(self):
        ids=self.tree.selection()
        if not ids or self.result is None or self.busy:return
        group=self.groups[int(ids[0])]
        selected=[i for i in self.result.items if i.month==group["month"] and i.source==group["date_source"] and ("known" if i.timezone_known else "unknown")==group["timezone"]][:12]
        self.clear_preview();self.cancel.clear();self.set_busy(True);self.status.set("Loading selected local thumbnails…")
        def work():
            values=[]
            for item in selected:
                if self.cancel.is_set():break
                try:img=thumbnail(item)
                except Exception:img=None
                caption=item.timestamp.isoformat(sep=" ",timespec="minutes") if item.timestamp else "Date unknown"
                values.append((img,caption if img is not None else "Preview unavailable"))
            self.events.put(("thumb",values))
        threading.Thread(target=work,daemon=True).start();self.root.after(70,self.poll)
    def save(self):
        if self.result is None or self.busy:return
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if p:
            try:export(self.result,p);self.status.set("New aggregate-only JSON exported.")
            except (OSError,ValueError) as e:messagebox.showerror("Export failed",str(e))
    def close(self):
        self.cancel.set()
        if self.busy:self.root.after(80,self.close)
        else:self.root.destroy()
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
