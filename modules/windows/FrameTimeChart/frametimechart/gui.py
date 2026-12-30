"""Native frame-time log review."""
import queue,threading,os
from .core import load,analyze,compare,write_report,Cancelled
def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    bg="#10161e";panel="#1a2634";line="#314353";fg="#e7edf5";muted="#a2afbf";teal="#64d8c6";amber="#f4bd78"
    app=tk.Tk();app.title("FrameTimeChart");app.geometry("1020x730");app.minsize(720,580);app.configure(bg=bg)
    sty=ttk.Style(app);sty.theme_use("clam");sty.configure(".",background=bg,foreground=fg,font=("Segoe UI",10))
    sty.configure("TButton",background=panel,padding=(11,8),relief="flat");sty.map("TButton",background=[("active",line),("disabled",bg)],foreground=[("disabled",muted)])
    sty.configure("Primary.TButton",background=teal,foreground=bg,font=("Segoe UI",10,"bold"));sty.map("Primary.TButton",background=[("active","#93eadc"),("disabled",panel)])
    sty.configure("TEntry",fieldbackground=panel,foreground=fg);sty.configure("TCombobox",fieldbackground=panel,foreground=fg)
    sty.configure("Treeview",fieldbackground=panel,background=panel,foreground=fg,rowheight=26);sty.configure("Treeview.Heading",background=line,foreground=fg)
    root=ttk.Frame(app,padding=20);root.pack(fill="both",expand=True)
    head=ttk.Frame(root);head.pack(fill="x")
    ttk.Label(head,text="FrameTimeChart",font=("Segoe UI",24,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO LOGS");ttk.Label(head,textvariable=status,foreground=teal).pack(side="right")
    ttk.Label(root,text="Offline frame-time comparison • no game launch, graphics injection or GPU stress",foreground=muted).pack(anchor="w",pady=(0,12))
    section=ttk.Frame(root);section.pack(fill="x")
    data={"A":None,"B":None,"report":None,"busy":False};controls_in={}
    for i,key in enumerate(("A","B")):
        box=ttk.Frame(section,padding=(0,0,10,5));box.grid(row=0,column=i,sticky="nsew");section.columnconfigure(i,weight=1)
        title=tk.StringVar(value=f"RUN {key} | no file")
        ttk.Label(box,textvariable=title,font=("Segoe UI",12,"bold")).pack(anchor="w")
        choose=ttk.Button(box,text=f"Choose CSV {key}",command=lambda k=key:pick(k));choose.pack(anchor="w",pady=4)
        frame=tk.StringVar();timev=tk.StringVar(value="None")
        ttk.Label(box,text="Frame time column").pack(anchor="w")
        f=ttk.Combobox(box,textvariable=frame,state="readonly");f.pack(fill="x")
        ttk.Label(box,text="Time column (optional)").pack(anchor="w")
        t=ttk.Combobox(box,textvariable=timev,state="readonly",values=("None",));t.pack(fill="x")
        controls_in[key]=(title,choose,frame,timev,f,t)
        if key=="B":ttk.Button(box,text="Clear B",command=lambda:clear_b()).pack(anchor="e",pady=3)
    settings=ttk.Frame(root);settings.pack(fill="x",pady=8)
    unit=tk.StringVar(value="ms");timeunit=tk.StringVar(value="s");spike=tk.StringVar(value="50")
    for label,var in (("Frame unit",unit),("Time unit",timeunit)):
        ttk.Label(settings,text=label).pack(side="left",padx=(0,4));ttk.Combobox(settings,textvariable=var,values=("ms","us","s"),state="readonly",width=5).pack(side="left",padx=(0,10))
    ttk.Label(settings,text="Spike ≥ ms").pack(side="left");ttk.Entry(settings,textvariable=spike,width=8).pack(side="left",padx=5)
    buttons=ttk.Frame(root);buttons.pack(fill="x")
    go=ttk.Button(buttons,text="Analyze / compare",style="Primary.TButton",command=lambda:run());go.pack(side="left")
    cancel=ttk.Button(buttons,text="Cancel",command=lambda:event.set());cancel.pack(side="left",padx=6)
    savebtn=ttk.Button(buttons,text="Export redacted JSON",command=lambda:save());savebtn.pack(side="right")
    cols=("metric","a","b","delta");tree=ttk.Treeview(root,columns=cols,show="headings",height=9)
    for c,title,w in zip(cols,("METRIC","RUN A","RUN B","B − A"),(230,120,120,110)):tree.heading(c,text=title);tree.column(c,width=w,minwidth=60)
    tree.pack(fill="both",expand=True,pady=8)
    cbar=ttk.Frame(root);cbar.pack(fill="x")
    view=tk.StringVar(value="Spikes / timeline")
    ttk.Label(cbar,text="COARSE DISTRIBUTION / RELATIVE TIMELINE",foreground=muted).pack(side="left")
    v=ttk.Combobox(cbar,textvariable=view,values=("Spikes / timeline","Histogram"),state="readonly",width=20);v.pack(side="right");v.bind("<<ComboboxSelected>>",lambda _:draw())
    graph=tk.Canvas(root,bg=panel,height=145,highlightthickness=0);graph.pack(fill="x",pady=5);graph.bind("<Configure>",lambda _:draw())
    ttk.Label(root,text="1%-low: 1000 / mean of slowest ceil(1% frames). Comparisons require similar recording workloads.",foreground=muted,wraplength=950).pack(anchor="w")
    event=threading.Event();q=queue.Queue()
    def controls():
        for key in controls_in:controls_in[key][1].configure(state="disabled" if data["busy"] else "normal")
        go.configure(state="normal" if not data["busy"] and data["A"] else "disabled")
        cancel.configure(state="normal" if data["busy"] else "disabled");savebtn.configure(state="normal" if not data["busy"] and data["report"] else "disabled")
    def start(kind,work):
        data["busy"]=True;event.clear();status.set("●  WORKING");controls()
        def worker():
            try:q.put((kind,work(),None))
            except Exception as exc:q.put((kind,None,exc))
        threading.Thread(target=worker,daemon=True).start()
    def clear():
        data["report"]=None;tree.delete(*tree.get_children());graph.delete("all")
    def clear_b():
        if data["busy"]:return
        clear();data["B"]=None;title,_,f,t,fc,tc=controls_in["B"];title.set("RUN B | no file");f.set("");t.set("None");fc.configure(values=());tc.configure(values=("None",));controls()
    def pick(key):
        path=filedialog.askopenfilename(filetypes=[("Frame CSV","*.csv"),("All files","*.*")])
        if path:
            clear();data[key]=None;controls_in[key][0].set(f"RUN {key} | {os.path.basename(path)}")
            start(key,lambda:load(path,cancel=event))
    def run():
        opts={}
        try:
            s=float(spike.get())
            for key in ("A","B"):
                if data[key]:
                    f=controls_in[key][2].get();t=controls_in[key][3].get()
                    opts[key]=(data[key],int(f.split(" ",1)[0]),None if t=="None" else int(t.split(" ",1)[0]))
        except ValueError:messagebox.showerror("FrameTimeChart","Select frame columns and enter a numeric threshold");return
        u=unit.get();tu=timeunit.get();clear()
        def work():
            a=analyze(*opts["A"],u,tu,s,event)
            return compare(a,analyze(*opts["B"],u,tu,s,event)) if "B" in opts else a
        start("result",work)
    def reports():
        r=data["report"]
        return [] if not r else [r["a"],r["b"]] if "a" in r else [r]
    def draw():
        graph.delete("all");rs=reports()
        if not rs:return
        w=max(100,graph.winfo_width());h=max(100,graph.winfo_height())
        colors=(teal,amber)
        if view.get()=="Histogram":
            maximum=max(max(r["histogram_counts"]) for r in rs);step=(w-50)/11
            for j,r in enumerate(rs):
                for i,count in enumerate(r["histogram_counts"]):
                    x=35+i*step+j*step/2
                    graph.create_rectangle(x,h-25-count/maximum*(h-42),x+step/2-2,h-25,fill=colors[j],outline="")
            for i,label in enumerate(("0","4","8","12","16.7","25","33.3","50","100","250","1000")):
                graph.create_text(35+i*step,h-10,text=label,fill=muted,anchor="w")
        else:
            top=max(max(r["peak_ms"],r["spike_threshold_ms"]) for r in rs)
            for j,r in enumerate(rs):
                for b in r["bins"]:
                    x=35+(w-50)*(b["index"]+.5)/120+j*1.5
                    y=lambda n:h-24-(h-34)*n/top
                    graph.create_line(x,y(b["min_ms"]),x,y(b["max_ms"]),fill=colors[j],width=2)
                    graph.create_oval(x-1,y(b["max_ms"])-1,x+1,y(b["max_ms"])+1,fill=colors[j],outline="")
            ty=h-24-(h-34)*rs[0]["spike_threshold_ms"]/top
            graph.create_line(35,ty,w-14,ty,fill=fg,dash=(4,4));graph.create_text(5,ty,text=f'{rs[0]["spike_threshold_ms"]:g}',fill=fg,anchor="w")
            graph.create_text(35,h-8,text="START",fill=muted,anchor="w");graph.create_text(w-13,h-8,text="END / per-run normalized",fill=muted,anchor="e")
        graph.create_text(w-18,8,text="A ▬  B ▬" if len(rs)>1 else "RUN A",fill=fg,anchor="ne")
    def poll():
        try:
            kind,value,error=q.get_nowait();data["busy"]=False
            if error:status.set("●  CANCELLED" if isinstance(error,Cancelled) else "●  ERROR");messagebox.showinfo("FrameTimeChart",str(error))
            elif kind in ("A","B"):
                data[kind]=value;status.set("●  LOG READY");_,_,f,t,fc,tc=controls_in[kind]
                vals=[f"{i}  {x}" for i,x in enumerate(value.columns,1)];fc.configure(values=vals);tc.configure(values=["None"]+vals);f.set("");t.set("None")
            else:
                data["report"]=value;status.set("●  REVIEW READY");rs=reports()
                for key,label in (("frames","Valid frames"),("invalid_frames","Invalid frames"),("mean_ms","Mean ms"),("p50_ms","P50 ms"),("p95_ms","P95 ms"),("p99_ms","P99 ms"),("average_fps","Mean throughput FPS"),("one_percent_low_fps","1%-low estimate FPS"),("spikes","Spike frames"),("invalid_timestamps","Invalid timestamps")):
                    a=rs[0][key];b=rs[1][key] if len(rs)>1 else None
                    tree.insert("","end",values=(label,f"{a:.3f}" if isinstance(a,float) else a,"—" if b is None else f"{b:.3f}" if isinstance(b,float) else b,"—" if b is None else f"{b-a:+.3f}"))
                draw()
            controls()
        except queue.Empty:pass
        app.after(80,poll)
    def save():
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if path:
            try:write_report(path,data["report"])
            except OSError as exc:messagebox.showerror("Export",str(exc))
    controls();poll();app.protocol("WM_DELETE_WINDOW",lambda:(event.set(),app.destroy()));app.mainloop()
