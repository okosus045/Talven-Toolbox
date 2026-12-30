import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .core import empty, read, save, updated, search, labels
BG="#131820"; PANEL="#1a222e"; TEXT="#eef4fb"; MUTED="#95a7be"; ACCENT="#2d79dc"; BORDER="#33445b"

class App:
    def __init__(self,root):
        self.root=root;root.title("BoxIndex");root.geometry("1060x720");root.minsize(890,650);root.configure(bg=BG)
        s=ttk.Style(root);s.theme_use("clam");s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("TEntry",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT);s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT)
        s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=32);s.configure("Treeview.Heading",background=BORDER,foreground=TEXT);s.map("Treeview",background=[("selected",ACCENT)])
        s.configure("Accent.TButton",background=ACCENT,foreground=TEXT,padding=8);s.configure("TButton",background=PANEL,padding=6)
        main=ttk.Frame(root,padding=20);main.pack(fill="both",expand=True)
        ttk.Label(main,text="BoxIndex",font=("Segoe UI",28,"bold")).pack(anchor="w")
        ttk.Label(main,text="HOUSEHOLD INVENTORY   /   Versioned local records",foreground=MUTED).pack(anchor="w",pady=(0,12))
        bar=ttk.Frame(main);bar.pack(fill="x")
        for label,action in (("New inventory",self.new),("Open JSON",self.open),("Save new version",self.save),("Export box labels",self.labels)):
            ttk.Button(bar,text=label,command=action,style="Accent.TButton" if label=="Save new version" else "TButton").pack(side="left",padx=(0,7))
        self.stats=ttk.Label(main,text="",font=("Segoe UI",15,"bold"));self.stats.pack(anchor="w",pady=12)
        body=ttk.Frame(main);body.pack(fill="both",expand=True);left=ttk.Frame(body);left.pack(side="left",fill="both",expand=True,padx=(0,15));right=ttk.Frame(body,padding=12);right.pack(side="right",fill="y")
        self.query=tk.StringVar()
        row=ttk.Frame(left);row.pack(fill="x",pady=(0,7))
        ttk.Label(row,text="Search").pack(side="left",padx=(0,8));ttk.Entry(row,textvariable=self.query).pack(side="left",fill="x",expand=True)
        self.tree=ttk.Treeview(left,columns=("id","name","qty","category","box"),show="headings",selectmode="browse")
        for key,title,width in (("id","Item ID",95),("name","Name",170),("qty","Qty",55),("category","Category",110),("box","Box",90)):
            self.tree.heading(key,text=title);self.tree.column(key,width=width)
        scroll=ttk.Scrollbar(left,orient="vertical",command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");self.tree.pack(fill="both",expand=True)
        ttk.Label(right,text="Box identifiers",font=("Segoe UI",13,"bold")).pack(anchor="w",pady=(0,5))
        self.boxid=tk.StringVar();ttk.Entry(right,textvariable=self.boxid,width=30).pack(fill="x")
        ttk.Button(right,text="Add box",command=self.addbox).pack(fill="x",pady=5)
        ttk.Label(right,text="Item details",font=("Segoe UI",13,"bold")).pack(anchor="w",pady=(16,5))
        self.fields={k:tk.StringVar() for k in ("id","name","qty","category","box")}
        for key,title in (("id","Item identifier (unique)"),("name","Name"),("qty","Quantity"),("category","Category"),("box","Box")):
            ttk.Label(right,text=title,foreground=MUTED).pack(anchor="w")
            if key=="box":
                self.combo=ttk.Combobox(right,textvariable=self.fields[key],state="readonly",width=28);self.combo.pack(fill="x",pady=(0,7))
            else:ttk.Entry(right,textvariable=self.fields[key],width=30).pack(fill="x",pady=(0,7))
        ttk.Button(right,text="Add / update by item ID",command=self.additem,style="Accent.TButton").pack(fill="x",pady=5)
        ttk.Button(right,text="Clear item form",command=self.clear).pack(fill="x")
        self.status=ttk.Label(main,text="",foreground=MUTED);self.status.pack(anchor="w",pady=8)
        self.data=None;self.dirty=False;self.fields["qty"].set("1")
        self.query.trace_add("write",lambda *_: self.refresh())
        self.tree.bind("<<TreeviewSelect>>",self.select)
        root.protocol("WM_DELETE_WINDOW",self.close)
        self.refresh()
    def confirm(self):
        return not self.dirty or messagebox.askyesno("Unsaved inventory","Discard unsaved changes?")
    def close(self):
        if self.confirm():self.root.destroy()
    def need(self):
        if self.data is None:
            messagebox.showinfo("Inventory","Create a new inventory or open an existing JSON file first.");return False
        return True
    def new(self):
        if self.confirm():
            self.data=empty();self.dirty=True;self.clear();self.refresh();self.status.configure(text="New inventory in memory. Save to a new filename.")
    def open(self):
        if not self.confirm():return
        path=filedialog.askopenfilename(filetypes=[("JSON inventory","*.json")])
        if not path:return
        try:d=read(path)
        except (ValueError,OSError) as exc:messagebox.showerror("Open failed",str(exc));return
        self.data=d;self.dirty=False;self.clear();self.refresh();self.status.configure(text="Inventory opened.")
    def save(self):
        if not self.need():return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON inventory","*.json")])
        if not path:return
        try:save(path,self.data)
        except (ValueError,OSError) as exc:messagebox.showerror("Save failed; use a new filename",str(exc));return
        self.dirty=False;self.refresh();self.status.configure(text="Saved new version. Prior files unchanged.")
    def labels(self):
        if not self.need():return
        path=filedialog.asksaveasfilename(defaultextension=".svg",filetypes=[("SVG labels","*.svg")])
        if not path:return
        try:labels(path,self.data)
        except (ValueError,OSError) as exc:messagebox.showerror("Export failed",str(exc));return
        self.status.configure(text="SVG labels saved: only box identifiers.")
    def addbox(self):
        if not self.need():return
        try:self.data=updated(self.data,box=self.boxid.get())
        except ValueError as exc:messagebox.showerror("Invalid box",str(exc));return
        self.fields["box"].set(self.boxid.get());self.boxid.set("");self.dirty=True;self.refresh()
    def additem(self):
        if not self.need():return
        item={k:v.get() for k,v in self.fields.items()}
        try:
            item["qty"]=int(item["qty"])
            self.data=updated(self.data,item=item)
        except ValueError as exc:messagebox.showerror("Invalid item",str(exc));return
        self.dirty=True;self.refresh()
    def clear(self):
        for k,v in self.fields.items():v.set("1" if k=="qty" else "")
    def select(self,_):
        selected=self.tree.selection()
        if selected and self.data:
            for r in self.data["items"]:
                if r["id"]==selected[0]:
                    for k,v in self.fields.items():v.set(str(r[k]))
                    break
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        if self.data is None:
            self.stats.configure(text="No inventory selected");self.combo.configure(values=[]);return
        matches=search(self.data,self.query.get())
        self.combo.configure(values=self.data["boxes"])
        self.stats.configure(text=f"{len(self.data['boxes'])} boxes  •  {len(self.data['items'])} item records  •  {sum(r['qty'] for r in self.data['items'])} units" + ("  •  UNSAVED" if self.dirty else ""))
        for r in matches:self.tree.insert("","end",iid=r["id"],values=tuple(r[k] for k in ("id","name","qty","category","box")))
        self.status.configure(text=f"{len(matches)} matching records. Saves always create a new file.")

def launch():
    root=tk.Tk();App(root);root.mainloop()
