"""Native read-only drive health evidence viewer."""
import platform
import queue
import threading
from .core import inventory,capacity,value,write_report,Cancelled

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("DriveHealth");app.geometry("900x660");app.minsize(630,500);app.configure(bg=BG)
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
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="DriveHealth",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  READ ONLY")
    status_label=ttk.Label(head,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Reported storage health + counters • no tests, writes, repairs or elevation",foreground=MUTED).pack(anchor="w",pady=(0,12))
    cards=ttk.Frame(shell);cards.pack(fill="x")
    count=tk.StringVar(value="—");temp=tk.StringVar(value="—");health=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("VISIBLE DISKS",count,TEAL),("TEMPERATURE REPORTED",temp,"#88bffc"),("HEALTH REPORTED",health,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    smart=tk.BooleanVar(value=False)
    smart_btn=ttk.Checkbutton(shell,text="Optional Linux SMART health query (may wake a drive; no self-test)",variable=smart,
                                state="normal" if platform.system()=="Linux" else "disabled")
    smart_btn.pack(anchor="w",pady=(11,6))
    row=ttk.Frame(shell);row.pack(fill="x",pady=(4,9))
    read_btn=ttk.Button(row,text="Read health evidence",style="Primary.TButton",command=lambda:start());read_btn.pack(side="left",padx=(0,7))
    cancel_btn=ttk.Button(row,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="left")
    export_btn=ttk.Button(row,text="Export JSON",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    pane=ttk.Frame(shell);pane.pack(fill="both",expand=True)
    table=ttk.Treeview(pane,columns=("disk","size","media","bus","health","temp"),show="headings",height=9)
    for col,name,w in (("disk","LOCAL LABEL",85),("size","SIZE",95),("media","MEDIA FLAG",170),("bus","BUS",80),("health","REPORTED HEALTH",165),("temp","°C",55)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=50,stretch=col in ("media","health"))
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(pane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);pane.rowconfigure(0,weight=1);pane.columnconfigure(0,weight=1)
    output=tk.Text(shell,height=8,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",wrap="word",padx=12,pady=9,font=("Consolas",10))
    output.pack(fill="x",pady=(8,0))
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Read OS-reported evidence, then select a disk row to inspect available counters. Unknown is not healthy or unhealthy. No stable identifiers, serials or paths are collected into reports.")
    footer=tk.StringVar(value="Reported health is not a prediction of drive failure or remaining lifetime.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"report":None,"active":False,"event":None,"runid":0}
    updates=queue.Queue()
    def controls():
        active=state["active"]
        read_btn.configure(state="disabled" if active else "normal")
        smart_btn.configure(state="normal" if not active and platform.system()=="Linux" else "disabled")
        cancel_btn.configure(state="normal" if active else "disabled")
        export_btn.configure(state="normal" if not active and state["report"] else "disabled")
    def start():
        use_smart=bool(smart.get()) and platform.system()=="Linux"
        if use_smart and not messagebox.askyesno("Optional SMART query","Read only SMART health/attributes using a standby guard?\n\nSome hardware may still wake. No elevation or self-tests are requested."):
            return
        state["active"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];controls()
        status.set("●  READING");status_label.configure(foreground=TEAL);footer.set("Reading allowed local inventory/counters…")
        def worker():
            try:updates.put((rid,inventory(smart=use_smart,cancel=event.is_set),None))
            except Cancelled:updates.put((rid,None,"cancelled"))
            except Exception:updates.put((rid,None,"Could not read available inventory."))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["event"]:state["event"].set()
        status.set("●  STOPPING");status_label.configure(foreground=AMBER);cancel_btn.configure(state="disabled")
    def display(report):
        state["report"]=report
        count.set(str(len(report["disks"])));temp.set(str(sum(d["temperature_c"] is not None for d in report["disks"])))
        health.set(str(sum(d["health"]!="Unknown" for d in report["disks"])))
        table.delete(*table.get_children())
        for idx,d in enumerate(report["disks"]):
            table.insert("","end",iid=str(idx),values=(d["disk"],capacity(d["size_bytes"]),d["media_type"],d["bus_type"],d["health"],value(d["temperature_c"])))
        show("\n".join("UNAVAILABLE: "+e for e in report["errors"]) or "Select a disk row to inspect all reported counters.")
        footer.set(f'{report["platform"]} • '+("TRUNCATED • " if report["truncated"] else "")+"No predictive guarantee, no disk writes.")
    def details(_=None):
        sel=table.selection()
        if not sel or not state["report"]:return
        d=state["report"]["disks"][int(sel[0])]
        show(d["disk"]+"\n"
             f'Health: {d["health"]} ({d["health_source"] or "source unknown"})\n'
             f'Temperature: {value(d["temperature_c"]," °C")} ({d["temperature_source"] or "source unknown"})\n'
             f'Wear used: {value(d["wear_percent_used"],"%")} | power-on: {value(d["power_on_hours"]," h")}\n'
             f'Uncorrected read/write errors: {value(d["read_errors_uncorrected"])} / {value(d["write_errors_uncorrected"])}\n'
             f'NVMe media errors: {value(d["nvme_media_errors"])} | critical warning code: {value(d["nvme_critical_warning"])}\n'
             f'Reliability: {d["reliability_status"]}')
    table.bind("<<TreeviewSelect>>",details)
    def save():
        if not state["report"]:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if target:
            try:write_report(state["report"],target)
            except OSError:messagebox.showerror("Export","Could not create new report.")
            else:footer.set("Local evidence exported without serials or paths.")
    def pulse():
        try:rid,result,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                state["active"]=False
                if error:status.set("●  CANCELLED" if error=="cancelled" else "●  UNAVAILABLE");status_label.configure(foreground=AMBER);footer.set(error)
                else:display(result);status.set("●  FINISHED");status_label.configure(foreground=TEAL)
                controls()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close);pulse();app.mainloop();return 0
