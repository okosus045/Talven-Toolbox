"""Native preview-only folder organization planner. No apply action."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import builtin,parse_rules,rules_text,plan,save_report,clean_display
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"

class Window:
    def __init__(self,root):
        self.root=root;self.folder=tk.StringVar();self.preset=tk.StringVar(value="type")
        self.recursive=tk.BooleanVar(value=False);self.filter=tk.StringVar(value="");self.status_filter=tk.StringVar(value="all")
        self.status=tk.StringVar(value="PREVIEW ONLY • No move, copy, rename or delete action exists")
        self.summary=tk.StringVar(value="CHOOSE A FOLDER AND RECIPE")
        self.details=tk.StringVar(value="Select an organization proposal to see the matched rule and conflicts.")
        self.report=None;self.event=None;self.results=queue.Queue();self.latest=None;self.visible=[];self.generation=0;self.export_generation=-1
        root.title("FolderRecipes");root.geometry("1180x760");root.minsize(890,560)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="FOLDERRECIPES",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Plan a tidy folder before touching files.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Extension, date and custom path recipes with prioritized rules and conflict preview.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        row=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));row.pack(fill="x")
        ttk.Entry(row,textvariable=self.folder).pack(side="left",fill="x",expand=True,pady=2,ipady=4)
        ttk.Button(row,text="Choose folder…",command=self.pick).pack(side="left",padx=(6,0))
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.start=ttk.Button(toolbar,text="Generate preview",command=self.run,style="Accent.TButton");self.start.pack(side="left",padx=(0,5))
        self.stop=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.stop.pack(side="left",padx=(0,5))
        self.export=ttk.Button(toolbar,text="Save plan JSON",command=self.save,state="disabled");self.export.pack(side="left")
        ttk.Checkbutton(toolbar,text="Include nested files as sources",variable=self.recursive).pack(side="left",padx=10)
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        split=ttk.Panedwindow(frame,orient="horizontal");split.pack(fill="both",expand=True)
        rules_panel=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(rules_panel,weight=2)
        ttk.Label(rules_panel,text="PRIORITIZED RULES",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        presetrow=ttk.Frame(rules_panel,style="Card.TFrame");presetrow.pack(fill="x",pady=(0,5))
        combo=ttk.Combobox(presetrow,textvariable=self.preset,values=("type","date","extension"),state="readonly",width=12);combo.pack(side="left")
        ttk.Button(presetrow,text="Load preset",command=self.load_preset).pack(side="left",padx=5)
        ttk.Label(rules_panel,text="One rule per line; first match wins.\nkind | pattern | relative folder",style="Card.TLabel",justify="left").pack(anchor="w",pady=(4,4))
        holder=ttk.Frame(rules_panel,style="Card.TFrame");holder.pack(fill="both",expand=True)
        self.rules=tk.Text(holder,wrap="word",height=9,font=("Consolas",10),background="#0e131b",foreground=TEXT,insertbackground=TEXT,relief="flat",padx=7,pady=7,highlightthickness=0)
        scroll=ttk.Scrollbar(holder,command=self.rules.yview);self.rules.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.rules.pack(side="left",fill="both",expand=True)
        self.rules.insert("1.0",rules_text(builtin("type")));self.rules.edit_modified(False);self.rules.bind("<<Modified>>",self.changed_rules)
        examples="Examples:\nextension|.pdf,.docx|Documents\ndate|2025|Archive/{year}/{month}\nglob|Screenshots/*|Images\nglob|*|{category}\n\nFields: {year}, {month}, {extension}, {category}. Dates use UTC modification time."
        ttk.Label(rules_panel,text=examples,style="Card.TLabel",justify="left",wraplength=310).pack(anchor="w",pady=(8,0))
        result=ttk.Frame(split,style="Card.TFrame",padding=8);split.add(result,weight=4)
        ttk.Label(result,text="PROPOSED DESTINATIONS (RELATIVE)",style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        searchrow=ttk.Frame(result,style="Card.TFrame");searchrow.pack(fill="x",pady=(0,5))
        ttk.Entry(searchrow,textvariable=self.filter).pack(side="left",fill="x",expand=True,padx=(0,5))
        ttk.Combobox(searchrow,textvariable=self.status_filter,values=("all","proposed","conflict","unknown","already-in-place","unmatched"),state="readonly",width=18).pack(side="left")
        table=ttk.Frame(result,style="Card.TFrame");table.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(table,show="headings",columns=("status","source","target"),height=10)
        for key,label,width in (("status","Status",135),("source","Source",230),("target","Proposed folder/file",260)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=75,stretch=key!="status")
        scroll=ttk.Scrollbar(table,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True)
        self.tree.tag_configure("conflict",foreground="#ff9a91");self.tree.tag_configure("unknown",foreground="#ffd18a");self.tree.tag_configure("proposed",foreground="#a5cbff")
        self.tree.bind("<<TreeviewSelect>>",self.select)
        self.list_note=ttk.Label(result,text="Filter searches all proposals; at most 500 shown.",style="Card.TLabel");self.list_note.pack(anchor="w",pady=(5,0))
        detail=ttk.Frame(frame,style="Card.TFrame",padding=(10,7));detail.pack(fill="x",pady=(8,0))
        ttk.Label(detail,textvariable=self.details,style="Card.TLabel",wraplength=1100,justify="left").pack(anchor="w")
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        self.filter.trace_add("write",lambda *_:self.populate());self.status_filter.trace_add("write",lambda *_:self.populate())
        for var in (self.folder,self.recursive):var.trace_add("write",self.invalidate)
        root.protocol("WM_DELETE_WINDOW",self.close)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT);s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def invalidate(self,*_):
        self.generation+=1;self.export.configure(state="disabled")
        if self.event is None:self.status.set("Input/rules changed • Generate a new preview")
    def changed_rules(self,_=None):
        if self.rules.edit_modified():self.rules.edit_modified(False);self.invalidate()
    def load_preset(self):
        self.rules.delete("1.0","end");self.rules.insert("1.0",rules_text(builtin(self.preset.get())));self.rules.edit_modified(False);self.invalidate()
    def pick(self):
        path=filedialog.askdirectory()
        if path:self.folder.set(path)
    def run(self):
        try:
            if not self.folder.get():raise ValueError("Choose a folder")
            rules=parse_rules(self.rules.get("1.0","end-1c"));target=Path(self.folder.get());recursive=self.recursive.get();generation=self.generation
        except ValueError as exc:messagebox.showwarning("FolderRecipes",str(exc));return
        self.event=threading.Event();event=self.event;self.latest=None;self.report=None
        self.export.configure(state="disabled");self.start.configure(state="disabled");self.stop.configure(state="normal");self.progress.start(12)
        self.summary.set("SCANNING METADATA");self.tree.delete(*self.tree.get_children())
        self.details.set("Reading folder entry metadata and checking proposed relative destinations. No file data is read.")
        def worker():
            try:self.results.put((True,plan(target,rules,recursive,event,lambda n:setattr(self,"latest",n)),generation))
            except Exception as exc:self.results.put((False,str(exc),generation))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        if self.latest is not None:self.status.set(f"{self.latest:,} metadata entries observed")
        try:ok,item,generation=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.start.configure(state="normal");self.stop.configure(state="disabled")
        if not ok:self.status.set(item);self.summary.set("PREVIEW NOT COMPLETE");return
        if generation!=self.generation:self.status.set("Folder/rules changed while scanning. Generate preview again.");return
        self.report=item;self.export_generation=generation
        counts=item["counts"]
        self.summary.set(f"{'COMPLETE' if item['inventory_complete'] else 'PARTIAL'}  |  {counts.get('proposed',0)} PROPOSED  |  {counts.get('conflict',0)} CONFLICTS  |  {counts.get('unknown',0)} UNKNOWN  |  {counts.get('already-in-place',0)} IN PLACE")
        self.populate();self.details.set(f"Observed {item['observed_entries']:,} metadata entries, {item['issue_count']} issues. No files have been moved or copied.")
        self.export.configure(state="normal");self.status.set("Preview ready • Proposed destinations are not reservations")
    def populate(self):
        if self.report is None:return
        self.tree.delete(*self.tree.get_children());term=self.filter.get().casefold();status=self.status_filter.get()
        rows=[r for r in self.report["proposals"] if (status=="all" or r["status"]==status) and (not term or term in r["source"].casefold() or term in (r["destination"] or "").casefold())]
        self.visible=rows[:500]
        for i,r in enumerate(self.visible):
            self.tree.insert("","end",iid=str(i),values=(r["status"],clean_display(r["source"]),clean_display(r["destination"] or "—")),tags=(r["status"],))
        self.list_note.configure(text=f"{len(self.visible)} of {len(rows):,} matching proposals")
    def select(self,_=None):
        chosen=self.tree.selection()
        if not chosen:return
        r=self.visible[int(chosen[0])]
        self.details.set(f"{clean_display(r['source'])} → {clean_display(r['destination'] or '—')}\nRule {r['rule'] if r['rule'] is not None else 'none'} • {r['status']} • "+(", ".join(r["reasons"]) or "no observed conflict"))
    def cancel(self):
        if self.event is not None:self.event.set();self.stop.configure(state="disabled");self.status.set("Cancelling preview…")
    def close(self):
        if self.event is not None:self.cancel()
        self.root.destroy()
    def save(self):
        if self.report is None or self.export_generation!=self.generation:return
        path=filedialog.asksaveasfilename(defaultextension=".plan.json",filetypes=[("JSON plan","*.json")])
        if path:
            try:save_report(self.report,Path(path));self.status.set("Plan saved locally • No file operations performed")
            except Exception as exc:messagebox.showerror("FolderRecipes",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
