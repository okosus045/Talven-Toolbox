"""Native local process tree; no process-control actions."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import sample,human_bytes,human_cpu,save_aggregate
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.mapping=None;self.event=None;self.results=queue.Queue();self.latest=None;self.focus_pid=None
        self.interval=tk.StringVar(value="0.5");self.search=tk.StringVar(value="")
        self.status=tk.StringVar(value="Read-only snapshot • No process-control actions")
        self.summary=tk.StringVar(value="READY FOR PROCESS SAMPLE")
        self.details=tk.StringVar(value="Click a process to inspect its observed parent relation and individual resources.")
        root.title("ProcessMap");root.geometry("1120x700");root.minsize(850,500)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="PROCESSMAP",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="See your process family tree.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Process basename, PID, observed parent relationships and individual RSS/CPU samples.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(0,8))
        self.start=ttk.Button(toolbar,text="Refresh sample",command=self.run,style="Accent.TButton");self.start.pack(side="left",padx=(0,5))
        self.stop=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.stop.pack(side="left",padx=(0,5))
        ttk.Label(toolbar,text="CPU interval (s)",style="Muted.TLabel").pack(side="left",padx=(6,4))
        self.interval_entry=ttk.Spinbox(toolbar,from_=.1,to=3,increment=.1,textvariable=self.interval,width=6);self.interval_entry.pack(side="left",padx=(0,8))
        self.export=ttk.Button(toolbar,text="Save redacted aggregate",command=self.save,state="disabled");self.export.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,8))
        searchrow=ttk.Frame(frame,style="Card.TFrame",padding=(10,6));searchrow.pack(fill="x",pady=(0,6))
        ttk.Label(searchrow,text="Search basename / PID",style="Card.TLabel").pack(side="left",padx=(0,6))
        ttk.Entry(searchrow,textvariable=self.search).pack(side="left",fill="x",expand=True,ipady=3)
        self.focus=ttk.Button(searchrow,text="Focus subtree",command=self.focus_selection,state="disabled");self.focus.pack(side="left",padx=(6,4))
        self.clear=ttk.Button(searchrow,text="All processes",command=self.reset_focus,state="disabled");self.clear.pack(side="left")
        pane=ttk.Frame(frame,style="Card.TFrame",padding=7);pane.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(pane,show="tree headings",columns=("pid","rss","cpu","relation"),height=13)
        self.tree.heading("#0",text="Process basename");self.tree.column("#0",width=270,minwidth=150)
        for key,label,width in (("pid","PID",85),("rss","Individual RSS",125),("cpu","CPU / core",115),("relation","Observed relation",215)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=75,stretch=key=="relation")
        scroll=ttk.Scrollbar(pane,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.tag_configure("orphan",foreground="#ffd18a");self.tree.tag_configure("cycle",foreground="#ff9a91");self.tree.tag_configure("uncertain",foreground="#a5cbff")
        self.tree.bind("<<TreeviewSelect>>",self.select)
        detail=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));detail.pack(fill="x",pady=(8,0))
        ttk.Label(detail,textvariable=self.details,style="Card.TLabel",justify="left",wraplength=1050).pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(9,0))
        self.search.trace_add("write",lambda *_:self.populate())
        root.protocol("WM_DELETE_WINDOW",self.close)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TSpinbox",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,arrowcolor=TEXT)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def run(self):
        try:
            interval=float(self.interval.get())
            if not .1<=interval<=3:raise ValueError("Sampling interval must be 0.1–3 seconds")
        except ValueError as exc:messagebox.showwarning("ProcessMap",str(exc));return
        self.event=threading.Event();event=self.event;self.latest=None
        self.start.configure(state="disabled");self.stop.configure(state="normal");self.export.configure(state="disabled");self.interval_entry.configure(state="disabled")
        self.progress.start(12);self.summary.set("SAMPLING IN PROGRESS")
        def worker():
            try:self.results.put((True,sample(interval,event,lambda s:setattr(self,"latest",s))))
            except Exception as exc:self.results.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        if self.latest:self.status.set(self.latest+"…")
        try:ok,item=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.start.configure(state="normal");self.stop.configure(state="disabled");self.interval_entry.configure(state="normal")
        if not ok:self.status.set(item);self.summary.set("SAMPLE NOT COMPLETE");return
        self.mapping=item;self.focus_pid=None;self.populate();self.export.configure(state="normal")
        self.status.set("Snapshot complete • RSS is not summed; CPU is percent of one logical CPU")
    def populate(self):
        if self.mapping is None:return
        m=self.mapping
        self.tree.delete(*self.tree.get_children())
        roots=[self.focus_pid] if self.focus_pid in m.processes else m.roots
        scope=set();stack=list(roots)
        while stack:
            pid=stack.pop();scope.add(pid);stack.extend(m.children[pid])
        q=self.search.get().strip().casefold()
        if q:
            visible={pid for pid in scope if q in (m.processes[pid].name or "").casefold() or q==str(pid)}
            for pid in list(visible):
                parent=m.processes[pid].parent
                while parent is not None and parent in scope and parent not in visible:
                    visible.add(parent);parent=m.processes[parent].parent
        else:visible=scope
        stack=[(pid,"",0) for pid in reversed(roots)]
        while stack:
            pid,parent,depth=stack.pop()
            if pid not in visible:continue
            row=m.processes[pid]
            tags=()
            if row.relation=="cycle":tags=("cycle",)
            elif row.parent is None and row.relation!="root":tags=("orphan",)
            elif row.relation=="linked-identity-uncertain":tags=("uncertain",)
            ident=str(pid)
            self.tree.insert(parent,"end",iid=ident,text=row.name or "[unknown]",values=(pid,human_bytes(row.rss),human_cpu(row.cpu_percent),row.relation),tags=tags,open=bool(q) or depth<1)
            stack.extend((child,ident,depth+1) for child in reversed(m.children[pid]))
        self.summary.set(f"{'COMPLETE' if m.complete else 'PARTIAL'}  |  {len(m.processes):,} OBSERVED   {len(visible):,} SHOWN  |  "+("FOCUSED SUBTREE" if self.focus_pid is not None else "ALL PROCESS ROOTS"))
        self.clear.configure(state="normal" if self.focus_pid is not None or q else "disabled")
        self.focus.configure(state="disabled")
    def select(self,_=None):
        sel=self.tree.selection()
        if not sel or self.mapping is None:self.focus.configure(state="disabled");return
        p=self.mapping.processes[int(sel[0])]
        self.details.set(f"PID {p.pid} • {p.name or '[unknown]'} • observed PPID {p.ppid if p.ppid is not None else 'unknown'}\nIndividual RSS {human_bytes(p.rss)} • CPU {human_cpu(p.cpu_percent)} • {p.relation} • CPU state: {p.sampling}")
        self.focus.configure(state="normal")
    def focus_selection(self):
        sel=self.tree.selection()
        if sel and self.mapping:
            self.focus_pid=int(sel[0]);self.search.set("");self.populate()
    def reset_focus(self):
        self.focus_pid=None;self.search.set("");self.populate()
    def cancel(self):
        if self.event is not None:self.event.set();self.stop.configure(state="disabled");self.status.set("Cancelling observation…")
    def close(self):
        if self.event is not None:self.cancel()
        self.root.destroy()
    def save(self):
        if self.mapping is None:return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_aggregate(self.mapping,Path(path));self.status.set("Redacted aggregate saved • No process names or PIDs exported")
            except Exception as exc:messagebox.showerror("ProcessMap",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
