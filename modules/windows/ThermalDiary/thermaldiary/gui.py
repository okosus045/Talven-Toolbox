"""Native offline CSV sensor dashboard."""
import threading,queue
from .core import load,analyze,write_report,Cancelled
def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    bg="#10161e";panel="#1a2634";line="#314353";fg="#e7edf5";muted="#a2afbf";teal="#64d8c6";amber="#f4bd78"
    app=tk.Tk();app.title("ThermalDiary");app.geometry("1020x740");app.minsize(700,620);app.configure(bg=bg)
    sty=ttk.Style(app);sty.theme_use("clam");sty.configure(".",background=bg,foreground=fg,font=("Segoe UI",10))
    sty.configure("TButton",background=panel,padding=(11,8),relief="flat");sty.map("TButton",background=[("active",line),("disabled",bg)],foreground=[("disabled",muted)])
    sty.configure("Primary.TButton",background=teal,foreground=bg,font=("Segoe UI",10,"bold"));sty.map("Primary.TButton",background=[("active","#93eadc"),("disabled",panel)])
    sty.configure("TEntry",fieldbackground=panel,foreground=fg);sty.configure("TCombobox",fieldbackground=panel,foreground=fg)
    sty.configure("Treeview",fieldbackground=panel,background=panel,foreground=fg,rowheight=26)
    sty.configure("Treeview.Heading",background=line,foreground=fg);sty.map("Treeview",background=[("selected","#36566d")])
    root=ttk.Frame(app,padding=20);root.pack(fill="both",expand=True)
    head=ttk.Frame(root);head.pack(fill="x")
    ttk.Label(head,text="ThermalDiary",font=("Segoe UI",24,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO LOG SELECTED");ttk.Label(head,textvariable=status,foreground=teal).pack(side="right")
    ttk.Label(root,text="Recorded temperature only • no hardware access or settings changes",foreground=muted).pack(anchor="w",pady=(0,12))
    top=ttk.Frame(root);top.pack(fill="x")
    choose=ttk.Button(top,text="Choose CSV",command=lambda:pick());choose.pack(side="left")
    ttk.Label(top,text="Date format").pack(side="left",padx=(14,4))
    order=tk.StringVar(value="auto");orderbox=ttk.Combobox(top,textvariable=order,values=("auto","dmy","mdy"),state="readonly",width=8);orderbox.pack(side="left")
    filename=tk.StringVar(value="No file");ttk.Label(top,textvariable=filename,foreground=muted).pack(side="left",padx=12)
    settings=ttk.Frame(root);settings.pack(fill="x",pady=8)
    threshold=tk.StringVar(value="80");gap=tk.StringVar(value="10");unit=tk.StringVar(value="C")
    for label,var in (("Threshold °C",threshold),("Max gap s",gap)):
        ttk.Label(settings,text=label).pack(side="left",padx=(0,5));ttk.Entry(settings,textvariable=var,width=7).pack(side="left",padx=(0,12))
    ttk.Label(settings,text="Inputs").pack(side="left",padx=4);ttk.Combobox(settings,textvariable=unit,values=("C","F"),state="readonly",width=4).pack(side="left")
    buttons=ttk.Frame(root);buttons.pack(fill="x",pady=6)
    go=ttk.Button(buttons,text="Analyze selected",style="Primary.TButton",command=lambda:run());go.pack(side="left")
    cancel=ttk.Button(buttons,text="Cancel",command=lambda:event.set());cancel.pack(side="left",padx=7)
    export=ttk.Button(buttons,text="Export redacted JSON",command=lambda:save());export.pack(side="right")
    body=ttk.Frame(root);body.pack(fill="both",expand=True)
    left=ttk.Frame(body);left.pack(side="left",fill="both",padx=(0,10))
    ttk.Label(left,text="TEMPERATURE COLUMNS",foreground=muted).pack(anchor="w")
    ls=tk.Listbox(left,selectmode="extended",exportselection=False,bg=panel,fg=fg,highlightthickness=0,selectbackground="#36566d",width=30);ls.pack(fill="both",expand=True)
    ttk.Label(left,text="Select only temperature sensors",foreground=muted).pack(anchor="w",pady=5)
    right=ttk.Frame(body);right.pack(side="left",fill="both",expand=True)
    ttk.Label(right,text="SAMPLE STATISTICS / °C",foreground=muted).pack(anchor="w")
    cols=("column","peak","p95","above","unknown")
    tree=ttk.Treeview(right,columns=cols,show="headings",height=6)
    for c,title in zip(cols,("COLUMN","PEAK","P95","ABOVE (s)","UNKNOWN (s)")):tree.heading(c,text=title);tree.column(c,width=90,minwidth=60)
    tree.pack(fill="both",expand=True);tree.bind("<<TreeviewSelect>>",lambda _:draw())
    graph=tk.Canvas(right,bg=panel,highlightthickness=0,height=185);graph.pack(fill="x",pady=8);graph.bind("<Configure>",lambda _:draw())
    note=tk.StringVar(value="P95 uses nearest rank; elapsed time above threshold is estimated only across valid bounded intervals.")
    ttk.Label(root,textvariable=note,foreground=muted,wraplength=920).pack(anchor="w",pady=(10,0))
    data={"log":None,"report":None,"busy":False};event=threading.Event();q=queue.Queue()
    def controls():
        choose.configure(state="disabled" if data["busy"] else "normal")
        go.configure(state="normal" if not data["busy"] and data["log"] else "disabled")
        cancel.configure(state="normal" if data["busy"] else "disabled")
        export.configure(state="normal" if not data["busy"] and data["report"] else "disabled")
    def start(kind,work):
        data["busy"]=True;event.clear();status.set("●  WORKING");controls()
        def worker():
            try:q.put((kind,work(),None))
            except Exception as exc:q.put((kind,None,exc))
        threading.Thread(target=worker,daemon=True).start()
    def pick():
        path=filedialog.askopenfilename(filetypes=[("Sensor CSV","*.csv"),("All files","*.*")])
        if path:
            import os
            filename.set(os.path.basename(path));data.update(log=None,report=None);ls.delete(0,"end");tree.delete(*tree.get_children());graph.delete("all")
            o=order.get();start("load",lambda:load(path,o,event))
    def run():
        ids=[i+1 for i in ls.curselection()]
        try:t=float(threshold.get());g=float(gap.get())
        except ValueError:messagebox.showerror("Threshold","Enter numeric values");return
        u=unit.get();log=data["log"];data["report"]=None;tree.delete(*tree.get_children());graph.delete("all")
        start("analyze",lambda:analyze(log,ids,t,g,u,event))
    def draw():
        graph.delete("all");report=data["report"]
        if not report:return
        sel=tree.selection();idx=int(sel[0]) if sel else 0
        rec=report["columns"][idx];bins=rec["bins"]
        w=max(100,graph.winfo_width());h=max(100,graph.winfo_height());t=report["threshold_c"]
        if not bins:graph.create_text(w/2,h/2,text="No valid samples",fill=muted);return
        lo=min(t,min(b["min_c"] for b in bins));hi=max(t,max(b["max_c"] for b in bins));hi=max(lo+1,hi)
        def y(v):return h-24-(h-44)*(v-lo)/(hi-lo)
        graph.create_line(44,y(t),w-14,y(t),fill=amber,dash=(4,4));graph.create_text(4,y(t),text=f"{t:g}°",fill=amber,anchor="w")
        for b in bins:
            x=44+(w-60)*(b["index"]+.5)/120
            graph.create_line(x,y(b["min_c"]),x,y(b["max_c"]),fill=teal,width=max(2,(w-60)/120*.8));graph.create_oval(x-1,y(b["max_c"])-1,x+1,y(b["max_c"])+1,fill=teal,outline="")
        graph.create_text(44,h-8,text="0 s",fill=muted,anchor="w");graph.create_text(w-12,h-8,text=f'{report["span_seconds"]:g} s',fill=muted,anchor="e")
    def poll():
        try:
            kind,value,error=q.get_nowait();data["busy"]=False
            if error:status.set("●  CANCELLED" if isinstance(error,Cancelled) else "●  ERROR");messagebox.showinfo("ThermalDiary",str(error))
            elif kind=="load":
                data["log"]=value;status.set("●  LOG LOADED")
                for i,name in enumerate(value.columns,1):ls.insert("end",f"{i}  {name}")
            else:
                data["report"]=value;status.set("●  REVIEW READY");tree.delete(*tree.get_children())
                for i,c in enumerate(value["columns"]):
                    tree.insert("","end",iid=str(i),values=(c["column"],c["peak_c"],c["p95_c"],c["above_seconds"],c["unknown_seconds"]))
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
