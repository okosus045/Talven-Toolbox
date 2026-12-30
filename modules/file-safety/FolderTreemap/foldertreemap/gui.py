"""Native static folder treemap with drill-down and local report export."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import scan,squarify,human,subtree_categories,save_new,clean_path,MAX_ENTRIES,MAX_DEPTH,Node

BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"
COLORS={"Images":"#298f91","Video":"#7251a3","Audio":"#955e9c","Documents":"#3f79b6","Archives":"#b77a3f","Code":"#477e5c","Programs":"#9d5153","Other":"#65758a","No extension":"#596477","directory":"#335a83","group":"#806c48"}
class Window:
    def __init__(self,root):
        self.root=root;self.folder=tk.StringVar()
        self.status=tk.StringVar(value="Local only  •  Metadata scan; no file content read")
        self.summary=tk.StringVar(value="CHOOSE A FOLDER")
        self.breadcrumb=tk.StringVar(value="Selected folder")
        self.detail_var=tk.StringVar(value="Click a rectangle or item for details; double-click directories to drill down.")
        self.filter=tk.StringVar(value="")
        self.event=None;self.result=None;self.results=queue.Queue();self.latest=None
        self.stack=[];self.node=None;self.visible=[];self.pending=None;self.canvas_nodes={}
        root.title("FolderTreemap");root.geometry("1180x760");root.minsize(890,560)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="FOLDERTREEMAP",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="See where your storage goes.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="A static, metadata-only size map. Rectangles represent logical file bytes.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        row=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));row.pack(fill="x")
        self.folder_entry=ttk.Entry(row,textvariable=self.folder);self.folder_entry.pack(side="left",fill="x",expand=True,pady=2,ipady=4)
        self.folder_button=ttk.Button(row,text="Choose folder…",command=self.pick);self.folder_button.pack(side="left",padx=(6,0))
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.start=ttk.Button(toolbar,text="Scan folder",command=self.run,style="Accent.TButton");self.start.pack(side="left",padx=(0,5))
        self.stop=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.stop.pack(side="left",padx=(0,5))
        self.export=ttk.Button(toolbar,text="Save JSON report",command=self.save,state="disabled");self.export.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        nav=ttk.Frame(frame);nav.pack(fill="x",pady=(0,6))
        self.up=ttk.Button(nav,text="↑ Up",command=self.go_up,state="disabled");self.up.pack(side="left",padx=(0,8))
        ttk.Label(nav,textvariable=self.breadcrumb,style="Muted.TLabel").pack(side="left",fill="x",expand=True)
        split=ttk.Panedwindow(frame,orient="horizontal");split.pack(fill="both",expand=True)
        map_panel=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(map_panel,weight=4)
        ttk.Label(map_panel,text="LOGICAL SIZE MAP",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.canvas=tk.Canvas(map_panel,background="#0e131b",highlightthickness=0,width=600,height=350)
        self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda _:self.schedule())
        self.canvas.bind("<Button-1>",self.tile_select);self.canvas.bind("<Double-Button-1>",self.tile_open)
        self.canvas.create_text(150,120,text="No folder scanned",fill=MUTED,font=("Segoe UI",13))
        side=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(side,weight=2)
        ttk.Label(side,text="ITEMS",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        ttk.Entry(side,textvariable=self.filter).pack(fill="x",pady=(0,5));self.filter.trace_add("write",lambda *_:self.populate())
        listing=ttk.Frame(side,style="Card.TFrame");listing.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(listing,show="headings",columns=("name","size"),height=7)
        self.tree.heading("name",text="Name / kind");self.tree.column("name",width=175,minwidth=100)
        self.tree.heading("size",text="Logical size");self.tree.column("size",width=110,minwidth=80)
        scroll=ttk.Scrollbar(listing,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.bind("<<TreeviewSelect>>",self.list_select);self.tree.bind("<Double-Button-1>",self.list_open)
        self.list_note=ttk.Label(side,text="Largest 300 items shown; search filters all immediate children.",style="Card.TLabel",wraplength=310);self.list_note.pack(anchor="w",pady=(4,6))
        ttk.Label(side,text="EXTENSION GROUPS",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        self.legend=ttk.Frame(side,style="Card.TFrame");self.legend.pack(fill="x")
        detail=ttk.Frame(frame,style="Card.TFrame",padding=(10,7));detail.pack(fill="x",pady=(8,0))
        ttk.Label(detail,textvariable=self.detail_var,style="Card.TLabel",wraplength=1100,justify="left").pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        root.protocol("WM_DELETE_WINDOW",self.close)
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def pick(self):
        path=filedialog.askdirectory()
        if path:self.folder.set(path)
    def run(self):
        if not self.folder.get():messagebox.showwarning("FolderTreemap","Choose a directory");return
        target=Path(self.folder.get());self.event=threading.Event();event=self.event;self.latest=None
        self.result=None;self.node=None;self.stack=[]
        self.folder_entry.configure(state="disabled");self.folder_button.configure(state="disabled")
        self.export.configure(state="disabled");self.up.configure(state="disabled");self.start.configure(state="disabled");self.stop.configure(state="normal");self.progress.start(12)
        self.summary.set("SCAN IN PROGRESS");self.canvas.delete("all");self.tree.delete(*self.tree.get_children())
        self.detail_var.set("Enumerating file metadata. No file contents are opened or read.")
        def worker():
            try:self.results.put((True,scan(target,event,lambda n,size:setattr(self,"latest",(n,size)))))
            except Exception as exc:self.results.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        if self.latest:
            n,size=self.latest;self.status.set(f"{n:,} entries observed • {human(size)} logical bytes")
        try:ok,item=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.start.configure(state="normal");self.stop.configure(state="disabled")
        self.folder_entry.configure(state="normal");self.folder_button.configure(state="normal")
        if not ok:self.status.set(item);self.summary.set("SCAN NOT COMPLETE");self.detail_var.set(item);return
        self.result=item;self.node=item.root;self.stack=[];self.export.configure(state="normal")
        self.summary.set(f"{'COMPLETE' if item.complete else 'PARTIAL'}  |  {human(item.root.logical)} LOGICAL  |  {human(item.root.allocated)} ALLOCATED  |  {item.root.files:,} FILE ENTRIES")
        self.refresh();self.status.set(f"{item.issue_count} issues recorded • Static snapshot; allocation isn't unique disk usage")
    def schedule(self):
        if self.node is None:return
        if self.pending is not None:self.root.after_cancel(self.pending)
        self.pending=self.root.after(80,self.redraw)
    def redraw(self):
        self.pending=None
        if self.node is None:return
        self.canvas.delete("all");self.canvas_nodes={}
        w=max(1,self.canvas.winfo_width());h=max(1,self.canvas.winfo_height())
        tiles=squarify(self.node.children,float(w),float(h))
        if not tiles:
            self.canvas.create_text(w/2,h/2,text="No positive logical file sizes\nUse the item list for zero-byte/skipped entries.",fill=MUTED,justify="center",font=("Segoe UI",12));return
        for index,tile in enumerate(tiles):
            node,r=tile.node,tile.rect
            x0,y0=r.x,r.y;x1,y1=r.x+r.w,r.y+r.h
            color=COLORS.get(node.kind if node.kind in ("directory","group") else node.category or "Other",COLORS["Other"])
            tag=f"tile{index}"
            self.canvas.create_rectangle(x0+0.5,y0+0.5,max(x0+0.5,x1-0.5),max(y0+0.5,y1-0.5),fill=color,outline=BG,width=1,tags=(tag,))
            self.canvas_nodes[tag]=node
            if r.w>65 and r.h>35:
                label=clean_path(node.name)
                limit=max(5,int(r.w/8))
                if len(label)>limit:label=label[:max(1,limit-1)]+"…"
                self.canvas.create_text(x0+7,y0+7,anchor="nw",text=label,fill="#ffffff",font=("Segoe UI",10,"bold"),tags=(tag,))
                if r.h>55:self.canvas.create_text(x0+7,y0+26,anchor="nw",text=human(node.logical),fill="#dbe8f6",font=("Segoe UI",9),tags=(tag,))
    def node_at(self,x,y):
        ids=self.canvas.find_overlapping(x,y,x,y)
        for i in reversed(ids):
            for tag in self.canvas.gettags(i):
                if tag in self.canvas_nodes:return self.canvas_nodes[tag]
        return None
    def tile_select(self,e):
        node=self.node_at(e.x,e.y)
        if node:self.describe_node(node)
    def tile_open(self,e):
        node=self.node_at(e.x,e.y)
        if node:self.drill(node)
    def populate(self):
        if self.node is None:return
        self.tree.delete(*self.tree.get_children())
        term=self.filter.get().casefold()
        children=sorted(self.node.children,key=lambda n:(-n.logical,n.name.casefold()))
        if term:children=[n for n in children if term in n.name.casefold()]
        self.visible=children[:300]
        for i,n in enumerate(self.visible):
            prefix="▸ " if n.kind in ("directory","group") else ""
            self.tree.insert("","end",iid=str(i),values=(prefix+clean_path(n.name),human(n.logical)))
        self.list_note.configure(text=f"{len(self.visible)} of {len(children):,} immediate items • Double-click a folder")
    def list_select(self,_=None):
        sel=self.tree.selection()
        if sel:self.describe_node(self.visible[int(sel[0])])
    def list_open(self,_=None):
        sel=self.tree.selection()
        if sel:self.drill(self.visible[int(sel[0])])
    def describe_node(self,node):
        self.detail_var.set(f"{clean_path(node.path)}\n{node.kind} • Logical {human(node.logical)} • Allocated {human(node.allocated)} • {node.files:,} files • {node.status}")
    def drill(self,node):
        if node.kind not in ("directory","group"):
            self.describe_node(node);return
        self.stack.append(self.node);self.node=node;self.filter.set("");self.refresh()
    def go_up(self):
        if self.stack:
            self.node=self.stack.pop();self.filter.set("");self.refresh()
    def refresh(self):
        if self.node is None:return
        self.up.configure(state="normal" if self.stack else "disabled")
        self.breadcrumb.set("Selected folder / "+clean_path(self.node.path) if self.node.path!="." else "Selected folder")
        self.populate();self.redraw();self.describe_node(self.node)
        for item in self.legend.winfo_children():item.destroy()
        totals=subtree_categories(self.node)
        for category,value in list(totals.items())[:9]:
            row=ttk.Frame(self.legend,style="Card.TFrame");row.pack(fill="x",pady=1)
            swatch=tk.Label(row,background=COLORS.get(category,COLORS["Other"]),width=2);swatch.pack(side="left",padx=(0,5))
            ttk.Label(row,text=category,style="Card.TLabel").pack(side="left")
            ttk.Label(row,text=human(value),style="Card.TLabel").pack(side="right")
    def cancel(self):
        if self.event is not None:self.event.set();self.stop.configure(state="disabled");self.status.set("Cancelling…")
    def close(self):
        if self.event is not None:self.cancel()
        self.root.destroy()
    def save(self):
        if self.result is None:return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_new(self.result.report(),Path(path));self.status.set("Report saved locally; review relative filenames before sharing")
            except Exception as exc:messagebox.showerror("FolderTreemap",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
