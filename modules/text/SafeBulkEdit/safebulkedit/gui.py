"""Native local preview and explicit export."""
import queue,threading,os
from .core import preview,counts,local_diff,export,Cancelled
def launch():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    bg="#10161e";panel="#1a2634";line="#314353";fg="#e7edf5";muted="#a2afbf";teal="#64d8c6"
    app=tk.Tk();app.title("SafeBulkEdit");app.geometry("1020x740");app.minsize(650,570);app.configure(bg=bg)
    sty=ttk.Style(app);sty.theme_use("clam");sty.configure(".",background=bg,foreground=fg,font=("Segoe UI",10))
    sty.configure("TButton",background=panel,padding=(11,8),relief="flat");sty.map("TButton",background=[("active",line),("disabled",bg)],foreground=[("disabled",muted)])
    sty.configure("Primary.TButton",background=teal,foreground=bg,font=("Segoe UI",10,"bold"));sty.map("Primary.TButton",background=[("active","#93eadc"),("disabled",panel)])
    sty.configure("TEntry",fieldbackground=panel,foreground=fg);sty.configure("Treeview",fieldbackground=panel,background=panel,foreground=fg,rowheight=26)
    sty.configure("Treeview.Heading",background=line,foreground=fg);sty.map("Treeview",background=[("selected","#36566d")])
    root=ttk.Frame(app,padding=20);root.pack(fill="both",expand=True)
    head=ttk.Frame(root);head.pack(fill="x")
    ttk.Label(head,text="SafeBulkEdit",font=("Segoe UI",24,"bold")).pack(side="left")
    status=tk.StringVar(value="●  NO FILES");ttk.Label(head,textvariable=status,foreground=teal).pack(side="right")
    ttk.Label(root,text="Literal find and replace • originals untouched • export only to empty directory",foreground=muted).pack(anchor="w",pady=(0,12))
    top=ttk.Frame(root);top.pack(fill="x")
    choose=ttk.Button(top,text="Choose text files",command=lambda:pick());choose.pack(side="left")
    selected=tk.StringVar(value="0 files");ttk.Label(top,textvariable=selected,foreground=muted).pack(side="left",padx=10)
    inputs=ttk.Frame(root);inputs.pack(fill="x",pady=8)
    for i,title in enumerate(("FIND (literal)","REPLACE WITH (literal)")):
        inputs.columnconfigure(i,weight=1);ttk.Label(inputs,text=title).grid(row=0,column=i,sticky="w")
    find=tk.Text(inputs,height=3,bg=panel,fg=fg,insertbackground=fg,highlightthickness=0,wrap="none",font=("Consolas",11));find.grid(row=1,column=0,sticky="ew",padx=(0,8))
    replace=tk.Text(inputs,height=3,bg=panel,fg=fg,insertbackground=fg,highlightthickness=0,wrap="none",font=("Consolas",11));replace.grid(row=1,column=1,sticky="ew")
    buttons=ttk.Frame(root);buttons.pack(fill="x",pady=4)
    go=ttk.Button(buttons,text="Preview replacements",style="Primary.TButton",command=lambda:run());go.pack(side="left")
    cancel=ttk.Button(buttons,text="Cancel",command=lambda:event.set());cancel.pack(side="left",padx=6)
    savebtn=ttk.Button(buttons,text="Export preview to empty folder",command=lambda:save());savebtn.pack(side="right")
    cols=("file","matches","changed","input","output");tree=ttk.Treeview(root,columns=cols,show="headings",height=6)
    for c,title,w in zip(cols,("FILE","MATCHES","CHANGED","INPUT BYTES","OUTPUT BYTES"),(280,90,90,120,120)):tree.heading(c,text=title);tree.column(c,width=w,minwidth=60)
    tree.pack(fill="x",pady=8);tree.bind("<<TreeviewSelect>>",lambda _:draw())
    ttk.Label(root,text="LOCAL DIFF / selected file (may contain confidential text)",foreground=muted).pack(anchor="w")
    diff=tk.Text(root,height=11,bg=panel,fg=fg,highlightthickness=0,wrap="none",font=("Consolas",10),state="disabled");diff.pack(fill="both",expand=True,pady=5)
    diff.tag_configure("add",foreground=teal);diff.tag_configure("remove",foreground="#f5a78b")
    note=tk.StringVar(value="UTF-8 only; preserve untouched newline bytes and BOM. Blank replacement deletes matches in copies.")
    ttk.Label(root,textvariable=note,foreground=muted,wraplength=920).pack(anchor="w",pady=6)
    data={"files":(),"edits":None,"busy":False};event=threading.Event();q=queue.Queue()
    def controls():
        choose.configure(state="disabled" if data["busy"] else "normal")
        go.configure(state="normal" if not data["busy"] and data["files"] else "disabled")
        cancel.configure(state="normal" if data["busy"] else "disabled")
        savebtn.configure(state="normal" if not data["busy"] and data["edits"] else "disabled")
        for t in (find,replace):t.configure(state="disabled" if data["busy"] else "normal")
    def clear():
        data["edits"]=None;tree.delete(*tree.get_children());diff.configure(state="normal");diff.delete("1.0","end");diff.configure(state="disabled")
    def changed(_):
        if not data["busy"] and data["edits"] and data.get("criteria")!=(find.get("1.0","end-1c"),replace.get("1.0","end-1c")):
            clear();status.set("●  PREVIEW REQUIRED");controls()
    find.bind("<KeyRelease>",changed);replace.bind("<KeyRelease>",changed)
    def pick():
        paths=filedialog.askopenfilenames(filetypes=[("Text files","*.txt *.md *.csv *.json *.py *.ini *.log *.xml *.yaml *.yml"),("All files","*.*")])
        if paths:
            clear();data["files"]=paths;selected.set(f"{len(paths)} files selected");status.set("●  READY TO PREVIEW");controls()
    def start(kind,work):
        data["busy"]=True;event.clear();status.set("●  WORKING");controls()
        def worker():
            try:q.put((kind,work(),None))
            except Exception as exc:q.put((kind,None,exc))
        threading.Thread(target=worker,daemon=True).start()
    def run():
        a=find.get("1.0","end-1c");b=replace.get("1.0","end-1c")
        clear();paths=data["files"];data["criteria"]=(a,b)
        start("preview",lambda:preview(paths,a,b,event))
    def draw():
        diff.configure(state="normal");diff.delete("1.0","end")
        sel=tree.selection()
        if sel and data["edits"]:
            for line in local_diff(data["edits"][int(sel[0])]).splitlines(keepends=True):diff.insert("end",line,"add" if line.startswith("+") else "remove" if line.startswith("-") else ())
        diff.configure(state="disabled")
    def save():
        if data.get("criteria")!=(find.get("1.0","end-1c"),replace.get("1.0","end-1c")):
            clear();controls();messagebox.showinfo("SafeBulkEdit","Inputs changed; preview again");return
        path=filedialog.askdirectory(mustexist=True)
        if path and messagebox.askyesno("Confirm export","Create copies in the chosen empty folder? Originals will not change. On interruption partial copies may remain."):
            edits=data["edits"];start("export",lambda:export(edits,path,event))
    def poll():
        try:
            kind,value,error=q.get_nowait();data["busy"]=False
            if error:status.set("●  CANCELLED" if isinstance(error,Cancelled) else "●  ERROR");messagebox.showinfo("SafeBulkEdit",str(error))
            elif kind=="preview":
                data["edits"]=value;summary=counts(value);status.set(f'●  {summary["total_matches"]} MATCHES')
                for i,e in enumerate(value):tree.insert("","end",iid=str(i),values=(e.filename,e.count,"Yes" if e.old!=e.new else "No",len(e.old),len(e.new)))
                if value:tree.selection_set("0");draw()
            else:status.set("●  EXPORTED");note.set(f'{value["files"]} copies created. Originals unchanged.')
            controls()
        except queue.Empty:pass
        app.after(80,poll)
    controls();poll();app.protocol("WM_DELETE_WINDOW",lambda:(event.set(),app.destroy()));app.mainloop()
