"""Native static PE inspector. No image loading or execution."""
import queue
import threading
from .core import diagnose,write_report,Cancelled

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("AppCompatDoctor");app.geometry("950x670");app.minsize(630,520);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="AppCompatDoctor",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  STATIC ONLY")
    status_label=ttk.Label(head,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Windows PE architecture + import clues • no app execution or DLL loading",foreground=MUTED).pack(anchor="w",pady=(0,12))
    selector=ttk.Frame(shell);selector.pack(fill="x")
    selected=tk.StringVar(value="Select a local PE image (.exe/.dll)")
    folder=tk.StringVar(value="Optional target directory not selected")
    ttk.Label(selector,textvariable=selected,wraplength=550).grid(row=0,column=0,sticky="w",pady=2)
    image_btn=ttk.Button(selector,text="Choose image",command=lambda:choose_image());image_btn.grid(row=0,column=1,sticky="e",pady=2)
    ttk.Label(selector,textvariable=folder,wraplength=550).grid(row=1,column=0,sticky="w",pady=2)
    target_btn=ttk.Button(selector,text="Choose target folder",command=lambda:choose_target());target_btn.grid(row=1,column=1,sticky="e",pady=2)
    selector.columnconfigure(0,weight=1)
    cards=ttk.Frame(shell);cards.pack(fill="x",pady=(12,8))
    arch=tk.StringVar(value="—");subsystem=tk.StringVar(value="—");imports=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("ARCHITECTURE",arch,TEAL),("SUBSYSTEM",subsystem,"#88bffc"),("DIRECT IMPORTS",imports,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",17,"bold")).pack(anchor="w")
    buttons=ttk.Frame(shell);buttons.pack(fill="x",pady=(4,9))
    start_btn=ttk.Button(buttons,text="Inspect static metadata",style="Primary.TButton",command=lambda:start());start_btn.pack(side="left",padx=(0,7))
    cancel_btn=ttk.Button(buttons,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="left",padx=(0,7))
    clear_btn=ttk.Button(buttons,text="Clear target",command=lambda:clear_target());clear_btn.pack(side="left")
    export_btn=ttk.Button(buttons,text="Export JSON",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    tablepane=ttk.Frame(shell);tablepane.pack(fill="both",expand=True)
    table=ttk.Treeview(tablepane,columns=("name","type","status","arch"),show="headings",height=10)
    for col,name,w in (("name","IMPORT NAME",180),("type","TABLE",90),("status","LOCAL CANDIDATE",240),("arch","MACHINE",100)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=60,stretch=col in ("name","status"))
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(tablepane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);tablepane.rowconfigure(0,weight=1);tablepane.columnconfigure(0,weight=1)
    output=tk.Text(shell,height=7,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",wrap="word",padx=12,pady=9,font=("Consolas",10))
    output.pack(fill="x",pady=(8,0))
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Select a PE file and optionally a target folder. Only file metadata is read. Missing local candidates are not proof that Windows cannot resolve a dependency.")
    footer=tk.StringVar(value="No DLL execution, injection, download or modification.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"image":None,"target":None,"report":None,"event":None,"busy":False,"runid":0}
    updates=queue.Queue()
    def invalidate():
        state["report"]=None;export_btn.configure(state="disabled");table.delete(*table.get_children())
        arch.set("—");subsystem.set("—");imports.set("—")
    def choose_image():
        path=filedialog.askopenfilename(filetypes=[("Windows PE","*.exe *.dll"),("All files","*.*")])
        if path:state["image"]=path;selected.set(path);invalidate()
    def choose_target():
        path=filedialog.askdirectory()
        if path:state["target"]=path;folder.set(path);invalidate()
    def clear_target():
        state["target"]=None;folder.set("Optional target directory not selected");invalidate()
    def controls():
        active=state["busy"];s="disabled" if active else "normal"
        for btn in (image_btn,target_btn,clear_btn,start_btn):btn.configure(state=s)
        cancel_btn.configure(state="normal" if active else "disabled")
        export_btn.configure(state="normal" if not active and state["report"] else "disabled")
    def start():
        if not state["image"]:
            messagebox.showwarning("No image","Choose a local PE image.");return
        state["busy"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];image=state["image"];target=state["target"];controls()
        status.set("●  INSPECTING");status_label.configure(foreground=TEAL);footer.set("Reading selected files only…")
        def worker():
            try:updates.put((rid,diagnose(image,target,cancel=event.is_set),None))
            except Cancelled:updates.put((rid,None,"cancelled"))
            except Exception as exc:updates.put((rid,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["event"]:state["event"].set()
        status.set("●  STOPPING");status_label.configure(foreground=AMBER);cancel_btn.configure(state="disabled")
    def save():
        if not state["report"]:return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if path:
            try:write_report(state["report"],path)
            except OSError as exc:messagebox.showerror("Export failed",str(exc))
            else:footer.set("Saved local report without absolute paths.")
    def pulse():
        try:rid,result,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                state["busy"]=False
                if error:
                    status.set("●  CANCELLED" if error=="cancelled" else "●  ERROR");status_label.configure(foreground=AMBER);footer.set(error)
                else:
                    state["report"]=result;m=result["metadata"]
                    arch.set(m["architecture"]+" / "+m["pe_type"]);subsystem.set(m["subsystem"]);imports.set(str(len(result["dependencies"])))
                    table.delete(*table.get_children())
                    for d in result["dependencies"]:
                        table.insert("","end",values=(d["name"],", ".join(d["kinds"]),d["status"],d["candidate_architecture"] or "—"))
                    show("\n".join(result["warnings"][:100]+result["notes"]))
                    status.set("●  CHECKED");status_label.configure(foreground=TEAL)
                    footer.set("Import coverage: "+("complete" if result["imports_complete"] else "INCOMPLETE")+" • Runtime loading unresolved")
                controls()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop();return 0
