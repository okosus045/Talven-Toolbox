"""Native boot history viewer. Queries only documented fixed read-only sources."""
import queue
import threading
from .core import snapshot,compare,read_snapshot,describe,summary,write_report,fmt

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("BootDiary");app.geometry("900x690");app.minsize(630,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TSpinbox",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="BootDiary",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  READY")
    status_label=ttk.Label(head,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Read-only boot + shutdown timing evidence • no startup changes",foreground=MUTED).pack(anchor="w",pady=(0,12))
    cards=ttk.Frame(shell);cards.pack(fill="x")
    boot=tk.StringVar(value="—");shutdown=tk.StringVar(value="—");known=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("LATEST BOOT",boot,TEAL),("LATEST SHUTDOWN",shutdown,"#88bffc"),("KNOWN DURATIONS",known,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    row=ttk.Frame(shell);row.pack(fill="x",pady=(10,6))
    refresh_btn=ttk.Button(row,text="Read OS evidence",style="Primary.TButton",command=lambda:refresh());refresh_btn.pack(side="left",padx=(0,7))
    ttk.Label(row,text="Windows records").pack(side="left")
    count=tk.StringVar(value="30")
    ttk.Spinbox(row,from_=1,to=50,width=5,textvariable=count).pack(side="left",padx=(4,9))
    cancel_btn=ttk.Button(row,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="right")
    controls=ttk.Frame(shell);controls.pack(fill="x",pady=(0,8))
    base_btn=ttk.Button(controls,text="Use as before",command=lambda:baseline(),state="disabled");base_btn.pack(side="left",padx=(0,6))
    load_btn=ttk.Button(controls,text="Load before snapshot",command=lambda:load());load_btn.pack(side="left",padx=(0,6))
    compare_btn=ttk.Button(controls,text="Compare before/current",command=lambda:do_compare(),state="disabled");compare_btn.pack(side="left",padx=(0,6))
    export_btn=ttk.Button(controls,text="Save report",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    tablepane=ttk.Frame(shell);tablepane.pack(fill="both",expand=True)
    table=ttk.Treeview(tablepane,columns=("kind","time","duration","source"),show="headings",height=9)
    for col,name,w in (("kind","KIND",80),("time","UTC RECORD / START",220),("duration","DURATION",120),("source","SOURCE",200)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=60,stretch=col in ("time","source"))
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(tablepane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);tablepane.rowconfigure(0,weight=1);tablepane.columnconfigure(0,weight=1)
    output=tk.Text(shell,height=8,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",
                   wrap="word",padx=12,pady=9,font=("Consolas",10));output.pack(fill="x",pady=(8,0))
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Read OS-reported boot/shutdown evidence. Missing records are unknown, not zero. Save a snapshot, then compare it with a new one after a later boot.")
    footer=tk.StringVar(value="Windows: IDs 100/200 only. Linux: current boot only when systemd has data.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(7,0))
    state={"current":None,"baseline":None,"report":None,"busy":False,"event":None,"runid":0}
    updates=queue.Queue()
    def controls_state():
        active=state["busy"];refresh_btn.configure(state="disabled" if active else "normal")
        load_btn.configure(state="disabled" if active else "normal")
        cancel_btn.configure(state="normal" if active else "disabled")
        base_btn.configure(state="normal" if not active and state["current"] else "disabled")
        compare_btn.configure(state="normal" if not active and state["baseline"] and state["current"] else "disabled")
        export_btn.configure(state="normal" if not active and state["report"] else "disabled")
    def refresh():
        try:
            n=int(count.get())
            if not 1<=n<=50:raise ValueError()
        except ValueError:messagebox.showerror("Records","Choose 1–50.");return
        state["busy"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];controls_state()
        status.set("●  READING");status_label.configure(foreground=TEAL);footer.set("Reading bounded OS timing records…")
        def worker():
            try:updates.put((rid,snapshot(count=n,cancel=event.is_set),None))
            except Exception:updates.put((rid,None,"Could not collect evidence."))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["event"]:state["event"].set()
        state["runid"]+=1;state["busy"]=False;controls_state()
        status.set("●  CANCELLED");status_label.configure(foreground=AMBER);footer.set("Query cancelled. No settings changed.")
    def display(report):
        state["current"]=report;state["report"]=report
        a=summary(report,"boot");b=summary(report,"shutdown")
        boot.set(fmt(a["latest_ms"]));shutdown.set(fmt(b["latest_ms"]));known.set(str(a["known_durations"]+b["known_durations"]))
        table.delete(*table.get_children())
        for e in report["events"]:
            table.insert("","end",values=(e["kind"],e["recorded_utc"] or e["phase_start_utc"] or "unknown",fmt(e["duration_ms"]),e["source"]))
        show(describe(report))
    def baseline():
        if state["current"]:
            state["baseline"]=state["current"];state["report"]=state["baseline"];controls_state()
            footer.set("Current evidence set as before snapshot. Save report to retain across reboot.")
    def load():
        path=filedialog.askopenfilename(filetypes=[("BootDiary snapshot","*.json")])
        if path:
            try:state["baseline"]=read_snapshot(path)
            except (OSError,ValueError,TypeError) as exc:messagebox.showerror("Snapshot","Could not load a valid before snapshot.");return
            controls_state();footer.set("Before snapshot loaded. Read current OS evidence to compare.")
    def do_compare():
        try:r=compare(state["baseline"],state["current"])
        except (ValueError,TypeError) as exc:messagebox.showerror("Compare",str(exc));return
        state["report"]=r;show(describe(r)+"\n\n"+"\n".join(r["notes"]));controls_state()
        footer.set("Compared observations. Same/unknown records withhold deltas.")
    def save():
        if state["report"] is None:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if target:
            try:write_report(state["report"],target)
            except OSError:messagebox.showerror("Export","Could not create new report file.")
            else:footer.set("Saved local report; no names or raw logs included.")
    def pulse():
        try:rid,result,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                state["busy"]=False
                if error:status.set("●  ERROR");status_label.configure(foreground=AMBER);footer.set(error)
                else:
                    display(result);status.set("●  FINISHED");status_label.configure(foreground=TEAL)
                    footer.set("Evidence displayed. Missing timings remain unknown.")
                controls_state()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop();return 0
