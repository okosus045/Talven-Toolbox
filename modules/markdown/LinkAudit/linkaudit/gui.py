"""Native local link auditor; bounded cancellable worker, no browser/network."""
import queue
import threading
from .core import audit,redacted,write_report,Cancelled

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"; RED="#f18f8f"

def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("LinkAudit");app.geometry("950x670");app.minsize(630,500);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TCheckbutton",background=BG,foreground=TEXT)
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    top=ttk.Frame(shell);top.pack(fill="x")
    ttk.Label(top,text="LinkAudit",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  OFFLINE")
    status_label=ttk.Label(top,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Markdown + HTML • local relative links • external URLs never fetched",foreground=MUTED).pack(anchor="w",pady=(0,12))
    selector=ttk.Frame(shell);selector.pack(fill="x")
    chosen=tk.StringVar(value="Choose a local documentation directory…")
    ttk.Label(selector,textvariable=chosen,wraplength=620).pack(side="left",fill="x",expand=True)
    choose_btn=ttk.Button(selector,text="Choose folder",command=lambda:choose());choose_btn.pack(side="right")
    cards=ttk.Frame(shell);cards.pack(fill="x",pady=(12,8))
    docs=tk.StringVar(value="—");errors=tk.StringVar(value="—");unchecked=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("DOCUMENTS",docs,TEAL),("ERROR LINKS",errors,RED),("UNCHECKED",unchecked,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    opts=ttk.Frame(shell);opts.pack(fill="x",pady=6)
    site=tk.BooleanVar(value=False);hide_good=tk.BooleanVar(value=True);privacy=tk.BooleanVar(value=True)
    ttk.Checkbutton(opts,text="Treat /path as site root",variable=site).pack(side="left")
    ttk.Checkbutton(opts,text="Issues only",variable=hide_good,command=lambda:populate()).pack(side="left",padx=10)
    ttk.Checkbutton(opts,text="Redact export paths",variable=privacy).pack(side="right")
    buttons=ttk.Frame(shell);buttons.pack(fill="x",pady=(4,9))
    start_btn=ttk.Button(buttons,text="▶  Audit",style="Primary.TButton",command=lambda:start());start_btn.pack(side="left",padx=(0,7))
    cancel_btn=ttk.Button(buttons,text="■  Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="left")
    export_btn=ttk.Button(buttons,text="Export JSON",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    pane=ttk.Frame(shell);pane.pack(fill="both",expand=True)
    table=ttk.Treeview(pane,columns=("file","line","state","target"),show="headings",height=11)
    for col,name,w in (("file","DOCUMENT",240),("line","LINE",50),("state","RESULT",180),("target","LOCAL TARGET",250)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=50,stretch=col in ("file","target"))
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(pane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);pane.rowconfigure(0,weight=1);pane.columnconfigure(0,weight=1)
    footer=tk.StringVar(value="Select a trusted folder. No files are modified, no links are opened.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"root":None,"report":None,"active":False,"event":None,"runid":0}
    updates=queue.Queue()
    def choose():
        value=filedialog.askdirectory()
        if value:
            state["root"]=value;chosen.set(value);state["report"]=None;populate()
            docs.set("—");errors.set("—");unchecked.set("—");export_btn.configure(state="disabled")
    def start():
        if not state["root"]:
            messagebox.showwarning("No folder","Choose a trusted documentation folder.");return
        state["active"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];root=state["root"];mode=site.get()
        status.set("●  SCANNING");status_label.configure(foreground=TEAL);footer.set("Reading selected local documents…")
        start_btn.configure(state="disabled");choose_btn.configure(state="disabled");cancel_btn.configure(state="normal");export_btn.configure(state="disabled")
        def worker():
            try:updates.put((rid,audit(root,site_root=mode,cancel=event.is_set),None))
            except Cancelled:updates.put((rid,None,"cancelled"))
            except Exception as exc:updates.put((rid,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["event"]:state["event"].set()
        status.set("●  STOPPING");status_label.configure(foreground=AMBER);cancel_btn.configure(state="disabled")
    def populate():
        table.delete(*table.get_children())
        report=state["report"]
        if report is None:return
        visible=[r for r in report["records"] if not hide_good.get() or r["level"]!="ok"]
        for rec in visible[:3000]:
            table.insert("","end",values=(rec["source"],rec["line"],rec["status"],rec.get("target") or "—"))
        footer.set(f'{len(visible)} rows • showing up to 3000 • '+("INCOMPLETE / limits reached" if report["bounded"] else "scan finished")+
                   " • external links unchecked")
    def save():
        if state["report"] is None:return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if path:
            try:write_report(redacted(state["report"]) if privacy.get() else state["report"],path)
            except OSError as exc:messagebox.showerror("Export failed",str(exc))
            else:footer.set("Local report saved. Original documentation unchanged.")
    def pulse():
        try:rid,result,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                state["active"]=False;start_btn.configure(state="normal");choose_btn.configure(state="normal");cancel_btn.configure(state="disabled")
                if error:
                    status.set("●  CANCELLED" if error=="cancelled" else "●  ERROR");status_label.configure(foreground=AMBER);footer.set(error)
                    export_btn.configure(state="normal" if state["report"] else "disabled")
                else:
                    state["report"]=result
                    docs.set(str(result["documents"]));errors.set(str(sum(x["level"]=="error" for x in result["records"])))
                    unchecked.set(str(sum(x["level"]=="unchecked" for x in result["records"])))
                    status.set("●  FINISHED");status_label.configure(foreground=TEAL);export_btn.configure(state="normal")
                    populate()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop();return 0
