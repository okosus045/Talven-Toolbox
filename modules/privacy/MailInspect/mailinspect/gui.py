"""Native local MIME inspector. No email client, HTML renderer or attachment launcher."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import inspect,render,save_new
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"
class Window:
    def __init__(self,root):
        self.root=root;self.file=tk.StringVar()
        self.timeout=tk.StringVar(value="30");self.reveal=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Local only  •  No bodies, rendered HTML or extracted attachments")
        self.summary=tk.StringVar(value="READY FOR EML AUDIT")
        self.report=None;self.event=None;self.results=queue.Queue()
        root.title("MailInspect");root.geometry("1000x700");root.minsize(720,500)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=20);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="MAILINSPECT",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Inspect a message without opening it.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Local EML MIME structure and unverified authentication-result claims.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(12,10));card.pack(fill="x")
        row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x")
        ttk.Entry(row,textvariable=self.file).pack(side="left",fill="x",expand=True,ipady=4)
        ttk.Button(row,text="Open EML…",command=self.pick).pack(side="left",padx=(6,0))
        opts=ttk.Frame(card,style="Card.TFrame");opts.pack(fill="x",pady=(8,0))
        ttk.Checkbutton(opts,text="Reveal attachment filenames locally",variable=self.reveal,style="Card.TCheckbutton").pack(side="left")
        ttk.Label(opts,text="Timeout (sec)",style="Card.TLabel").pack(side="right",padx=(6,0))
        ttk.Entry(opts,textvariable=self.timeout,width=6).pack(side="right")
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(12,15))
        self.start=ttk.Button(toolbar,text="Analyze structure",command=self.run,style="Accent.TButton")
        self.start.pack(side="left",padx=(0,6))
        self.stop=ttk.Button(toolbar,text="Cancel",command=self.cancel,state="disabled");self.stop.pack(side="left",padx=(0,6))
        self.export=ttk.Button(toolbar,text="Save JSON report",command=self.save,state="disabled");self.export.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=120);self.progress.pack(side="right")
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        split=ttk.Panedwindow(frame,orient="vertical");split.pack(fill="both",expand=True)
        pane=ttk.Frame(split,style="Card.TFrame",padding=(6,4));split.add(pane,weight=3)
        ttk.Label(pane,text="MIME parts, claims and observations",style="Card.TLabel").pack(anchor="w",pady=(0,4))
        table=ttk.Frame(pane,style="Card.TFrame");table.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(table,show="headings",columns=("type","check","details"),height=7)
        for key,label,width in (("type","Item",140),("check","MIME type / check",210),("details","Summary",420)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=60,stretch=key=="details")
        self.tree.tag_configure("risk",foreground="#ff9a91");self.tree.tag_configure("warning",foreground="#ffd18a");self.tree.tag_configure("info",foreground="#a5cbff")
        scroll=ttk.Scrollbar(table,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.tree.pack(side="left",fill="both",expand=True);self.tree.bind("<<TreeviewSelect>>",self.select)
        details=ttk.Frame(split,style="Card.TFrame",padding=(10,8));split.add(details,weight=2)
        ttk.Label(details,text="Details",style="Card.TLabel").pack(anchor="w")
        self.details=tk.Text(details,wrap="word",state="disabled",font=("Consolas",10),background=PANEL,foreground=TEXT,insertbackground=TEXT,relief="flat",height=6,padx=4,pady=4,highlightthickness=0)
        bar=ttk.Scrollbar(details,command=self.details.yview);self.details.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.details.pack(side="left",fill="both",expand=True)
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(9,0))
        self.detail("Select an exported local .eml. Sender/recipient, subject, body, links and attachment data are not displayed.")
        root.protocol("WM_DELETE_WINDOW",self.close)
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Card.TCheckbutton",background=PANEL,foreground=TEXT,indicatorbackground="#101620");s.map("Card.TCheckbutton",background=[("active",PANEL)])
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=6)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29);s.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        s.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def detail(self,text):
        self.details.configure(state="normal");self.details.delete("1.0","end");self.details.insert("1.0",text);self.details.configure(state="disabled")
    def pick(self):
        path=filedialog.askopenfilename(filetypes=[("EML message","*.eml"),("All files","*.*")])
        if path:self.file.set(path)
    def run(self):
        try:
            if not self.file.get():raise ValueError("Select a local EML file")
            timeout=float(self.timeout.get())
            if not 1<=timeout<=60:raise ValueError("Timeout must be 1–60 seconds")
            target=Path(self.file.get());reveal=self.reveal.get()
            if reveal and not messagebox.askyesno("Filename disclosure","Attachment filenames may contain personal data. Include them in the local report for this analysis?"):return
        except ValueError as exc:
            messagebox.showwarning("MailInspect",str(exc));return
        self.event=threading.Event();event=self.event;self.report=None
        self.tree.delete(*self.tree.get_children());self.export.configure(state="disabled")
        self.start.configure(state="disabled");self.stop.configure(state="normal");self.progress.start(12)
        self.summary.set("AUDIT IN PROGRESS")
        self.detail("Inspecting message structure in a bounded subprocess…")
        def worker():
            try:self.results.put((True,inspect(target,timeout,event,reveal)))
            except Exception as exc:self.results.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:ok,item=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.event=None;self.progress.stop();self.start.configure(state="normal");self.stop.configure(state="disabled")
        if not ok:self.status.set(item);self.summary.set("AUDIT NOT COMPLETE");self.detail(item);return
        self.report=item
        for i,part in enumerate(item["parts"]):
            extra=("attachment/named" if part["attachment"] else part["disposition"] or "")
            if part.get("extension_hint"):extra+=" / "+part["extension_hint"]
            if part.get("encoded_payload_bytes_approx") is not None:extra+=f" / ~{part['encoded_payload_bytes_approx']} encoded bytes"
            self.tree.insert("","end",iid=f"p{i}",values=("Part "+part["part"],part["mime_type"],extra))
        for i,claim in enumerate(item["auth_claims"]):
            self.tree.insert("","end",iid=f"a{i}",values=("UNVERIFIED CLAIM",claim["method"],claim["claimed_result"]),tags=("info",))
        for i,f in enumerate(item["findings"]):
            self.tree.insert("","end",iid=f"f{i}",values=(f["severity"].upper(),f["code"],f["message"]),tags=(f["severity"],))
        self.summary.set(f"{item['part_count']} PARTS  |  {item['attachment_count']} ATTACHMENTS/NAMED  |  {len(item['auth_claims'])} UNVERIFIED CLAIMS  |  {'PARTIAL' if item['partial'] else 'PARSED'}")
        self.detail(render(item));self.export.configure(state="normal");self.status.set("Audit finished • Claims are not verified; no attachment was opened")
    def select(self,_=None):
        selected=self.tree.selection()
        if not selected or self.report is None:return
        key=selected[0]
        if key.startswith("p"):
            row=self.report["parts"][int(key[1:])];self.detail("\n".join(f"{k}: {v}" for k,v in row.items()))
        elif key.startswith("a"):
            row=self.report["auth_claims"][int(key[1:])];self.detail("UNVERIFIED HEADER CLAIM\n"+"\n".join(f"{k}: {v}" for k,v in row.items()))
        else:
            f=self.report["findings"][int(key[1:])];self.detail(f["severity"].upper()+" / "+f["code"]+"\n\n"+f["message"])
    def cancel(self):
        if self.event is not None:self.event.set();self.stop.configure(state="disabled");self.status.set("Cancelling EML parser…")
    def close(self):
        if self.event is not None:self.cancel();self.root.after(150,self.close_when_idle)
        else:self.root.destroy()
    def close_when_idle(self):
        if self.event is None:self.root.destroy()
        else:self.root.after(150,self.close_when_idle)
    def save(self):
        if self.report is None:return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_new(self.report,Path(path));self.status.set("Report saved locally")
            except Exception as exc:messagebox.showerror("MailInspect",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
