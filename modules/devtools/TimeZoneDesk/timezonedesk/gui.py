"""Native offline timezone planner. Export is text only."""
from datetime import datetime
from .core import zones,convert,overlap,parse_rule,conversion_text,overlap_text,write_text

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("TimeZoneDesk");app.geometry("900x690");app.minsize(630,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TEntry",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT)
    style.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT,arrowsize=15)
    style.configure("TCheckbutton",background=BG,foreground=TEXT)
    style.configure("TNotebook",background=BG,borderwidth=0)
    style.configure("TNotebook.Tab",background=PANEL,foreground=TEXT,padding=(12,7))
    style.map("TNotebook.Tab",background=[("selected",LINE)])
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="TimeZoneDesk",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  OFFLINE")
    status_label=ttk.Label(head,textvariable=status,foreground=TEAL);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="IANA timezones • DST-aware conversion • working-hour overlap • no calendar access",foreground=MUTED).pack(anchor="w",pady=(0,12))
    database=zones()
    base=ttk.Frame(shell,style="Panel.TFrame",padding=(12,10));base.pack(fill="x")
    source=tk.StringVar(value="UTC");day=tk.StringVar(value=datetime.now().date().isoformat());clock=tk.StringVar(value="09:00")
    ttk.Label(base,text="Source IANA zone",background=PANEL).grid(row=0,column=0,sticky="w")
    ttk.Combobox(base,textvariable=source,values=database,width=25).grid(row=1,column=0,sticky="ew",padx=(0,10))
    ttk.Label(base,text="Local date",background=PANEL).grid(row=0,column=1,sticky="w")
    ttk.Entry(base,textvariable=day,width=12).grid(row=1,column=1,padx=(0,10))
    ttk.Label(base,text="Local time",background=PANEL).grid(row=0,column=2,sticky="w")
    ttk.Entry(base,textvariable=clock,width=9).grid(row=1,column=2)
    base.columnconfigure(0,weight=1)
    notebook=ttk.Notebook(shell);notebook.pack(fill="x",pady=(10,8))
    conv=ttk.Frame(notebook,padding=10);work=ttk.Frame(notebook,padding=10)
    notebook.add(conv,text="Convert time")
    notebook.add(work,text="Work overlap")
    ttk.Label(conv,text="Target IANA zones • one per line").pack(anchor="w")
    targets=tk.Text(conv,height=5,bg=PANEL,fg=TEXT,insertbackground=TEXT,relief="flat",padx=8,pady=6,font=("Consolas",10))
    targets.pack(fill="x",pady=(5,8));targets.insert("1.0","Europe/London\nAmerica/New_York\nAsia/Tokyo")
    cbar=ttk.Frame(conv);cbar.pack(fill="x")
    choice=tk.StringVar(value="ask")
    ttk.Label(cbar,text="DST repeated time").pack(side="left")
    ttk.Combobox(cbar,textvariable=choice,values=("ask","earlier","later"),state="readonly",width=10).pack(side="left",padx=7)
    ttk.Button(cbar,text="Convert",style="Primary.TButton",command=lambda:run_convert()).pack(side="right")
    ttk.Label(work,text="Zone=HH:MM-HH:MM • one rule per line; overnight allowed").pack(anchor="w")
    rules=tk.Text(work,height=5,bg=PANEL,fg=TEXT,insertbackground=TEXT,relief="flat",padx=8,pady=6,font=("Consolas",10))
    rules.pack(fill="x",pady=(5,8));rules.insert("1.0","Europe/London=09:00-17:00\nAmerica/New_York=09:00-17:00")
    wbar=ttk.Frame(work);wbar.pack(fill="x")
    weekdays=tk.BooleanVar(value=True);min_var=tk.StringVar(value="30")
    ttk.Checkbutton(wbar,text="Weekdays (start day)",variable=weekdays).pack(side="left")
    ttk.Label(wbar,text="Minimum minutes").pack(side="left",padx=(12,3))
    ttk.Entry(wbar,textvariable=min_var,width=6).pack(side="left")
    ttk.Button(wbar,text="Find overlap",style="Primary.TButton",command=lambda:run_overlap()).pack(side="right")

    pane=ttk.Frame(shell,style="Panel.TFrame");pane.pack(fill="both",expand=True)
    output=tk.Text(pane,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",wrap="word",height=14,padx=12,pady=11,font=("Consolas",10))
    output.pack(side="left",fill="both",expand=True)
    scroll=ttk.Scrollbar(pane,orient="vertical",command=output.yview);scroll.pack(side="right",fill="y");output.configure(yscrollcommand=scroll.set)
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Choose a source zone/date/time. Conversion lists explicit UTC and local offsets; if DST repeats a time, choose the earlier or later occurrence.\n\n"
         "Work overlap checks the full selected source-zone day and your working-hour rules. It does not consult anyone's calendar.")
    bottom=ttk.Frame(shell);bottom.pack(fill="x",pady=(9,0))
    footer=tk.StringVar(value=f"{len(database)} locally available zone identifiers • no calendar writes")
    ttk.Label(bottom,textvariable=footer,foreground=MUTED,wraplength=650).pack(side="left",fill="x",expand=True)
    export_btn=ttk.Button(bottom,text="Export ISO text",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    state={"text":None}
    def set_result(text,complete):
        show(text);state["text"]=text;export_btn.configure(state="normal")
        status.set("●  RESOLVED" if complete else "●  CHECK REQUIRED")
        status_label.configure(foreground=TEAL if complete else AMBER)
        footer.set("Result is local text only; no meeting has been scheduled.")
    def failed(exc):
        state["text"]=None;export_btn.configure(state="disabled")
        status.set("●  INPUT ERROR");status_label.configure(foreground=AMBER);footer.set(str(exc))
    def run_convert():
        try:
            r=convert(source.get().strip(),day.get().strip(),clock.get().strip(),
                      [x.strip() for x in targets.get("1.0","end-1c").splitlines() if x.strip()],
                      None if choice.get()=="ask" else choice.get())
            set_result(conversion_text(r),r["status"]=="resolved")
        except (ValueError,OSError) as exc:failed(exc)
    def run_overlap():
        try:
            r=overlap(source.get().strip(),day.get().strip(),[parse_rule(x,weekdays.get()) for x in rules.get("1.0","end-1c").splitlines() if x.strip()],int(min_var.get()))
            set_result(overlap_text(r),r["coverage_complete"])
        except (ValueError,OSError) as exc:failed(exc)
    def save():
        if state["text"] is None:return
        target=filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("ISO text","*.txt")])
        if target:
            try:write_text(state["text"],target)
            except OSError as exc:messagebox.showerror("Export failed",str(exc))
            else:footer.set("New text file saved. No calendar changed.")
    app.mainloop();return 0
