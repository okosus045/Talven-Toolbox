"""Native opt-in local socket observer; no remote endpoint inspection."""
import queue
import threading
from .core import inspect,parse_ports,redacted,write_report

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("PortWatch");app.geometry("900x650");app.minsize(630,500);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TEntry",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    style.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowsize=15)
    style.configure("TCheckbutton",background=BG,foreground=TEXT)
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    top=ttk.Frame(shell);top.pack(fill="x")
    ttk.Label(top,text="PortWatch",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NOT WATCHING")
    status_label=ttk.Label(top,textvariable=status,foreground=MUTED);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Selected local sockets only • read-only OS evidence • no connection probes",foreground=MUTED).pack(anchor="w",pady=(0,12))
    selector=ttk.Frame(shell,style="Panel.TFrame",padding=(12,10));selector.pack(fill="x")
    selection=tk.StringVar(value="80,443,8080")
    protocol=tk.StringVar(value="both")
    ttk.Label(selector,text="Local ports / short ranges",background=PANEL).grid(row=0,column=0,sticky="w")
    ttk.Entry(selector,textvariable=selection).grid(row=1,column=0,sticky="ew",padx=(0,10))
    ttk.Label(selector,text="Protocol",background=PANEL).grid(row=0,column=1,sticky="w")
    ttk.Combobox(selector,textvariable=protocol,values=("tcp","udp","both"),state="readonly",width=10).grid(row=1,column=1)
    selector.columnconfigure(0,weight=1)
    cards=ttk.Frame(shell);cards.pack(fill="x",pady=(12,8))
    observed=tk.StringVar(value="—");notobserved=tk.StringVar(value="—");partial=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("OBSERVED PORT/PROTO",observed,TEAL),("NOT OBSERVED",notobserved,"#88bffc"),("PARTIAL / UNAVAILABLE",partial,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    row=ttk.Frame(shell);row.pack(fill="x",pady=(4,9))
    once_btn=ttk.Button(row,text="Inspect now",style="Primary.TButton",command=lambda:start(False));once_btn.pack(side="left",padx=(0,7))
    watch_btn=ttk.Button(row,text="▶  Watch / 2s",command=lambda:start(True));watch_btn.pack(side="left",padx=(0,7))
    stop_btn=ttk.Button(row,text="■  Stop",command=lambda:stop(),state="disabled");stop_btn.pack(side="left")
    export_btn=ttk.Button(row,text="Export JSON",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    privacy=tk.BooleanVar(value=True)
    ttk.Checkbutton(shell,text="Redact local addresses, PIDs and app names in export",variable=privacy).pack(anchor="w",pady=(0,7))
    pane=ttk.Frame(shell);pane.pack(fill="both",expand=True)
    table=ttk.Treeview(pane,columns=("proto","port","state","address","scope","owner"),show="headings",height=11)
    for col,name,w in (("proto","PROTO",60),("port","PORT",60),("state","OBSERVATION",140),("address","LOCAL ADDRESS",140),("scope","SCOPE",110),("owner","OWNER CLUE",150)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=50,stretch=col in ("state","address","owner"))
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(pane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);pane.rowconfigure(0,weight=1);pane.columnconfigure(0,weight=1)
    footer=tk.StringVar(value="Not observed does not mean available. Wildcard does not prove external reachability.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"active":False,"event":None,"runid":0,"report":None}
    updates=queue.Queue(maxsize=1)
    def post(data):
        try:updates.put_nowait(data)
        except queue.Full:
            try:updates.get_nowait()
            except queue.Empty:pass
            try:updates.put_nowait(data)
            except queue.Full:pass
    def controls():
        active=state["active"]
        once_btn.configure(state="disabled" if active else "normal");watch_btn.configure(state="disabled" if active else "normal")
        stop_btn.configure(state="normal" if active else "disabled")
        export_btn.configure(state="normal" if state["report"] else "disabled")
    def start(watch):
        try:ports=parse_ports(selection.get())
        except ValueError as exc:messagebox.showerror("Ports",str(exc));return
        proto=protocol.get()
        state["active"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];controls()
        status.set("●  WATCHING" if watch else "●  READING");status_label.configure(foreground=TEAL)
        footer.set("Reading local socket snapshot only…")
        def worker():
            try:
                while not event.is_set():
                    data=inspect(ports,proto)
                    if event.is_set():return
                    post((rid,data,None,watch))
                    if not watch or event.wait(2):return
            except Exception as exc:post((rid,None,str(exc),False))
        threading.Thread(target=worker,daemon=True).start()
    def stop():
        if state["event"]:state["event"].set()
        state["runid"]+=1;state["active"]=False;controls()
        status.set("●  STOPPED");status_label.configure(foreground=AMBER);footer.set("Stopped. Last completed snapshot remains; no socket state changed.")
    def display(report):
        state["report"]=report
        observed.set(str(sum(r["status"]=="observed" for r in report["ports"])))
        notobserved.set(str(sum(r["status"]=="not_observed" for r in report["ports"])))
        partial.set(str(sum(r["query_partial"] for r in report["ports"])))
        table.delete(*table.get_children())
        displayed=0;limit=3000
        for r in report["ports"]:
            if displayed>=limit:break
            if not r["sockets"]:
                table.insert("","end",values=(r["protocol"],r["port"],r["status"],"—","—","—"));displayed+=1
            else:
                for s in r["sockets"]:
                    if displayed>=limit:break
                    owner=f'{s["process_name"] or "?"} [{s["pid"] if s["pid"] is not None else "?"}]'
                    table.insert("","end",values=(r["protocol"],r["port"],s["socket_type"],s["local_address"] or "unknown",s["scope"],owner));displayed+=1
        footer.set(f'{report["captured_utc"]} • up to 3000 rows • not observed ≠ available • firewall/remote reach unknown')
    def save():
        if not state["report"]:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if target:
            try:write_report(redacted(state["report"]) if privacy.get() else state["report"],target)
            except OSError as exc:messagebox.showerror("Export failed",str(exc))
            else:footer.set("Last local snapshot exported. No network action.")
    def pulse():
        try:rid,result,error,watch=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                if error:
                    state["active"]=False;status.set("●  ERROR");status_label.configure(foreground=AMBER);footer.set(error)
                else:
                    display(result)
                    if not watch:state["active"]=False;status.set("●  SNAPSHOT READY")
                controls()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop();return 0
