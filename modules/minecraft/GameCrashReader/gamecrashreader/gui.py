"""Native Tk log marker browser."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .core import analyze,read_log
BG="#111820"; PANEL="#1b2834"; FG="#dce8f3"; ACCENT="#8fdad2"

def run():
    root=tk.Tk(); root.title("GameCrashReader | Minecraft"); root.geometry("1000x675"); root.minsize(720,550); root.configure(bg=BG)
    style=ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame",background=BG); style.configure("TLabel",background=BG,foreground=FG,font=("Segoe UI",10))
    style.configure("TButton",background=PANEL,foreground=FG,padding=(14,8),font=("Segoe UI",10),borderwidth=0)
    style.map("TButton",background=[("active","#31485b")])
    style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=35,borderwidth=0)
    style.configure("Treeview.Heading",background="#283c4c",foreground=FG,font=("Segoe UI",10,"bold"),padding=5)
    style.map("Treeview",background=[("selected","#355465")])
    body=ttk.Frame(root,padding=20); body.pack(fill="both",expand=True)
    tk.Label(body,text="GameCrashReader",bg=BG,fg=FG,font=("Segoe UI",24,"bold")).pack(anchor="w")
    tk.Label(body,text="MINECRAFT JAVA / FABRIC     •     LOCAL DIAGNOSTICS",bg=BG,fg=ACCENT,font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(0,12))
    ttk.Label(body,text="Select a local crash report or latest.log. Match known failure markers, not identities or filenames.").pack(anchor="w")
    toolbar=ttk.Frame(body); toolbar.pack(fill="x",pady=12)
    status=tk.StringVar(value="Select a crash report to begin")
    tk.Label(body,textvariable=status,bg=BG,fg=ACCENT,font=("Segoe UI",12,"bold")).pack(anchor="w",pady=(4,9))
    table=ttk.Frame(body); table.pack(fill="both",expand=True)
    tree=ttk.Treeview(table,columns=("line","category","context"),show="headings",height=10)
    for k,t,w in (("line","Line",65),("category","Category",155),("context","Redacted context",500)):
        tree.heading(k,text=t); tree.column(k,width=w,minwidth=40,stretch=k=="context")
    tree.pack(side="left",fill="both",expand=True)
    sb=ttk.Scrollbar(table,command=tree.yview); sb.pack(side="right",fill="y"); tree.configure(yscrollcommand=sb.set)
    detail=tk.StringVar(value="Select a finding to view recommended next steps.")
    tk.Label(body,text="Suggested next step",bg=BG,fg=ACCENT,font=("Segoe UI",11,"bold")).pack(anchor="w",pady=(12,3))
    tk.Label(body,textvariable=detail,bg=PANEL,fg=FG,justify="left",anchor="w",wraplength=640,padx=12,pady=12).pack(fill="x")
    ttk.Label(body,text="Evidence only. No changes to mods, launcher, settings or worlds. Reports omit raw lines.").pack(anchor="w",pady=(9,0))
    result=None; q=queue.Queue(); generation=0
    def load():
        nonlocal result,generation
        path=filedialog.askopenfilename(title="Open local crash report",filetypes=[("Minecraft text logs","*.log *.txt"),("All files","*.*")])
        if not path: return
        openbtn.state(["disabled"]); generation+=1; tag=generation; result=None; tree.delete(*tree.get_children()); copybtn.state(["disabled"]); detail.set("Reading selected text…"); status.set("Scanning locally…")
        def worker():
            try: q.put((tag,analyze(read_log(path)),None))
            except ValueError as exc: q.put((tag,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def poll():
        nonlocal result
        try:
            while True:
                tag,report,error=q.get_nowait()
                if tag!=generation: continue
                openbtn.state(["!disabled"])
                if error: status.set("Unable to read selected input"); detail.set(error); messagebox.showwarning("GameCrashReader",error); continue
                result=report
                for i,f in enumerate(result["findings"]): tree.insert("","end",iid=str(i),values=(f["line"],f["category"],f["context"]))
                status.set(f"{report['findings_count']} markers • {len(report['category_counts'])} categories • {report['line_count']} lines • {report['omitted_findings']} omitted")
                detail.set("Select a finding to see suggested checks." if report["findings_count"] else "No known markers found. Review the original log locally; this does not prove a healthy profile.")
                copybtn.state(["!disabled"])
        except queue.Empty: pass
        root.after(100,poll)
    def selected(_=None):
        if result is not None and tree.selection(): detail.set(result["findings"][int(tree.selection()[0])]["next_step"])
    def copy_report():
        if result is not None:
            root.clipboard_clear(); root.clipboard_append(json.dumps(result,ensure_ascii=True,indent=2))
    openbtn=ttk.Button(toolbar,text="Open report…",command=load); openbtn.pack(side="left")
    copybtn=ttk.Button(toolbar,text="Copy redacted report",command=copy_report); copybtn.pack(side="right"); copybtn.state(["disabled"])
    tree.bind("<<TreeviewSelect>>",selected); root.after(100,poll); root.mainloop()
