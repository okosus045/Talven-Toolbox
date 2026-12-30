"""Native Tk print-sheet preview and explicit export."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,font as tkfont
from .core import Layout,assess,svg,png,save_new,validate_labels

BG="#131a22"; PANEL="#1d2935"; FG="#dae7f1"; ACCENT="#8fdacc"
def run():
    root=tk.Tk(); root.title("LabelSheet — Printable labels"); root.geometry("1060x760"); root.minsize(760,590); root.configure(bg=BG)
    style=ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame",background=BG); style.configure("TLabel",background=BG,foreground=FG,font=("Segoe UI",10))
    style.configure("TButton",background=PANEL,foreground=FG,padding=(10,7),font=("Segoe UI",10),borderwidth=0)
    style.map("TButton",background=[("active","#31485b")])
    style.configure("TEntry",fieldbackground=PANEL,foreground=FG,insertcolor=FG,padding=6)
    body=ttk.Frame(root,padding=18); body.pack(fill="both",expand=True)
    tk.Label(body,text="LabelSheet",bg=BG,fg=FG,font=("Segoe UI",24,"bold")).pack(anchor="w")
    tk.Label(body,text="PRINTABLE LABELS / A4 OR LETTER / LOCAL ONLY",bg=BG,fg=ACCENT,font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(0,12))
    cols=ttk.Frame(body); cols.pack(fill="both",expand=True)
    left=ttk.Frame(cols); left.pack(side="left",fill="both",expand=False,padx=(0,14))
    right=ttk.Frame(cols); right.pack(side="left",fill="both",expand=True)
    vars={k:tk.StringVar(value=v) for k,v in {"paper":"A4","rows":"8","columns":"3","margin_mm":"10","gap_mm":"2","padding_mm":"2","font_pt":"12","dpi":"300"}.items()}
    options=ttk.Frame(left); options.pack(fill="x")
    fields=[("paper","Paper"),("rows","Rows"),("columns","Columns"),("margin_mm","Margin mm"),("gap_mm","Gap mm"),("padding_mm","Padding mm"),("font_pt","Font pt"),("dpi","PNG DPI")]
    for i,(k,label) in enumerate(fields):
        ttk.Label(options,text=label).grid(row=i,column=0,sticky="w",pady=2,padx=(0,8))
        widget=ttk.Combobox(options,textvariable=vars[k],values=["A4","Letter"],state="readonly",width=12) if k=="paper" else ttk.Entry(options,textvariable=vars[k],width=14)
        widget.grid(row=i,column=1,sticky="ew",pady=2)
    ttk.Label(left,text="One label per line").pack(anchor="w",pady=(10,3))
    editor=tk.Text(left,bg=PANEL,fg=FG,insertbackground=FG,height=8,width=29,relief="flat",padx=8,pady=8,wrap="none")
    editor.pack(fill="both",expand=True)
    actions=ttk.Frame(left); actions.pack(fill="x",pady=(8,0))
    canvas=tk.Canvas(right,bg="#263442",highlightthickness=0); canvas.pack(fill="both",expand=True)
    status=tk.StringVar(value="Enter label text, then update preview")
    tk.Label(body,textvariable=status,bg=BG,fg=ACCENT,anchor="w",justify="left",wraplength=700,font=("Segoe UI",10,"bold")).pack(fill="x",pady=(9,0))
    state=None
    def current():
        try:
            v={k:x.get() for k,x in vars.items()}
            layout=Layout(v["paper"],int(v["rows"]),int(v["columns"]),float(v["margin_mm"]),float(v["gap_mm"]),float(v["padding_mm"]),float(v["font_pt"]),int(v["dpi"]))
        except ValueError: raise ValueError("Check numeric geometry values") from None
        raw=editor.get("1.0","end-1c")
        labels=validate_labels(raw.splitlines() if raw else [])
        return layout,labels,assess(layout,labels)
    def draw(_=None):
        canvas.delete("all")
        if state is None: return
        layout,labels,report=state
        w,h,cw,ch=layout.geometry()
        scale=min(max(1,canvas.winfo_width()-32)/w,max(1,canvas.winfo_height()-32)/h)
        ox=(canvas.winfo_width()-w*scale)/2; oy=(canvas.winfo_height()-h*scale)/2
        canvas.create_rectangle(ox,oy,ox+w*scale,oy+h*scale,fill="white",outline="")
        font=tkfont.Font(root=root,family="Segoe UI",size=-max(1,round(layout.font_pt*25.4/72*scale)))
        overflow=set(report["overflow_labels"])
        for i in range(layout.rows*layout.columns):
            x,y,cw,ch=layout.cell(i); l,t=ox+x*scale,oy+y*scale; r,b=l+cw*scale,t+ch*scale
            canvas.create_rectangle(l,t,r,b,outline="#d08028" if i+1 in overflow else "#84939d")
            if i<len(labels):
                value=labels[i]; allowed=max(0,(cw-2*layout.padding_mm)*scale)
                # Preview is confined to the cell. The full value stays in editor.
                if font.metrics("linespace")>(ch-2*layout.padding_mm)*scale or allowed<font.measure("…"):
                    continue
                if font.measure(value)>allowed:
                    lo,hi=0,len(value)
                    while lo<hi:
                        mid=(lo+hi+1)//2
                        if font.measure(value[:mid]+"…")<=allowed: lo=mid
                        else: hi=mid-1
                    value=value[:lo]+"…"
                canvas.create_text((l+r)/2,(t+b)/2,text=value,font=font,fill="#111")
    def update():
        nonlocal state
        try: state=current()
        except ValueError as exc:
            state=None; draw(); status.set(str(exc)); return
        layout,labels,report=state
        status.set(f"{report['width_mm']:g} × {report['height_mm']:g} mm • cell {report['cell_width_mm']:.2f} × {report['cell_height_mm']:.2f} mm • {len(labels)}/{report['capacity']} labels • extra {report['extra_labels']} • possible text overflow {len(report['overflow_labels'])}\n{report['measurement']}")
        draw()
    def export(kind):
        try:
            layout,labels,report=current()
            if report["extra_labels"]: raise ValueError("More labels than sheet cells")
            allow=False
            if report["overflow_labels"]:
                allow=messagebox.askyesno("Text may not fit","Some labels may be clipped. Export anyway?")
                if not allow:return
            path=filedialog.asksaveasfilename(title="Save new label sheet",defaultextension="."+kind,filetypes=[(kind.upper(),"*."+kind)])
            if not path:return
            if not path.lower().endswith("."+kind): raise ValueError("Choose ."+kind+" destination")
            save_new(path,svg(layout,labels,allow) if kind=="svg" else png(layout,labels,allow))
            update(); messagebox.showinfo("LabelSheet","Saved new sheet. Print at actual size (100%), not fit-to-page.")
        except ValueError as exc: messagebox.showwarning("LabelSheet",str(exc))
    ttk.Button(actions,text="Preview",command=update).pack(side="left")
    ttk.Button(actions,text="SVG…",command=lambda:export("svg")).pack(side="left",padx=5)
    ttk.Button(actions,text="PNG…",command=lambda:export("png")).pack(side="left")
    canvas.bind("<Configure>",draw)
    root.after(100,update); root.mainloop()
