"""Native aligned side-by-side text diff; report metadata-only by default."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import ENCODINGS,Options,read_text,compare,render,save_report,save_patch,body_end
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"
class Window:
    def __init__(self,root):
        self.root=root;self.left_file=tk.StringVar();self.right_file=tk.StringVar()
        self.left_enc=tk.StringVar(value="utf-8");self.right_enc=tk.StringVar(value="utf-8")
        self.whitespace=tk.BooleanVar(value=False);self.endings=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Local only  •  Report excludes source content by default")
        self.summary=tk.StringVar(value="SELECT TWO TEXT DOCUMENTS")
        self.result=None;self.busy=False;self.results=queue.Queue();self.generation=0;self.export_generation=-1
        self.anchors=[];self.change_index=-1;self.syncing=False
        root.title("DocDiff");root.geometry("1180x780");root.minsize(910,560)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="DOCDIFF",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="Find exactly what changed.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Local line and character comparison with a redacted report.",style="Muted.TLabel").pack(anchor="w",pady=(0,12))
        card=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));card.pack(fill="x")
        for label,var,enc in (("Left",self.left_file,self.left_enc),("Right",self.right_file,self.right_enc)):
            row=ttk.Frame(card,style="Card.TFrame");row.pack(fill="x",pady=3)
            ttk.Label(row,text=label,width=5,style="Card.TLabel").pack(side="left")
            ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True,ipady=4,padx=5)
            ttk.Combobox(row,textvariable=enc,values=ENCODINGS,state="readonly",width=14).pack(side="left",padx=(0,5))
            ttk.Button(row,text="Browse…",command=lambda v=var:self.pick(v)).pack(side="left")
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(10,8))
        self.start=ttk.Button(toolbar,text="Compare",command=self.run,style="Accent.TButton");self.start.pack(side="left",padx=(0,6))
        ttk.Checkbutton(toolbar,text="Ignore whitespace",variable=self.whitespace).pack(side="left",padx=(4,8))
        ttk.Checkbutton(toolbar,text="Ignore CR/LF type",variable=self.endings).pack(side="left",padx=(0,8))
        self.report_button=ttk.Button(toolbar,text="Save redacted report",command=self.save_report,state="disabled");self.report_button.pack(side="left",padx=(0,4))
        self.patch_button=ttk.Button(toolbar,text="Export content patch…",command=self.save_patch,state="disabled");self.patch_button.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=80);self.progress.pack(side="right")
        nav=ttk.Frame(frame);nav.pack(fill="x",pady=(0,7))
        ttk.Label(nav,textvariable=self.summary,style="Kicker.TLabel").pack(side="left")
        self.next=ttk.Button(nav,text="Next change →",command=lambda:self.navigate(1),state="disabled");self.next.pack(side="right")
        self.prev=ttk.Button(nav,text="← Previous",command=lambda:self.navigate(-1),state="disabled");self.prev.pack(side="right",padx=5)
        split=ttk.Panedwindow(frame,orient="vertical");split.pack(fill="both",expand=True)
        panes=ttk.Frame(split);split.add(panes,weight=4)
        panes.columnconfigure(0,weight=1);panes.columnconfigure(1,weight=1);panes.rowconfigure(0,weight=1)
        self.left=self.panel(panes,0,"LEFT / BEFORE")
        self.right=self.panel(panes,1,"RIGHT / AFTER")
        # Identical virtual row counts keep vertical scrolling aligned.
        self.left.configure(yscrollcommand=lambda first,last:self.on_scroll(self.left,self.right,self.left_v,first,last))
        self.right.configure(yscrollcommand=lambda first,last:self.on_scroll(self.right,self.left,self.right_v,first,last))
        details=ttk.Frame(split,style="Card.TFrame",padding=(10,8));split.add(details,weight=1)
        ttk.Label(details,text="Redacted summary (no source text)",style="Card.TLabel").pack(anchor="w")
        self.details=tk.Text(details,wrap="word",state="disabled",font=("Consolas",10),background=PANEL,foreground=TEXT,insertbackground=TEXT,relief="flat",height=5,padx=4,pady=4,highlightthickness=0)
        bar=ttk.Scrollbar(details,command=self.details.yview);self.details.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.details.pack(side="left",fill="both",expand=True)
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        self.detail("Choose two local text files. Nothing is uploaded or modified.")
        for var in (self.left_file,self.right_file,self.left_enc,self.right_enc,self.whitespace,self.endings):var.trace_add("write",self.invalidate)
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=4)
        s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT);s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def panel(self,parent,index,title):
        panel=ttk.Frame(parent,style="Card.TFrame",padding=7);panel.grid(row=0,column=index,sticky="nsew",padx=(0,5) if index==0 else (5,0))
        ttk.Label(panel,text=title,style="Kicker.TLabel").pack(anchor="w",pady=(0,4))
        inner=ttk.Frame(panel,style="Card.TFrame");inner.pack(fill="both",expand=True)
        text=tk.Text(inner,wrap="none",state="disabled",font=("Consolas",10),background="#0e131b",foreground=TEXT,insertbackground=TEXT,relief="flat",padx=5,pady=5,highlightthickness=0,height=8)
        vertical=ttk.Scrollbar(inner,command=text.yview)
        horizontal=ttk.Scrollbar(inner,orient="horizontal",command=text.xview)
        text.configure(xscrollcommand=horizontal.set)
        vertical.pack(side="right",fill="y");horizontal.pack(side="bottom",fill="x");text.pack(side="left",fill="both",expand=True)
        if index==0:self.left_v=vertical
        else:self.right_v=vertical
        text.tag_configure("gutter",foreground=MUTED)
        text.tag_configure("delete",background="#462c33",foreground="#f5c2c2")
        text.tag_configure("insert",background="#23403a",foreground="#c4f5d7")
        text.tag_configure("replace_left",background="#4a3631",foreground="#ffd5b5")
        text.tag_configure("replace_right",background="#294336",foreground="#c7edbf")
        text.tag_configure("missing",background="#232c37",foreground=MUTED)
        text.tag_configure("char_left",background="#a24e50",foreground="#ffffff")
        text.tag_configure("char_right",background="#2d845e",foreground="#ffffff")
        return text
    def on_scroll(self,source,other,scroll,first,last):
        scroll.set(first,last)
        if not self.syncing and abs(other.yview()[0]-float(first))>1e-6:
            self.syncing=True
            try:other.yview_moveto(float(first))
            finally:self.syncing=False
    def detail(self,text):
        self.details.configure(state="normal");self.details.delete("1.0","end");self.details.insert("1.0",text);self.details.configure(state="disabled")
    def invalidate(self,*_):
        self.generation+=1
        self.report_button.configure(state="disabled");self.patch_button.configure(state="disabled")
        self.prev.configure(state="disabled");self.next.configure(state="disabled")
        if not self.busy:self.status.set("Input/settings changed • Compare again")
    def pick(self,var):
        path=filedialog.askopenfilename(filetypes=[("Text documents","*.txt *.md *.csv *.json *.log *.xml *.yaml *.yml"),("All files","*.*")])
        if path:var.set(path)
    def run(self):
        try:
            if not self.left_file.get() or not self.right_file.get():raise ValueError("Choose both files")
            a,b=Path(self.left_file.get()),Path(self.right_file.get());ae,be=self.left_enc.get(),self.right_enc.get()
            options=Options(self.whitespace.get(),self.endings.get());generation=self.generation
        except ValueError as exc:messagebox.showwarning("DocDiff",str(exc));return
        self.busy=True;self.start.configure(state="disabled");self.report_button.configure(state="disabled");self.patch_button.configure(state="disabled")
        self.prev.configure(state="disabled");self.next.configure(state="disabled")
        self.progress.start(12);self.status.set("Comparing local documents…")
        def worker():
            try:
                l,lm=read_text(a,ae);r,rm=read_text(b,be)
                self.results.put((True,compare(l,r,options,lm,rm),generation))
            except UnicodeError:self.results.put((False,"Input cannot be decoded using selected encoding.",generation))
            except Exception as exc:self.results.put((False,str(exc),generation))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:ok,item,generation=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.busy=False;self.start.configure(state="normal");self.progress.stop()
        if not ok:self.detail(item);self.status.set("Comparison failed");return
        if generation!=self.generation:self.status.set("Files/options changed while comparing. Run compare again.");return
        self.result=item;self.export_generation=generation
        self.show_diff(item)
        r=item.report
        self.summary.set(f"{r['changed_blocks']} BLOCKS  |  {r['left_changed_lines']} LEFT / {r['right_changed_lines']} RIGHT CHANGED  |  {r['equal_lines']} MATCHED")
        self.detail(render(r));self.report_button.configure(state="normal");self.patch_button.configure(state="normal")
        if self.anchors:self.prev.configure(state="normal");self.next.configure(state="normal")
        self.status.set("Comparison complete • Content stays local; patch export requires explicit approval")
    def show_diff(self,result):
        self.syncing=True
        try:
            for widget in (self.left,self.right):widget.configure(state="normal");widget.delete("1.0","end")
            left_map={};right_map={};self.anchors=[];self.change_index=-1;row=1
            def insert(widget,text,index,kind):
                prefix=(f"{index:>6} │ " if index is not None else "       │ ")
                body=body_end(text)[0] if text is not None else ""
                widget.insert("end",prefix+body+"\n")
                # Tk character indexing uses Tcl's string length (works with non-BMP characters).
                offset=int(widget.tk.call("string","length",prefix))
                widget.tag_add("gutter",f"{row}.0",f"{row}.{offset}")
                if kind:widget.tag_add(kind,f"{row}.{offset}",f"{row+1}.0")
                return body,offset
            for tag,i,j,k,l in result.opcodes:
                if tag!="equal":self.anchors.append(row)
                for n in range(max(j-i,l-k)):
                    li=i+n if i+n<j else None;ri=k+n if k+n<l else None
                    left_kind=None if tag=="equal" else ("missing" if li is None else "delete" if tag=="delete" else "replace_left")
                    right_kind=None if tag=="equal" else ("missing" if ri is None else "insert" if tag=="insert" else "replace_right")
                    lb,lo=insert(self.left,result.left[li] if li is not None else None,li+1 if li is not None else None,left_kind)
                    rb,ro=insert(self.right,result.right[ri] if ri is not None else None,ri+1 if ri is not None else None,right_kind)
                    if li is not None:left_map[li+1]=(row,lo,lb)
                    if ri is not None:right_map[ri+1]=(row,ro,rb)
                    row+=1
            for detail in result.characters:
                for widget,mapping,key,spans,tag in ((self.left,left_map,"left_line","left_spans","char_left"),(self.right,right_map,"right_line","right_spans","char_right")):
                    info=mapping.get(detail[key])
                    if not info:continue
                    line,offset,body=info
                    for a,b in detail[spans]:
                        start=offset+int(widget.tk.call("string","length",body[:a]));end=offset+int(widget.tk.call("string","length",body[:b]))
                        widget.tag_add(tag,f"{line}.{start}",f"{line}.{end}")
            for widget in (self.left,self.right):widget.configure(state="disabled");widget.yview_moveto(0)
        finally:self.syncing=False
    def navigate(self,direction):
        if not self.anchors:return
        self.change_index=(0 if direction>0 else len(self.anchors)-1) if self.change_index<0 else (self.change_index+direction)%len(self.anchors)
        row=self.anchors[self.change_index]
        self.syncing=True
        try:
            self.left.yview(f"{row}.0");self.right.yview(f"{row}.0")
        finally:self.syncing=False
        self.status.set(f"Change {self.change_index+1} of {len(self.anchors)}")
    def valid(self):return self.result is not None and self.export_generation==self.generation
    def save_report(self):
        if not self.valid():return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_report(self.result.report,Path(path));self.status.set("Redacted report saved")
            except Exception as exc:messagebox.showerror("DocDiff",str(exc))
    def save_patch(self):
        if not self.valid():return
        if not messagebox.askyesno("Content disclosure","This review patch contains actual removed/added text, and ignores comparison filters. Save that content to a new local file? Review before sharing."):
            return
        path=filedialog.asksaveasfilename(defaultextension=".diff",filetypes=[("Review diff","*.diff"),("All files","*.*")])
        if path:
            try:save_patch(self.result,Path(path),include_content=True);self.status.set("Content-bearing review patch saved locally")
            except Exception as exc:messagebox.showerror("DocDiff",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
