"""Native Tk subtitle timing inspector. Export requires current preview."""
from pathlib import Path
from .core import load_document,retime,inspect,export,format_time

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"; RED="#f18f8f"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("SubtitleFix");app.geometry("1000x700");app.minsize(690,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TEntry",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="SubtitleFix",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO FILE")
    status_label=ttk.Label(head,textvariable=status,foreground=MUTED);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="SRT + WebVTT timing • preview first • original stays untouched",foreground=MUTED).pack(anchor="w",pady=(0,12))
    selector=ttk.Frame(shell);selector.pack(fill="x")
    chosen=tk.StringVar(value="Select an existing subtitle file")
    ttk.Label(selector,textvariable=chosen,wraplength=620).pack(side="left",fill="x",expand=True)
    ttk.Button(selector,text="Open subtitle",command=lambda:choose()).pack(side="right")

    cards=ttk.Frame(shell);cards.pack(fill="x",pady=(12,8))
    cue_count=tk.StringVar(value="—");errors=tk.StringVar(value="—");warnings=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("VALID CUES",cue_count,TEAL),("BLOCKING ISSUES",errors,RED),("WARNINGS",warnings,AMBER))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",19,"bold")).pack(anchor="w")
    controls=ttk.Frame(shell);controls.pack(fill="x",pady=7)
    shift=tk.StringVar(value="0");stretch=tk.StringVar(value="1");reading=tk.StringVar(value="20")
    for label,var,w in (("Shift (ms)",shift,10),("Stretch ×",stretch,8),("Reading limit (chars/s)",reading,8)):
        ttk.Label(controls,text=label).pack(side="left")
        ttk.Entry(controls,textvariable=var,width=w).pack(side="left",padx=(4,12))
    preview_btn=ttk.Button(controls,text="Preview",style="Primary.TButton",command=lambda:preview(),state="disabled")
    preview_btn.pack(side="right")
    table_pane=ttk.Frame(shell);table_pane.pack(fill="both",expand=True,pady=(4,8))
    table=ttk.Treeview(table_pane,columns=("block","start","end","newstart","newend"),show="headings",height=9)
    for col,name,w in (("block","BLOCK",60),("start","ORIGINAL START",140),("end","ORIGINAL END",140),
                       ("newstart","ADJUSTED START",140),("newend","ADJUSTED END",140)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=60,stretch=col!="block")
    table.grid(row=0,column=0,sticky="nsew")
    scroll=ttk.Scrollbar(table_pane,orient="vertical",command=table.yview);scroll.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scroll.set);table_pane.rowconfigure(0,weight=1);table_pane.columnconfigure(0,weight=1)
    output=tk.Text(shell,height=7,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",
                   wrap="word",padx=12,pady=9,font=("Consolas",10))
    output.pack(fill="x")
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Open an SRT or VTT file. Inspect timings and warnings. Adjust shift/stretch and press Preview before export.")
    row=ttk.Frame(shell);row.pack(fill="x",pady=(9,0))
    footer=tk.StringVar(value="No file loaded. Timing display only; no subtitle text is copied into the report.")
    ttk.Label(row,textvariable=footer,foreground=MUTED,wraplength=700).pack(side="left",fill="x",expand=True)
    export_btn=ttk.Button(row,text="Export new subtitle",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    state={"original":None,"candidate":None,"path":None}
    def clear_table():
        table.delete(*table.get_children())
    def choose():
        filename=filedialog.askopenfilename(filetypes=[("Subtitles","*.srt *.vtt"),("SRT","*.srt"),("WebVTT","*.vtt")])
        if not filename:return
        try:doc=load_document(filename)
        except (OSError,ValueError) as exc:messagebox.showerror("Open subtitle",str(exc));return
        state["original"]=doc;state["path"]=Path(filename)
        chosen.set(state["path"].name);preview_btn.configure(state="normal")
        shift.set("0");stretch.set("1");preview()
    def invalidate(*_):
        if state["original"] is not None:
            state["candidate"]=None;export_btn.configure(state="disabled")
            status.set("●  PREVIEW REQUIRED");status_label.configure(foreground=AMBER)
            footer.set("Parameters changed. Press Preview to review new timings.")
    for var in (shift,stretch,reading):var.trace_add("write",invalidate)
    def preview():
        original=state["original"]
        if original is None:return
        try:
            candidate=retime(original,int(shift.get()),stretch.get())
            issues=inspect(candidate,float(reading.get()))
        except (TypeError,ValueError) as exc:
            state["candidate"]=None;export_btn.configure(state="disabled")
            status.set("●  INVALID PARAMETER");status_label.configure(foreground=RED);footer.set(str(exc));return
        state["candidate"]=candidate
        error_count=sum(i.level=="error" for i in issues);warning_count=sum(i.level=="warning" for i in issues)
        cue_count.set(str(len(candidate.cues)));errors.set(str(error_count));warnings.set(str(warning_count))
        clear_table()
        for a,b in list(zip(original.cues,candidate.cues))[:2000]:
            table.insert("","end",values=(a.block,format_time(a.start,original.kind),format_time(a.end,original.kind),
                                        format_time(b.start,original.kind),format_time(b.end,original.kind)))
        show("\n".join(f"{i.level.upper()} • block {i.block} • {i.message}" for i in issues[:2000]) or "No timing or reading-speed issues observed.")
        status.set("●  BLOCKED" if error_count else "●  PREVIEW READY");status_label.configure(foreground=RED if error_count else TEAL)
        export_btn.configure(state="disabled" if error_count else "normal")
        footer.set(f"{len(candidate.cues)} cue(s) • {len(issues)} issues • up to 2000 rows shown • UTF-8 output")
    def save():
        candidate=state["candidate"]
        if candidate is None:return
        suffix="."+candidate.kind
        filename=filedialog.asksaveasfilename(defaultextension=suffix,filetypes=[("Subtitle",'*'+suffix)])
        if filename:
            try:export(candidate,filename)
            except (OSError,ValueError) as exc:messagebox.showerror("Cannot export",str(exc))
            else:footer.set("New subtitle exported. Original untouched.")
    app.mainloop()
    return 0
