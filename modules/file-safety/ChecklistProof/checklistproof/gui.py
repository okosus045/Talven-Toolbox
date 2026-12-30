"""Native checklist evidence and manual review toggles."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .core import load,audit,save_new,validate

BG="#131a22";PANEL="#1b2834";FG="#dce8f3";ACCENT="#8fdad2"
def run():
    root=tk.Tk();root.title("ChecklistProof — Delivery readiness");root.geometry("1040x715");root.minsize(720,550);root.configure(bg=BG)
    style=ttk.Style(root);style.theme_use("clam")
    style.configure("TFrame",background=BG);style.configure("TLabel",background=BG,foreground=FG,font=("Segoe UI",10))
    style.configure("TButton",background=PANEL,foreground=FG,padding=(11,7),font=("Segoe UI",10),borderwidth=0)
    style.map("TButton",background=[("active","#31485b")])
    style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=30,borderwidth=0)
    style.configure("Treeview.Heading",background="#283c4c",foreground=FG,font=("Segoe UI",10,"bold"),padding=5)
    style.map("Treeview",background=[("selected","#355465")])
    style.configure("TNotebook",background=BG,borderwidth=0);style.configure("TNotebook.Tab",background=PANEL,foreground=FG,padding=(10,6));style.map("TNotebook.Tab",background=[("selected","#355465")])
    body=ttk.Frame(root,padding=18);body.pack(fill="both",expand=True)
    tk.Label(body,text="ChecklistProof",bg=BG,fg=FG,font=("Segoe UI",24,"bold")).pack(anchor="w")
    tk.Label(body,text="EXPECTED FILES  /  DELIVERY EVIDENCE  /  LOCAL ONLY",bg=BG,fg=ACCENT,font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(0,12))
    ttk.Label(body,text="Load a JSON requirements list, select a folder, and compare. No files are modified.").pack(anchor="w")
    toolbar=ttk.Frame(body);toolbar.pack(fill="x",pady=12)
    status=tk.StringVar(value="Load a checklist to begin")
    tk.Label(body,textvariable=status,bg=BG,fg=ACCENT,font=("Segoe UI",11,"bold"),wraplength=730,justify="left").pack(anchor="w",pady=(0,8))
    tabs=ttk.Notebook(body);tabs.pack(fill="both",expand=True)
    ftab=ttk.Frame(tabs);mtab=ttk.Frame(tabs);tabs.add(ftab,text="File evidence");tabs.add(mtab,text="Manual checks")
    tree=ttk.Treeview(ftab,columns=("path","status","reason"),show="headings")
    for k,t,w in (("path","Relative file",390),("status","Evidence",155),("reason","Reason",220)):
        tree.heading(k,text=t);tree.column(k,width=w,minwidth=60,stretch=k=="path")
    tree.tag_configure("missing",foreground="#ffab98");tree.tag_configure("hash-mismatch",foreground="#ffab98");tree.tag_configure("unknown",foreground="#ffd38d")
    tree.pack(side="left",fill="both",expand=True)
    sb=ttk.Scrollbar(ftab,command=tree.yview);sb.pack(side="right",fill="y");tree.configure(yscrollcommand=sb.set)
    manualtree=ttk.Treeview(mtab,columns=("checked","item"),show="headings")
    manualtree.heading("checked",text="State");manualtree.column("checked",width=100,stretch=False)
    manualtree.heading("item",text="Manual requirement");manualtree.column("item",width=480)
    manualtree.pack(fill="both",expand=True)
    footer=ttk.Frame(mtab);footer.pack(fill="x",pady=6)
    note=tk.StringVar(value="Manual checks are self-attested, not automatically verified.")
    ttk.Label(body,textvariable=note,wraplength=700).pack(anchor="w",pady=(9,0))
    data=None;folder=None;result=None;q=queue.Queue();generation=0
    def invalidate():
        nonlocal result
        result=None;tree.delete(*tree.get_children());reportbtn.state(["disabled"])
    def refresh_manual():
        manualtree.delete(*manualtree.get_children())
        if data:
            for i,item in enumerate(data["manual"]):
                manualtree.insert("","end",iid=str(i),values=("Checked" if item["checked"] else "Open",item["text"]))
    def load_list():
        nonlocal data
        path=filedialog.askopenfilename(title="Open checklist",filetypes=[("JSON","*.json")])
        if not path:return
        try:new=load(path)
        except ValueError as exc:messagebox.showwarning("ChecklistProof",str(exc));return
        data=new;invalidate();refresh_manual();savebtn.state(["!disabled"])
        status.set(f"Loaded {len(data['files'])} file requirements and {len(data['manual'])} manual items")
        if folder:scanbtn.state(["!disabled"])
    def choose_folder():
        nonlocal folder
        path=filedialog.askdirectory(title="Choose folder to inspect")
        if not path:return
        folder=path;invalidate();status.set("Folder selected • run verification")
        if data:scanbtn.state(["!disabled"])
    def scan():
        nonlocal generation
        if data is None or folder is None:return
        invalidate();generation+=1;tag=generation;snapshot=validate(data);selected=folder
        for b in (openbtn,folderbtn,scanbtn):b.state(["disabled"])
        status.set("Inspecting selected folder…")
        def worker():
            try:q.put((tag,audit(selected,snapshot),None))
            except ValueError as exc:q.put((tag,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def fill(rows,index=0):
        if result is None or rows is not result["files"]:return
        end=min(index+250,len(rows))
        for row in rows[index:end]:
            tree.insert("","end",values=(row["path"],row["status"],row.get("reason","")),tags=(row["status"],))
        if end<len(rows):root.after(1,lambda:fill(rows,end))
    def poll():
        nonlocal result
        try:
            while True:
                tag,report,error=q.get_nowait()
                if tag!=generation:continue
                for b in (openbtn,folderbtn,scanbtn):b.state(["!disabled"])
                if error:status.set(error);continue
                result=report
                status.set(" • ".join(f"{k}: {v}" for k,v in report["counts"].items()) or "No file evidence")
                note.set("Inventory complete." if report["inventory_complete"] else "Inventory incomplete — unseen expected files are unknown, not missing.")
                reportbtn.state(["!disabled"]);fill(result["files"])
        except queue.Empty:pass
        root.after(100,poll)
    def toggle(value):
        if data and manualtree.selection():
            for idx in manualtree.selection():
                item=data["manual"][int(idx)];item["checked"]=value
                manualtree.item(idx,values=("Checked" if value else "Open",item["text"]))
    def export(kind):
        if data is None or (kind=="report" and result is None):return
        path=filedialog.asksaveasfilename(title="Save new "+kind,defaultextension=".json",filetypes=[("JSON","*.json")])
        if not path:return
        if not path.lower().endswith(".json"):messagebox.showwarning("ChecklistProof","Choose a .json filename");return
        content=validate(data) if kind=="checklist" else dict(result,manual=validate(data)["manual"])
        try:save_new(path,content)
        except ValueError as exc:messagebox.showwarning("ChecklistProof",str(exc));return
        messagebox.showinfo("ChecklistProof","Saved new JSON. Original checklist and folder unchanged.")
    openbtn=ttk.Button(toolbar,text="Open checklist…",command=load_list);openbtn.pack(side="left")
    folderbtn=ttk.Button(toolbar,text="Choose folder…",command=choose_folder);folderbtn.pack(side="left",padx=5)
    scanbtn=ttk.Button(toolbar,text="Verify",command=scan);scanbtn.pack(side="left");scanbtn.state(["disabled"])
    savebtn=ttk.Button(toolbar,text="Save checklist…",command=lambda:export("checklist"));savebtn.pack(side="right");savebtn.state(["disabled"])
    reportbtn=ttk.Button(toolbar,text="Save report…",command=lambda:export("report"));reportbtn.pack(side="right",padx=5);reportbtn.state(["disabled"])
    ttk.Button(footer,text="Mark checked",command=lambda:toggle(True)).pack(side="left")
    ttk.Button(footer,text="Mark open",command=lambda:toggle(False)).pack(side="left",padx=5)
    root.after(100,poll);root.mainloop()
