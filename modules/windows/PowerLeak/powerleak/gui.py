"""Native Tk desktop tool. No background polling; laptop can sleep normally."""
import queue
import threading
from .core import snapshot,evidence,compare,read_snapshot,write_json,parse_battery_report
from .cli import value,battery_line,interval_line

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("PowerLeak");app.geometry("900x670");app.minsize(630,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    top=ttk.Frame(shell);top.pack(fill="x")
    ttk.Label(top,text="PowerLeak",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  READY")
    status_label=ttk.Label(top,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Battery + sleep evidence • Read only • No background polling",foreground=MUTED).pack(anchor="w",pady=(0,12))
    cards=ttk.Frame(shell);cards.pack(fill="x")
    charge=tk.StringVar(value="—");health=tk.StringVar(value="—");ac=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("BATTERY LEVEL",charge,TEAL),("CAPACITY HEALTH",health,"#88bffc"),("AC POWER",ac,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    progress=tk.Canvas(shell,height=18,bg=PANEL,highlightthickness=0)
    progress.pack(fill="x",pady=(8,0))
    def bar(*_):
        progress.delete("all")
        p=(state["current"] or {}).get("percent")
        if p is not None:progress.create_rectangle(0,0,progress.winfo_width()*p/100,18,fill=TEAL,outline="")
    progress.bind("<Configure>",bar)

    row=ttk.Frame(shell);row.pack(fill="x",pady=(10,6))
    refresh_btn=ttk.Button(row,text="Refresh",command=lambda:start_job("refresh",snapshot));refresh_btn.pack(side="left",padx=(0,6))
    baseline_btn=ttk.Button(row,text="Record before sleep",style="Primary.TButton",command=lambda:start_job("baseline",snapshot));baseline_btn.pack(side="left",padx=(0,6))
    end_btn=ttk.Button(row,text="Record after sleep",command=lambda:start_job("after",snapshot),state="disabled");end_btn.pack(side="left",padx=(0,6))
    diag_btn=ttk.Button(row,text="Wake / sleep clues",command=lambda:start_job("evidence",None));diag_btn.pack(side="left")
    cancel_btn=ttk.Button(row,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="right")

    filebar=ttk.Frame(shell);filebar.pack(fill="x",pady=(1,8))
    load_btn=ttk.Button(filebar,text="Load before snapshot",command=lambda:load());load_btn.pack(side="left",padx=(0,6))
    save_base_btn=ttk.Button(filebar,text="Save before snapshot",command=lambda:save(True),state="disabled");save_base_btn.pack(side="left",padx=(0,6))
    import_btn=ttk.Button(filebar,text="Import battery XML",command=lambda:load_xml());import_btn.pack(side="left",padx=(0,6))
    save_btn=ttk.Button(filebar,text="Export current report",command=lambda:save(False),state="disabled");save_btn.pack(side="right")

    panel=ttk.Frame(shell,style="Panel.TFrame");panel.pack(fill="both",expand=True)
    output=tk.Text(panel,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",
                   wrap="word",height=12,padx=12,pady=11,font=("Consolas",10))
    output.pack(side="left",fill="both",expand=True)
    scroll=ttk.Scrollbar(panel,orient="vertical",command=output.yview);scroll.pack(side="right",fill="y");output.configure(yscrollcommand=scroll.set)
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("01  Record before going to sleep; save baseline if closing this app.\n\n"
         "02  After waking, load the saved baseline if needed, then record after sleep.\n\n"
         "03  Read wake/sleep clues from your OS. No settings are changed.\n\n"
         "Endpoint battery loss does not prove that the entire interval was spent sleeping.")
    footer=tk.StringVar(value="No continuous monitoring; this program does not request the system to stay awake.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"current":None,"baseline":None,"report":None,"busy":False,"runid":0,"stop":None}
    updates=queue.Queue()
    def button_state():
        disabled="disabled" if state["busy"] else "normal"
        for button in (refresh_btn,baseline_btn,diag_btn,load_btn,import_btn):button.configure(state=disabled)
        end_btn.configure(state="normal" if not state["busy"] and state["baseline"] else "disabled")
        save_base_btn.configure(state="normal" if not state["busy"] and state["baseline"] else "disabled")
        save_btn.configure(state="normal" if not state["busy"] and state["report"] else "disabled")
        cancel_btn.configure(state="normal" if state["busy"] else "disabled")
    def start_job(kind,fn):
        if state["busy"]:return
        state["busy"]=True;state["runid"]+=1;state["stop"]=threading.Event()
        rid=state["runid"];stop=state["stop"]
        status.set("●  READING");status_label.configure(foreground=TEAL);footer.set("Reading selected OS evidence…")
        button_state()
        def worker():
            try:
                data=evidence(cancel=stop.is_set) if kind=="evidence" else fn()
                updates.put((rid,kind,data,None))
            except Exception as exc:updates.put((rid,kind,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["stop"]:state["stop"].set()
        state["runid"]+=1;state["busy"]=False;button_state()
        status.set("●  CANCELLED");status_label.configure(foreground=AMBER);footer.set("Cancelled. No power settings were changed.")
    def load():
        path=filedialog.askopenfilename(filetypes=[("Battery snapshot","*.json")])
        if path:start_job("load",lambda:read_snapshot(path))
    def load_xml():
        path=filedialog.askopenfilename(filetypes=[("Windows battery report XML","*.xml")])
        if path:start_job("xml",lambda:parse_battery_report(path))
    def save(baseline=False):
        data=state["baseline"] if baseline else state["report"]
        if data is None:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if target:
            try:write_json(data,target)
            except OSError as exc:messagebox.showerror("Cannot export",str(exc))
            else:footer.set("Saved locally; review OS clues and times before sharing.")
    def display_snapshot(doc):
        state["current"]=doc
        charge.set(value(doc["percent"],"%"))
        health.set(value(doc.get("health_percent"),"%"))
        ac.set("unknown" if doc["plugged"] is None else ("Connected" if doc["plugged"] else "Battery"))
        bar()
        show(battery_line(doc)+"\nSource: "+doc.get("source","unknown")+"\nUTC: "+doc["utc"]+
             "\n\n"+("\n".join(doc.get("errors",[])) or "No collection errors reported."))
    def pulse():
        try:rid,kind,data,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                state["busy"]=False;status.set("●  READY");status_label.configure(foreground=TEAL)
                if error:
                    status.set("●  ERROR");status_label.configure(foreground=AMBER);footer.set(error)
                else:
                    try:
                        if kind in ("refresh","baseline"):
                            display_snapshot(data)
                            state["report"]=data
                            if kind=="baseline":state["baseline"]=data;footer.set("Before snapshot captured. You can now let the system sleep.")
                            else:footer.set("Battery status refreshed. No background polling.")
                        elif kind=="load":
                            state["baseline"]=data;state["report"]=data
                            footer.set("Before snapshot loaded: "+data["utc"])
                            show("Baseline: "+battery_line(data)+"\n"+data["utc"]+"\nCapture the after snapshot to compare.")
                        elif kind=="after":
                            display_snapshot(data)
                            report=compare(state["baseline"],data);state["report"]=report
                            show(interval_line(report)+"\n\n"+"\n".join(report["notes"]))
                            footer.set("Interval measured; continuous sleep and cause unknown.")
                        elif kind=="evidence":
                            state["report"]=data
                            chunks=[]
                            for name,check in data["checks"].items():
                                chunks.append(name.upper()+" ["+("reported" if check.get("ok") else "unavailable/error")+"]\n"+(check.get("output") or check.get("error","")))
                            show("\n\n".join(chunks)+"\n\n"+"\n".join(data["notes"]))
                            footer.set("OS evidence received; raw status is locale dependent.")
                        elif kind=="xml":
                            state["report"]=data
                            lines=[]
                            for b in data["batteries"]:
                                lines.append(f'Battery {b["battery_index"]}: health {value(b["health_percent"],"%")}, full {value(b["full_charge_capacity_mwh"]," mWh")}, design {value(b["design_capacity_mwh"]," mWh")}')
                            show("\n".join(lines or ["No recognized capacity fields."])+"\n\n"+"\n".join(data["notes"]))
                            footer.set("Imported report; machine identifiers and serials omitted.")
                    except Exception as exc:
                        status.set("●  ERROR");status_label.configure(foreground=AMBER);footer.set(str(exc))
                button_state()
        app.after(100,pulse)
    def close():
        if state["stop"]:state["stop"].set()
        app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse()
    start_job("refresh",snapshot)
    app.mainloop()
    return 0
