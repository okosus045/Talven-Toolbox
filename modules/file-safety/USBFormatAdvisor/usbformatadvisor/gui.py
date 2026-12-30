"""Native compatibility estimate for explicitly selected ordinary files/folders."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import advise,capacity_bytes,cluster_bytes,FILESYSTEMS,human,clean_path,save_report
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.source=tk.StringVar();self.filesystem=tk.StringVar(value="FAT32")
        self.free=tk.StringVar(value="");self.unit=tk.StringVar(value="GiB");self.cluster=tk.StringVar(value="32")
        self.status=tk.StringVar(value="READ ONLY • No formatting, copying, device scanning or deletion")
        self.summary=tk.StringVar(value="CHOOSE SOURCE AND TARGET ASSUMPTIONS")
        self.capacity=tk.StringVar(value="Logical size and estimated allocation will appear after inspection.")
        self.details=tk.StringVar(value="Select an observation to inspect it. Paths stay local unless explicitly disclosed.")
        self.result=None;self.event=None;self.results=queue.Queue();self.latest=None;self.generation=0;self.export_generation=-1
        root.title("USBFormatAdvisor");root.geometry("1120x730");root.minsize(890,560)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="USBFORMATADVISOR",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Will these files fit your USB?",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Check FAT32 limits, portable names and estimated allocation against user-entered capacity.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));card.pack(fill="x")
        row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x",pady=2)
        ttk.Entry(row,textvariable=self.source).pack(side="left",fill="x",expand=True,ipady=4)
        ttk.Button(row,text="Folder…",command=self.pick_folder).pack(side="left",padx=(6,4))
        ttk.Button(row,text="File…",command=self.pick_file).pack(side="left")
        options=ttk.Frame(card,style="Card.TFrame");options.pack(fill="x",pady=(8,0))
        ttk.Label(options,text="Target filesystem",style="Card.TLabel").pack(side="left")
        ttk.Combobox(options,textvariable=self.filesystem,values=FILESYSTEMS,state="readonly",width=9).pack(side="left",padx=(5,12))
        ttk.Label(options,text="Free space (manual)",style="Card.TLabel").pack(side="left")
        ttk.Entry(options,textvariable=self.free,width=10).pack(side="left",padx=5)
        ttk.Combobox(options,textvariable=self.unit,values=("bytes","MiB","GiB","TiB"),state="readonly",width=6).pack(side="left",padx=(0,12))
        ttk.Label(options,text="Assumed cluster KiB",style="Card.TLabel").pack(side="left")
        ttk.Combobox(options,textvariable=self.cluster,values=tuple(str(2**i) for i in range(13)),state="readonly",width=7).pack(side="left",padx=5)
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.start=ttk.Button(toolbar,text="Estimate compatibility",command=self.run,style="Accent.TButton");self.start.pack(side="left",padx=(0,5))
        self.stop=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.stop.pack(side="left",padx=(0,5))
        self.export=ttk.Button(toolbar,text="Save redacted JSON",command=self.save,state="disabled");self.export.pack(side="left",padx=(0,5))
        self.export_names=ttk.Button(toolbar,text="Export with relative paths…",command=lambda:self.save(True),state="disabled");self.export_names.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        metrics=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));metrics.pack(fill="x",pady=(0,6))
        ttk.Label(metrics,textvariable=self.capacity,style="Card.TLabel",justify="left",wraplength=1050).pack(anchor="w")
        pane=ttk.Frame(frame,style="Card.TFrame",padding=7);pane.pack(fill="both",expand=True)
        ttk.Label(pane,text="OBSERVATIONS / LOCAL RELATIVE PATHS",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        table=ttk.Frame(pane,style="Card.TFrame");table.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(table,show="headings",columns=("severity","code","path"),height=11)
        for key,label,width in (("severity","Level",100),("code","Observation",235),("path","Relative path",500)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=75,stretch=key=="path")
        scroll=ttk.Scrollbar(table,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.tag_configure("risk",foreground="#ff9a91");self.tree.tag_configure("warning",foreground="#ffd18a")
        self.tree.bind("<<TreeviewSelect>>",self.select)
        detail=ttk.Frame(frame,style="Card.TFrame",padding=(10,7));detail.pack(fill="x",pady=(8,0))
        ttk.Label(detail,textvariable=self.details,style="Card.TLabel",wraplength=1060,justify="left").pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        for var in (self.source,self.filesystem,self.free,self.unit,self.cluster):var.trace_add("write",self.invalidate)
        root.protocol("WM_DELETE_WINDOW",self.close)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT);s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def invalidate(self,*_):
        self.generation+=1;self.export.configure(state="disabled");self.export_names.configure(state="disabled")
        if self.event is None:self.status.set("Input/target assumption changed • Estimate again")
    def pick_folder(self):
        path=filedialog.askdirectory()
        if path:self.source.set(path)
    def pick_file(self):
        path=filedialog.askopenfilename()
        if path:self.source.set(path)
    def run(self):
        try:
            if not self.source.get():raise ValueError("Choose a file or folder")
            free=capacity_bytes(self.free.get(),self.unit.get());cluster=int(self.cluster.get());cluster_bytes(cluster)
            path=Path(self.source.get());fs=self.filesystem.get();generation=self.generation
        except ValueError as exc:messagebox.showwarning("USBFormatAdvisor",str(exc));return
        self.event=threading.Event();event=self.event;self.latest=None;self.result=None
        self.export.configure(state="disabled");self.export_names.configure(state="disabled");self.start.configure(state="disabled");self.stop.configure(state="normal");self.progress.start(12)
        self.summary.set("READING FILE METADATA");self.tree.delete(*self.tree.get_children())
        self.details.set("No device or disk format operation is performed. Reading only selected source metadata.")
        def worker():
            try:self.results.put((True,advise(path,fs,free,cluster,event,lambda n,size:setattr(self,"latest",(n,size))),generation))
            except Exception as exc:self.results.put((False,str(exc),generation))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        if self.latest:
            n,size=self.latest;self.status.set(f"{n:,} entries • {human(size)} observed logical")
        try:ok,item,generation=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.start.configure(state="normal");self.stop.configure(state="disabled")
        if not ok:self.status.set(item);self.summary.set("ESTIMATE NOT COMPLETE");return
        if generation!=self.generation:self.status.set("Inputs changed while scanning. Estimate again.");return
        self.result=item;self.export_generation=generation
        r=item.summary
        self.summary.set(r["assessment"].replace("-"," ").upper()+f"  |  {r['files']:,} FILES  |  {r['risk_count']} RISKS")
        self.capacity.set(f"Logical file bytes: {human(r['logical_bytes'])}   |   Estimated allocation: {human(r['estimated_file_allocation_bytes'])}   |   Supplied free: {human(r['provided_free_bytes'])}\nLargest: {human(r['largest_file_bytes'])}   |   Cluster rounding: +{human(r['estimated_cluster_overhead_bytes'])}   |   FAT32 oversize files: {r['fat32_oversize_files']}\nCapacity: {r['capacity_status']} • Directory metadata/real device configuration not measured.")
        for i,row in enumerate(item.issues):
            self.tree.insert("","end",iid=str(i),values=(row["severity"].upper(),row["code"],clean_path(row.get("path","—"))),tags=(row["severity"],))
        self.details.set(f"{r['issue_count']} observations • {r['observed_entries']:,} observed entries. Above is an estimate, never a formatting instruction.")
        self.export.configure(state="normal");self.export_names.configure(state="normal");self.status.set("Estimate ready • No changes to files or storage devices")
    def select(self,_=None):
        chosen=self.tree.selection()
        if chosen and self.result:
            row=self.result.issues[int(chosen[0])]
            self.details.set(f"{row['severity'].upper()} • {row['code']} | {clean_path(row.get('path','—'))}"+(f" | Logical size {human(row['logical_bytes'])}" if 'logical_bytes' in row else ""))
    def cancel(self):
        if self.event is not None:self.event.set();self.stop.configure(state="disabled");self.status.set("Cancelling…")
    def close(self):
        if self.event is not None:self.cancel()
        self.root.destroy()
    def save(self,include_paths=False):
        if self.result is None or self.export_generation!=self.generation:return
        if include_paths and not messagebox.askyesno("Filename disclosure","Include local relative filenames/paths in the new report? They may contain personal details."):return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_report(self.result,Path(path),include_paths);self.status.set("Local report saved"+(" with relative paths" if include_paths else " without paths"))
            except Exception as exc:messagebox.showerror("USBFormatAdvisor",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
