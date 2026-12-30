"""Native level summary plot, never waveform playback or recording."""
import queue
import threading
from .core import analyze,fmt,write_report,Cancelled

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("AudioLevel");app.geometry("900x690");app.minsize(630,550);app.configure(bg=BG)
    style=ttk.Style(app);style.theme_use("clam")
    style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
    style.configure("TFrame",background=BG);style.configure("Panel.TFrame",background=PANEL)
    style.configure("TButton",background=PANEL,foreground=TEXT,padding=(11,8),relief="flat")
    style.map("TButton",background=[("active",LINE),("disabled",BG)],foreground=[("disabled",MUTED)])
    style.configure("Primary.TButton",background=TEAL,foreground=BG,font=("Segoe UI",10,"bold"),padding=(13,8))
    style.map("Primary.TButton",background=[("active","#93eadc"),("disabled",PANEL)],foreground=[("disabled",MUTED)])
    style.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT)
    style.configure("Treeview",fieldbackground=PANEL,background=PANEL,foreground=TEXT,rowheight=26,borderwidth=0)
    style.configure("Treeview.Heading",background=LINE,foreground=TEXT,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected","#36566d")])
    style.configure("Horizontal.TProgressbar",background=TEAL,troughcolor=PANEL,bordercolor=LINE)
    shell=ttk.Frame(app,padding=(22,18));shell.pack(fill="both",expand=True)
    head=ttk.Frame(shell);head.pack(fill="x")
    ttk.Label(head,text="AudioLevel",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO AUDIO SELECTED")
    status_label=ttk.Label(head,textvariable=status,foreground=MUTED);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Static PCM WAV statistics • no playback, waveform, recording or audio export",foreground=MUTED).pack(anchor="w",pady=(0,12))
    selector=ttk.Frame(shell);selector.pack(fill="x")
    chosen=tk.StringVar(value="Select a local PCM WAV file")
    ttk.Label(selector,textvariable=chosen,wraplength=620).pack(side="left",fill="x",expand=True)
    choose_btn=ttk.Button(selector,text="Choose WAV",command=lambda:choose());choose_btn.pack(side="right")
    cards=ttk.Frame(shell);cards.pack(fill="x",pady=(12,8))
    peak=tk.StringVar(value="—");rms=tk.StringVar(value="—");rails=tk.StringVar(value="—")
    for idx,(title,var,accent) in enumerate((("PEAK dBFS",peak,AMBER),("RMS dBFS",rms,TEAL),("DIGITAL RAIL SAMPLES",rails,"#88bffc"))):
        cards.columnconfigure(idx,weight=1,uniform="cards")
        frame=ttk.Frame(cards,style="Panel.TFrame",padding=(12,9))
        frame.grid(row=0,column=idx,sticky="nsew",padx=(0,8 if idx<2 else 0))
        tk.Frame(frame,bg=accent,height=2).pack(fill="x",pady=(0,8))
        tk.Label(frame,text=title,bg=PANEL,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(frame,textvariable=var,bg=PANEL,fg=TEXT,font=("Segoe UI",18,"bold")).pack(anchor="w")
    buttons=ttk.Frame(shell);buttons.pack(fill="x",pady=(4,8))
    analyze_btn=ttk.Button(buttons,text="Analyze levels",style="Primary.TButton",command=lambda:start());analyze_btn.pack(side="left",padx=(0,7))
    cancel_btn=ttk.Button(buttons,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="left")
    export_btn=ttk.Button(buttons,text="Export stats JSON",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    progress=ttk.Progressbar(shell,orient="horizontal",mode="determinate",maximum=100)
    progress.pack(fill="x",pady=(0,8))
    graphbar=ttk.Frame(shell);graphbar.pack(fill="x")
    ttk.Label(graphbar,text="Aggregate time-bin levels (not a waveform)",foreground=MUTED).pack(side="left")
    channel=tk.StringVar(value="Overall")
    chooser=ttk.Combobox(graphbar,textvariable=channel,values=("Overall",),state="readonly",width=12)
    chooser.pack(side="right");chooser.bind("<<ComboboxSelected>>",lambda _:draw())
    graph=tk.Canvas(shell,bg=PANEL,highlightthickness=0,height=150);graph.pack(fill="x",pady=(5,8))
    graph.bind("<Configure>",lambda _:draw())
    table=ttk.Treeview(shell,columns=("ch","peak","rms","rails","samples"),show="headings",height=6)
    for col,name,w in (("ch","CHANNEL",90),("peak","PEAK",120),("rms","RMS",120),("rails","RAIL SAMPLES",120),("samples","TOTAL SAMPLES",150)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=60,stretch=True)
    table.pack(fill="both",expand=True)
    footer=tk.StringVar(value="Digital rail count is not proof of distortion. Sample peak is not intersample true peak.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"file":None,"report":None,"active":False,"event":None,"runid":0}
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
        choose_btn.configure(state="disabled" if active else "normal");analyze_btn.configure(state="disabled" if active else "normal")
        cancel_btn.configure(state="normal" if active else "disabled")
        export_btn.configure(state="normal" if not active and state["report"] else "disabled")
    def choose():
        path=filedialog.askopenfilename(filetypes=[("PCM WAV","*.wav *.wave")])
        if path:
            state["file"]=path;state["report"]=None;chosen.set(path)
            peak.set("—");rms.set("—");rails.set("—");table.delete(*table.get_children());draw();controls()
    def start():
        if not state["file"]:messagebox.showwarning("No file","Choose a local PCM WAV file.");return
        state["active"]=True;state["event"]=threading.Event();state["runid"]+=1
        rid=state["runid"];event=state["event"];path=state["file"];controls();progress["value"]=0
        status.set("●  ANALYZING");status_label.configure(foreground=TEAL);footer.set("Streaming bounded PCM frames…")
        def worker():
            try:
                result=analyze(path,cancel=event.is_set,
                               progress=lambda done,total:post((rid,"progress",100*done/total if total else 100)))
                post((rid,"report",result))
            except Cancelled:post((rid,"error","cancelled"))
            except Exception as exc:post((rid,"error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def cancel():
        if state["event"]:state["event"].set()
        status.set("●  STOPPING");status_label.configure(foreground=AMBER);cancel_btn.configure(state="disabled")
    def draw():
        graph.delete("all")
        width=graph.winfo_width();height=graph.winfo_height()
        if width<20 or height<20:return
        left,right,top,bottom=40,width-10,10,height-20
        for db in (0,-15,-30,-45,-60,-75,-90):
            y=top+(bottom-top)*(-db/90)
            graph.create_line(left,y,right,y,fill=LINE);graph.create_text(left-4,y,text=str(db),anchor="e",fill=MUTED,font=("Segoe UI",8))
        graph.create_text(right-4,top+7,text="PEAK",anchor="e",fill=AMBER,font=("Segoe UI",9,"bold"))
        graph.create_text(right-53,top+7,text="RMS",anchor="e",fill=TEAL,font=("Segoe UI",9,"bold"))
        report=state["report"]
        if not report:return
        duration=report["format"]["analyzed_duration_seconds"]
        if duration<=0:return
        graph.create_text(left,bottom+11,text="0s",anchor="w",fill=MUTED,font=("Segoe UI",8))
        graph.create_text(right,bottom+11,text=f"{duration:.1f}s",anchor="e",fill=MUTED,font=("Segoe UI",8))
        selected=channel.get()
        for key,color in (("rms_dbfs",TEAL),("peak_dbfs",AMBER)):
            previous=None
            for b in report["bins"]:
                item=b["overall"] if selected=="Overall" else b["channels"][int(selected.split()[-1])-1]
                value=item[key]
                if value is None:previous=None;continue
                x=left+(right-left)*(b["start_seconds"]+b["end_seconds"])/2/duration
                y=top+(bottom-top)*(-max(-90,min(0,value))/90)
                graph.create_oval(x-2,y-2,x+2,y+2,fill=color,outline="")
                if previous:graph.create_line(*previous,x,y,fill=color,width=2)
                previous=(x,y)
    def save():
        if state["report"] is None:return
        target=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Stats JSON","*.json")])
        if target:
            try:write_report(state["report"],target)
            except OSError as exc:messagebox.showerror("Export failed",str(exc))
            else:footer.set("Aggregate stats exported. No sample data or audio file written.")
    def display(report):
        state["report"]=report
        a=report["overall"];peak.set(fmt(a["peak_dbfs"]));rms.set(fmt(a["rms_dbfs"]));rails.set(str(a["rail_samples"]))
        table.delete(*table.get_children())
        for ch in report["channels"]:
            table.insert("","end",values=(ch["channel"],fmt(ch["peak_dbfs"]),fmt(ch["rms_dbfs"]),ch["rail_samples"],ch["samples"]))
        chooser.configure(values=tuple(["Overall"]+[f"Channel {c['channel']}" for c in report["channels"]]))
        channel.set("Overall");draw()
        f=report["format"]
        footer.set(f'{f["sample_rate_hz"]} Hz • {f["sample_bits"]}-bit • {f["analyzed_duration_seconds"]:.3f}s measured • '
                   +("COMPLETE" if report["complete"] else "INCOMPLETE / partial frames only")+" • silence not plotted")
    def pulse():
        try:rid,kind,data=updates.get_nowait()
        except queue.Empty:pass
        else:
            if rid==state["runid"]:
                if kind=="progress":progress["value"]=data
                else:
                    state["active"]=False
                    if kind=="error":status.set("●  CANCELLED" if data=="cancelled" else "●  ERROR");status_label.configure(foreground=AMBER);footer.set(data)
                    else:
                        progress["value"]=100;display(data);status.set("●  FINISHED");status_label.configure(foreground=TEAL)
                    controls()
        app.after(100,pulse)
    def close():
        if state["event"]:state["event"].set()
        app.destroy()
    pulse();app.protocol("WM_DELETE_WINDOW",close);app.mainloop();return 0
