"""Native Tk comparison interface. Launch requires explicit trust acknowledgement."""
import queue
import threading
from pathlib import Path
from .core import Command,compare,describe,write_report,time_limits,rss,fnum

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("UpdateLens");app.geometry("900x690");app.minsize(630,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TCheckbutton",background=BG,foreground=TEXT)
    style.configure("TSpinbox",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    top=ttk.Frame(shell);top.pack(fill="x")
    ttk.Label(top,text="UpdateLens",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  READY")
    status_label=ttk.Label(top,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Compare two trusted versions • bounded direct-process observations",foreground=MUTED).pack(anchor="w",pady=(0,12))
    cols=ttk.Frame(shell);cols.pack(fill="x")
    trust=tk.BooleanVar(value=False)
    cards=[]
    paths=[]
    args=[]
    chooses=[]
    def choose(idx):
        file=filedialog.askopenfilename()
        if file:
            paths[idx].set(file)
            trust.set(False)
    for idx,title in enumerate(("A  •  BEFORE","B  •  AFTER")):
        cols.columnconfigure(idx,weight=1,uniform="commands")
        frame=ttk.Frame(cols,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx==0 else 0))
        tk.Label(frame,text=title,bg=PANEL,fg=TEAL if idx==0 else "#88bffc",font=("Segoe UI",11,"bold")).pack(anchor="w")
        path=tk.StringVar(value="No executable selected");paths.append(path)
        # Display clipped paths by wrapping within panel.
        tk.Label(frame,textvariable=path,bg=PANEL,fg=TEXT,wraplength=300,justify="left").pack(anchor="w",pady=5)
        btn=ttk.Button(frame,text="Choose executable",command=lambda i=idx:choose(i));btn.pack(anchor="w");chooses.append(btn)
        tk.Label(frame,text="Arguments: one per line (optional)",bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",pady=(8,0))
        txt=tk.Text(frame,bg=BG,fg=TEXT,insertbackground=TEXT,height=3,width=30,padx=6,pady=4,relief="flat",font=("Consolas",10))
        txt.pack(fill="x",pady=(3,0));args.append(txt)
        def edited(event):
            if event.widget.edit_modified():
                trust.set(False);event.widget.edit_modified(False)
        txt.bind("<<Modified>>",edited)
    params=ttk.Frame(shell);params.pack(fill="x",pady=9)
    rounds=tk.StringVar(value="2");timeout=tk.StringVar(value="5")
    ttk.Label(params,text="Rounds").pack(side="left")
    rspin=ttk.Spinbox(params,from_=1,to=5,width=5,textvariable=rounds);rspin.pack(side="left",padx=(4,12))
    ttk.Label(params,text="Timeout / app (s)").pack(side="left")
    tspin=ttk.Spinbox(params,from_=1,to=60,width=5,textvariable=timeout);tspin.pack(side="left",padx=4)
    ttk.Label(params,text="Sampling: 100 ms",foreground=MUTED).pack(side="right")
    trust_btn=ttk.Checkbutton(shell,text="I trust both selected executables and arguments. They may change files or use network.",variable=trust)
    trust_btn.pack(anchor="w",pady=(0,7))
    row=ttk.Frame(shell);row.pack(fill="x")
    start_btn=ttk.Button(row,text="▶  Compare",style="Primary.TButton",command=lambda:start());start_btn.pack(side="left",padx=(0,7))
    stop_btn=ttk.Button(row,text="■  Cancel",command=lambda:cancel(),state="disabled");stop_btn.pack(side="left")
    export_btn=ttk.Button(row,text="Export report",command=lambda:export(),state="disabled");export_btn.pack(side="right")
    ttk.Label(shell,text="Cancel/timeout stops only the launched direct child. Do not select installers or untrusted apps.",foreground=AMBER,wraplength=820).pack(anchor="w",pady=(7,8))

    output=tk.Text(shell,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",
                   wrap="word",height=11,padx=12,pady=11,font=("Consolas",10),highlightthickness=1,highlightbackground=LINE)
    output.pack(fill="both",expand=True)
    def show(s,append=False):
        output.configure(state="normal")
        if not append:output.delete("1.0","end")
        output.insert("end",s);output.see("end");output.configure(state="disabled")
    show("Select the previous and updated executable. Enter matching benchmark arguments.\n\n"
         "Runs alternate A/B and B/A. Short tasks may complete before the first resource sample.\n\n"
         "Process creation latency is not GUI readiness. A bounded observation is not a universal performance claim.")
    footer=tk.StringVar(value="No executable has been launched.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=820).pack(anchor="w",pady=(8,0))
    state={"busy":False,"stop":None,"report":None,"closing":False}
    updates=queue.Queue()
    def controls():
        status="disabled" if state["busy"] else "normal"
        for widget in chooses+[trust_btn,start_btn,rspin,tspin]:widget.configure(state=status)
        for widget in args:widget.configure(state=status)
        stop_btn.configure(state="normal" if state["busy"] else "disabled")
        export_btn.configure(state="normal" if not state["busy"] and state["report"] else "disabled")
    def start():
        if state["busy"]:return
        if not trust.get():
            messagebox.showwarning("Trust required","Explicitly confirm you trust the chosen executables and arguments.");return
        try:
            n=int(rounds.get());limit=float(timeout.get());time_limits(n,limit,.1)
            commands=[Command(Path(paths[i].get()),tuple(args[i].get("1.0","end-1c").splitlines())).validated() for i in range(2)]
        except (OSError,ValueError) as exc:messagebox.showerror("Invalid command or limits",str(exc));return
        # Additional explicit run acknowledgement names the executable selection.
        if not messagebox.askyesno("Run comparison?",f"Run {commands[0].path.name} and {commands[1].path.name}, {n} round(s) each?\n\n"
                                                       "They execute with your normal permissions and may affect your own data."):
            return
        state["busy"]=True;state["stop"]=threading.Event();state["report"]=None
        show("Comparison started.\n");status.set("●  RUNNING");status_label.configure(foreground=TEAL)
        footer.set("Collecting bounded direct-process samples…");controls()
        stop=state["stop"]
        def worker():
            try:
                r=compare(*commands,rounds=n,timeout=limit,interval=.1,trusted=True,cancel=stop.is_set,
                          progress=lambda result:updates.put(("progress",result)))
                updates.put(("report",r))
            except Exception as exc:updates.put(("error",str(exc)))
        threading.Thread(target=worker,daemon=False).start()
    def cancel():
        if state["busy"]:
            state["stop"].set();stop_btn.configure(state="disabled")
            status.set("●  STOPPING");status_label.configure(foreground=AMBER)
            footer.set("Stopping owned direct child; waiting for cleanup…")
    def export():
        if state["report"] is None:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON report","*.json")])
        if target:
            try:write_report(state["report"],target)
            except OSError as exc:messagebox.showerror("Cannot export",str(exc))
            else:footer.set("Report saved locally; arguments and absolute paths omitted.")
    def pulse():
        while True:
            try:kind,data=updates.get_nowait()
            except queue.Empty:break
            if kind=="progress":
                show(f"{data.round}  {data.label:7} {data.status:12} {fnum(data.elapsed_ms,' ms')}   RSS {rss(data.sampled_peak_rss_bytes)}\n",append=True)
            else:
                state["busy"]=False;controls()
                if kind=="report":
                    state["report"]=data;controls()
                    show(describe(data)+"\n\n"+"\n".join(data["notes"]))
                    status.set("●  FINISHED");status_label.configure(foreground=TEAL)
                    footer.set("Balanced comparison" if data["balanced_outcomes"] else "Incomplete or different outcomes; unsupported deltas withheld.")
                else:
                    status.set("●  ERROR");status_label.configure(foreground=AMBER);footer.set(data)
                if state["closing"]:app.destroy();return
        app.after(100,pulse)
    def close():
        if state["busy"]:
            state["closing"]=True;cancel()
        else:app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop()
    return 0
