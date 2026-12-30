"""Native page-number arranger. No PDF text extraction or rendering."""
from pathlib import Path
import queue
import threading
from .core import prepare,preview_text,export,Cancelled,PDFError

BG="#10161e"; PANEL="#1a2634"; LINE="#314353"; TEXT="#e7edf5"; MUTED="#a2afbf"; TEAL="#64d8c6"; AMBER="#f4bd78"


def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    app=tk.Tk();app.title("PaperArrange");app.geometry("900x690");app.minsize(630,550);app.configure(bg=BG)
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
    ttk.Label(head,text="PaperArrange",font=("Segoe UI",23,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO INPUT")
    status_label=ttk.Label(head,textvariable=status,foreground=MUTED);status_label.pack(side="right",pady=8)
    ttk.Label(shell,text="Merge and reorder static PDF pages • by number only • original files untouched",foreground=MUTED).pack(anchor="w",pady=(0,12))
    count=tk.StringVar(value="0 parts • no preview")
    ttk.Label(shell,textvariable=count,font=("Segoe UI",16,"bold"),foreground=TEAL).pack(anchor="w")
    buttons=ttk.Frame(shell);buttons.pack(fill="x",pady=(8,6))
    add_btn=ttk.Button(buttons,text="+ Add PDF",style="Primary.TButton",command=lambda:add());add_btn.pack(side="left",padx=(0,7))
    up_btn=ttk.Button(buttons,text="↑ Move up",command=lambda:move(-1));up_btn.pack(side="left",padx=(0,7))
    down_btn=ttk.Button(buttons,text="↓ Move down",command=lambda:move(1));down_btn.pack(side="left",padx=(0,7))
    remove_btn=ttk.Button(buttons,text="Remove part",command=lambda:remove());remove_btn.pack(side="left")
    pane=ttk.Frame(shell);pane.pack(fill="x")
    table=ttk.Treeview(pane,columns=("part","file","pages"),show="headings",height=6,selectmode="browse")
    for col,name,w in (("part","PART",60),("file","PDF BASENAME",280),("pages","PAGE SELECTION",220)):
        table.heading(col,text=name);table.column(col,width=w,minwidth=60,stretch=col!="part")
    table.grid(row=0,column=0,sticky="nsew")
    scrollbar=ttk.Scrollbar(pane,orient="vertical",command=table.yview);scrollbar.grid(row=0,column=1,sticky="ns")
    table.configure(yscrollcommand=scrollbar.set);pane.columnconfigure(0,weight=1);pane.rowconfigure(0,weight=1)
    edit=ttk.Frame(shell);edit.pack(fill="x",pady=(7,8))
    ttk.Label(edit,text="Selected part pages:").pack(side="left")
    spec=tk.StringVar(value="all")
    ttk.Entry(edit,textvariable=spec,width=28).pack(side="left",padx=7)
    apply_btn=ttk.Button(edit,text="Set pages",command=lambda:set_pages());apply_btn.pack(side="left")
    ttk.Label(edit,text="all / 3,1,5-2",foreground=MUTED).pack(side="left",padx=6)
    row=ttk.Frame(shell);row.pack(fill="x",pady=(2,8))
    preview_btn=ttk.Button(row,text="Validate + preview",style="Primary.TButton",command=lambda:preview());preview_btn.pack(side="left",padx=(0,7))
    cancel_btn=ttk.Button(row,text="Cancel",command=lambda:cancel(),state="disabled");cancel_btn.pack(side="left")
    export_btn=ttk.Button(row,text="Export new PDF",command=lambda:save(),state="disabled");export_btn.pack(side="right")
    output=tk.Text(shell,height=11,bg=PANEL,fg=TEXT,insertbackground=TEXT,selectbackground=LINE,relief="flat",wrap="word",padx=12,pady=9,font=("Consolas",10))
    output.pack(fill="both",expand=True)
    def show(s):
        output.configure(state="normal");output.delete("1.0","end");output.insert("1.0",s);output.configure(state="disabled")
    show("Add PDF parts. Reorder parts and choose page numbers, then validate/preview the exact output sequence. Interactive PDFs, annotations, attachments and encrypted inputs are refused. No contents rendered.")
    footer=tk.StringVar(value="Use trusted static PDFs. This utility is not a malicious-file sanitizer.")
    ttk.Label(shell,textvariable=footer,foreground=MUTED,wraplength=840).pack(anchor="w",pady=(8,0))
    state={"parts":[],"plan":None,"busy":False,"event":None,"closing":False}
    updates=queue.Queue()
    def controls():
        active=state["busy"];status="disabled" if active else "normal"
        for btn in (add_btn,up_btn,down_btn,remove_btn,apply_btn,preview_btn):btn.configure(state=status)
        cancel_btn.configure(state="normal" if active else "disabled")
        export_btn.configure(state="normal" if not active and state["plan"] else "disabled")
    def index():
        sel=table.selection()
        return int(sel[0]) if sel else None
    def select(_=None):
        idx=index()
        if idx is not None and idx<len(state["parts"]):spec.set(state["parts"][idx][1])
    table.bind("<<TreeviewSelect>>",select)
    def refresh(idx=None):
        state["plan"]=None;table.delete(*table.get_children())
        for i,(path,pages) in enumerate(state["parts"]):
            table.insert("","end",iid=str(i),values=(i+1,Path(path).name,pages))
        if idx is not None and 0<=idx<len(state["parts"]):table.selection_set(str(idx));select()
        count.set(f'{len(state["parts"])} parts • preview required')
        controls()
    def add():
        paths=filedialog.askopenfilenames(filetypes=[("PDF","*.pdf")])
        if not paths:return
        if len(state["parts"])+len(paths)>16:messagebox.showerror("Limit","At most 16 input parts.");return
        for path in paths:state["parts"].append((path,"all"))
        refresh(len(state["parts"])-1)
    def move(n):
        idx=index()
        if idx is None or not 0<=idx+n<len(state["parts"]):return
        parts=state["parts"];parts[idx],parts[idx+n]=parts[idx+n],parts[idx];refresh(idx+n)
    def remove():
        idx=index()
        if idx is not None:state["parts"].pop(idx);refresh(min(idx,len(state["parts"])-1))
    def set_pages():
        idx=index()
        if idx is not None:
            state["parts"][idx]=(state["parts"][idx][0],spec.get());refresh(idx)
    def start_job(kind,fn):
        state["busy"]=True;state["event"]=threading.Event();event=state["event"];controls()
        status.set("●  VALIDATING" if kind=="preview" else "●  EXPORTING");status_label.configure(foreground=TEAL)
        def worker():
            try:updates.put((kind,fn(event.is_set),None))
            except Cancelled:updates.put((kind,None,"cancelled"))
            except PDFError as exc:updates.put((kind,None,str(exc)))
            except OSError:updates.put((kind,None,"Cannot access selected input or create new output."))
            except Exception:updates.put((kind,None,"Unsupported PDF structure."))
        threading.Thread(target=worker,daemon=False).start()
    def preview():
        parts=list(state["parts"])
        if not parts:messagebox.showwarning("No input","Add at least one PDF.");return
        state["plan"]=None;start_job("preview",lambda cancel:prepare(parts,cancel))
    def cancel():
        if state["event"]:state["event"].set();cancel_btn.configure(state="disabled");status.set("●  STOPPING")
    def save():
        if not state["plan"]:return
        if not messagebox.askyesno("Privacy warning", "Selected pages may retain unused/shared resources from omitted pages. This is not a privacy sanitizer. Export a new PDF?", parent=app):return
        target=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF","*.pdf")])
        if target:
            plan=state["plan"];start_job("export",lambda cancel:export(plan,target,cancel))
    def pulse():
        try:kind,data,error=updates.get_nowait()
        except queue.Empty:pass
        else:
            state["busy"]=False
            if error:status.set("●  CANCELLED" if error=="cancelled" else "●  REFUSED");status_label.configure(foreground=AMBER);footer.set(error)
            elif kind=="preview":
                state["plan"]=data;count.set(f'{len(data.readers)} parts • {data.output_pages} output pages')
                show(preview_text(data));status.set("●  PREVIEW READY");status_label.configure(foreground=TEAL);footer.set("Page order validated. Export creates a new file from this in-memory snapshot.")
            else:status.set("●  SAVED");status_label.configure(foreground=TEAL);footer.set(f"Verified new PDF with {data} pages. Original files untouched.")
            controls()
            if state["closing"]:app.destroy();return
        app.after(100,pulse)
    def close():
        if state["busy"]:state["closing"]=True;cancel()
        else:app.destroy()
    app.protocol("WM_DELETE_WINDOW",close)
    pulse();app.mainloop();return 0
