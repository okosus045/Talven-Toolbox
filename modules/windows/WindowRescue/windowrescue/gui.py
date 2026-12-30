"""Native read-only geometry and fit preview."""
from .core import collect_windows,demo,write_report,Rect,Window,Monitor,review
import queue,threading,os

def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    bg="#10161e";panel="#1a2634";line="#314353";fg="#e7edf5";muted="#a2afbf";teal="#64d8c6";amber="#f4bd78"
    app=tk.Tk();app.title("WindowRescue");app.geometry("1020x700");app.minsize(700,530);app.configure(bg=bg)
    sty=ttk.Style(app);sty.theme_use("clam");sty.configure(".",background=bg,foreground=fg,font=("Segoe UI",10))
    sty.configure("TButton",background=panel,padding=(11,8),relief="flat");sty.map("TButton",background=[("active",line),("disabled",bg)],foreground=[("disabled",muted)])
    sty.configure("Primary.TButton",background=teal,foreground=bg,font=("Segoe UI",10,"bold"));sty.map("Primary.TButton",background=[("active","#93eadc"),("disabled",panel)])
    sty.configure("TEntry",fieldbackground=panel,foreground=fg);sty.configure("Treeview",fieldbackground=panel,background=panel,foreground=fg,rowheight=26)
    sty.configure("Treeview.Heading",background=line,foreground=fg);sty.map("Treeview",background=[("selected","#36566d")])
    root=ttk.Frame(app,padding=20);root.pack(fill="both",expand=True)
    head=ttk.Frame(root);head.pack(fill="x")
    ttk.Label(head,text="WindowRescue",font=("Segoe UI",24,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO INVENTORY");ttk.Label(head,textvariable=status,foreground=teal).pack(side="right")
    ttk.Label(root,text="Geometry only • preview never moves, resizes or reads window contents",foreground=muted).pack(anchor="w",pady=(0,12))
    top=ttk.Frame(root);top.pack(fill="x")
    scan=ttk.Button(top,text="Scan Windows",style="Primary.TButton",command=lambda:start(collect_windows),state="normal" if os.name=="nt" else "disabled");scan.pack(side="left")
    sample=ttk.Button(top,text="Synthetic demo",command=lambda:show(demo()));sample.pack(side="left",padx=6)
    savebtn=ttk.Button(top,text="Export geometry JSON",command=lambda:save(),state="disabled");savebtn.pack(side="right")
    graph=tk.Canvas(root,bg=panel,height=240,highlightthickness=0);graph.pack(fill="both",expand=True,pady=10);graph.bind("<Configure>",lambda _:draw())
    ttk.Label(root,text="Display: grey  •  Workarea: teal  •  Selected window: amber  •  Fit preview: dashed",foreground=muted).pack(anchor="w")
    body=ttk.Frame(root);body.pack(fill="both",expand=True,pady=6)
    cols=("pid","status","display","work","rect","proposed");tree=ttk.Treeview(body,columns=cols,show="headings",height=6)
    for c,title,w in zip(cols,("PID","STATUS","DISPLAY %","WORKAREA %","CURRENT RECT","FIT PREVIEW"),(55,160,80,85,200,200)):
        tree.heading(c,text=title);tree.column(c,width=w,minwidth=50)
    scroll=ttk.Scrollbar(body,orient="vertical",command=tree.yview);tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y");tree.bind("<<TreeviewSelect>>",lambda _:draw())
    note=tk.StringVar(value="Read-only. Fully covered multi-display windows do not require a fit preview.")
    ttk.Label(root,textvariable=note,foreground=muted,wraplength=950).pack(anchor="w")
    data={"report":None,"busy":False};q=queue.Queue()
    def start(work):
        data["busy"]=True;data["report"]=None;tree.delete(*tree.get_children());graph.delete("all");scan.configure(state="disabled");sample.configure(state="disabled");savebtn.configure(state="disabled");status.set("●  COLLECTING")
        def worker():
            try:q.put((work(),None))
            except Exception as exc:q.put((None,exc))
        threading.Thread(target=worker,daemon=True).start()
    def recttext(r):
        return "—" if not r else f'{r["left"]},{r["top"]} → {r["right"]},{r["bottom"]}'
    def show(r):
        data["report"]=r;tree.delete(*tree.get_children())
        for i,w in enumerate(r["windows"]):
            tree.insert("","end",iid=str(i),values=(w["pid"] or "demo",w["status"].replace("_"," "),f'{w["display_fraction"]*100:.1f}',f'{w["work_fraction"]*100:.1f}',recttext(w["rect"]),recttext(w["proposed_rect"])))
        if r["windows"]:tree.selection_set("0")
        status.set(f'●  {r["source"].replace("_"," ").upper()} / {len(r["windows"])}')
        note.set(" ".join(r["warnings"]) or ("Preview only; demo geometry is synthetic." if r["source"]=="synthetic_demo" else "Preview only."))
        savebtn.configure(state="normal");draw()
    def draw():
        graph.delete("all");r=data["report"]
        if not r:return
        sel=tree.selection();win=r["windows"][int(sel[0])] if sel else None
        rects=[m["display"] for m in r["monitors"]]
        if win:rects.append(win["rect"])
        l=min(x["left"] for x in rects);t=min(x["top"] for x in rects);rr=max(x["right"] for x in rects);b=max(x["bottom"] for x in rects)
        w=max(100,graph.winfo_width());h=max(100,graph.winfo_height());scale=min((w-50)/(rr-l),(h-50)/(b-t));ox=(w-(rr-l)*scale)/2;oy=(h-(b-t)*scale)/2
        def pos(x):return (ox+(x["left"]-l)*scale,oy+(x["top"]-t)*scale,ox+(x["right"]-l)*scale,oy+(x["bottom"]-t)*scale)
        for i,m in enumerate(r["monitors"],1):
            box=pos(m["display"]);graph.create_rectangle(*box,fill=line,outline=muted,width=1)
            graph.create_rectangle(*pos(m["work"]),outline=teal,width=2)
            graph.create_text(box[0]+5,box[1]+5,text=f"Display {i}",fill=fg,anchor="nw")
        if win:
            graph.create_rectangle(*pos(win["rect"]),outline=amber,width=3)
            if win["proposed_rect"]:graph.create_rectangle(*pos(win["proposed_rect"]),outline="#ffffff",dash=(4,4),width=2)
    def poll():
        try:
            r,e=q.get_nowait();data["busy"]=False;scan.configure(state="normal" if os.name=="nt" else "disabled");sample.configure(state="normal")
            if e:status.set("●  UNAVAILABLE");messagebox.showerror("WindowRescue",str(e))
            else:show(r)
        except queue.Empty:pass
        app.after(80,poll)
    def save():
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if path:
            try:write_report(path,data["report"])
            except OSError as exc:messagebox.showerror("Export",str(exc))
    poll();app.mainloop()
