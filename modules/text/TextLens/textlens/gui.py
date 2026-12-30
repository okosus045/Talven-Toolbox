"""Native local text inspection and explicit side-by-side cleanup preview."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import threading,queue
from .core import ENCODINGS,Cleanup,load_text,analyze,cleanup,render,save_report,save_cleaned,MAX_CHARS
BG,PANEL,TEXT,MUTED,ACCENT,BORDER="#131820","#1a222e","#eef4fb","#95a7be","#2d79dc","#33445b"
DISPLAY_CAP=100_000

class Window:
    def __init__(self,root):
        self.root=root;self.file_text=None;self.file_meta=None;self.report=None;self.cleaned=None;self.busy=False
        self.results=queue.Queue();self.generation=0;self.export_generation=-1
        self.encoding=tk.StringVar(value="utf-8");self.normalization=tk.StringVar(value="none");self.endings=tk.StringVar(value="preserve")
        self.bidi=tk.BooleanVar(value=False);self.zero=tk.BooleanVar(value=False);self.controls=tk.BooleanVar(value=False);self.nbsp=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Local only  •  Paste explicitly or choose a file")
        self.summary=tk.StringVar(value="No transformations selected by default")
        root.title("TextLens");root.geometry("1160x790");root.minsize(890,650)
        root.configure(background=BG);root.option_add("*Font","{Segoe UI} 10");self.theme()
        frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="TEXTLENS",style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame,text="See the characters you can't see.",style="Title.TLabel").pack(anchor="w",pady=(2,3))
        ttk.Label(frame,text="Inspect invisible characters, line endings, Unicode normalization and mixed scripts.",style="Muted.TLabel").pack(anchor="w",pady=(0,10))
        toolbar=ttk.Frame(frame);toolbar.pack(fill="x",pady=(0,10))
        self.load_button=ttk.Button(toolbar,text="Open text file…",command=self.open);self.load_button.pack(side="left",padx=(0,5))
        ttk.Label(toolbar,text="Encoding",style="Muted.TLabel").pack(side="left",padx=(4,4))
        ttk.Combobox(toolbar,textvariable=self.encoding,values=ENCODINGS,state="readonly",width=13).pack(side="left",padx=(0,8))
        self.paste_button=ttk.Button(toolbar,text="New pasted text",command=self.paste_mode);self.paste_button.pack(side="left",padx=(0,8))
        self.inspect_button=ttk.Button(toolbar,text="Inspect / preview",command=self.run,style="Accent.TButton");self.inspect_button.pack(side="left",padx=(0,6))
        self.report_button=ttk.Button(toolbar,text="Save metadata report",command=self.save_report,state="disabled");self.report_button.pack(side="left")
        self.progress=ttk.Progressbar(toolbar,mode="indeterminate",length=95);self.progress.pack(side="right")
        options=ttk.Frame(frame,style="Card.TFrame",padding=(10,8));options.pack(fill="x",pady=(0,8))
        row=ttk.Frame(options,style="Card.TFrame");row.pack(fill="x")
        ttk.Label(row,text="Explicit cleanup",style="Card.TLabel").pack(side="left",padx=(0,12))
        ttk.Label(row,text="Normalization",style="Card.TLabel").pack(side="left")
        form=ttk.Combobox(row,textvariable=self.normalization,values=("none","NFC","NFKC"),state="readonly",width=7);form.pack(side="left",padx=(4,12))
        ttk.Label(row,text="Line endings",style="Card.TLabel").pack(side="left")
        endings=ttk.Combobox(row,textvariable=self.endings,values=("preserve","lf","crlf"),state="readonly",width=9);endings.pack(side="left",padx=4)
        self.clean_button=ttk.Button(row,text="Save cleaned UTF-8",command=self.save_clean,state="disabled");self.clean_button.pack(side="right")
        row2=ttk.Frame(options,style="Card.TFrame");row2.pack(fill="x",pady=(7,0))
        for label,var in (("Remove bidi controls",self.bidi),("Remove zero-width",self.zero),("Remove control chars",self.controls),("Convert NBSP",self.nbsp)):
            ttk.Checkbutton(row2,text=label,variable=var,style="Card.TCheckbutton").pack(side="left",padx=(0,12))
        ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel").pack(anchor="w",pady=(0,6))
        split=ttk.Panedwindow(frame,orient="vertical");split.pack(fill="both",expand=True)
        panes=ttk.Frame(split);split.add(panes,weight=3)
        panes.columnconfigure(0,weight=1);panes.columnconfigure(1,weight=1);panes.rowconfigure(0,weight=1)
        self.original,self.original_label=self.text_panel(panes,0,"SOURCE — PASTE OR LOAD")
        self.preview,self.preview_label=self.text_panel(panes,1,"CLEANUP PREVIEW")
        self.preview.configure(state="disabled")
        self.original.bind("<<Modified>>",self.modified)
        details=ttk.Frame(split,style="Card.TFrame",padding=(10,8));split.add(details,weight=2)
        ttk.Label(details,text="Metadata report (no source text)",style="Card.TLabel").pack(anchor="w")
        self.details=tk.Text(details,wrap="word",state="disabled",font=("Consolas",10),background=PANEL,foreground=TEXT,insertbackground=TEXT,relief="flat",height=6,padx=4,pady=4,highlightthickness=0)
        bar=ttk.Scrollbar(details,command=self.details.yview);self.details.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.details.pack(side="left",fill="both",expand=True)
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(8,0))
        self.detail("Nothing is captured automatically. Mixed scripts and invisible characters can be meaningful.")
        for var in (self.normalization,self.endings,self.bidi,self.zero,self.controls,self.nbsp):
            var.trace_add("write",self.invalidate)
    def theme(self):
        s=ttk.Style(self.root);s.theme_use("clam")
        s.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10));s.configure("Card.TFrame",background=PANEL);s.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        s.configure("Card.TCheckbutton",background=PANEL,foreground=TEXT,indicatorbackground="#101620");s.map("Card.TCheckbutton",background=[("active",PANEL)])
        s.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT);s.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff");s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat");s.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT);s.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        s.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT);s.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        s.configure("TPanedwindow",background=BG);s.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=PANEL,bordercolor=PANEL)
    def text_panel(self,parent,index,title):
        panel=ttk.Frame(parent,style="Card.TFrame",padding=8);panel.grid(row=0,column=index,sticky="nsew",padx=(0,5) if index==0 else (5,0))
        label=ttk.Label(panel,text=title,style="Kicker.TLabel");label.pack(anchor="w",pady=(0,4))
        text=tk.Text(panel,wrap="word",font=("Consolas",10),background="#0e131b",foreground=TEXT,insertbackground=TEXT,relief="flat",padx=7,pady=7,highlightthickness=0,height=8)
        scroll=ttk.Scrollbar(panel,command=text.yview);text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");text.pack(side="left",fill="both",expand=True);return text,label
    def detail(self,text):
        self.details.configure(state="normal");self.details.delete("1.0","end");self.details.insert("1.0",text);self.details.configure(state="disabled")
    def invalidate(self,*_):
        self.generation+=1;self.report_button.configure(state="disabled");self.clean_button.configure(state="disabled")
        if not self.busy:self.status.set("Input or cleanup changed • Inspect / preview again before exporting")
    def modified(self,_=None):
        if self.original.edit_modified():
            self.original.edit_modified(False)
            if self.file_text is None:self.invalidate()
    def paste_mode(self):
        self.file_text=None;self.file_meta=None
        self.original.configure(state="normal");self.original.delete("1.0","end");self.original.edit_modified(False)
        self.original_label.configure(text="SOURCE — PASTE OR TYPE");self.invalidate();self.original.focus_set()
    def open(self):
        path=filedialog.askopenfilename(filetypes=[("Text files","*.txt *.md *.csv *.json *.log *.xml *.yaml *.yml"),("All files","*.*")])
        if not path:return
        try:
            text,meta=load_text(Path(path),self.encoding.get())
            self.file_text=text;self.file_meta=meta
            self.original.configure(state="normal");self.original.delete("1.0","end");self.original.insert("1.0",text[:DISPLAY_CAP]);self.original.edit_modified(False);self.original.configure(state="disabled")
            self.original_label.configure(text="SOURCE — FILE"+(" (first 100k shown)" if len(text)>DISPLAY_CAP else ""));self.invalidate();self.run()
        except UnicodeError:messagebox.showerror("TextLens","File cannot be decoded using the selected encoding.")
        except Exception as exc:messagebox.showerror("TextLens",str(exc))
    def run(self):
        try:
            text=self.file_text if self.file_text is not None else self.original.get("1.0","end-1c")
            if len(text)>MAX_CHARS:raise ValueError("Text exceeds 2 million code points")
            options=Cleanup(self.normalization.get(),self.endings.get(),self.bidi.get(),self.zero.get(),self.controls.get(),self.nbsp.get())
            meta=self.file_meta;current=self.generation
        except ValueError as exc:messagebox.showwarning("TextLens",str(exc));return
        self.busy=True;self.inspect_button.configure(state="disabled");self.load_button.configure(state="disabled");self.paste_button.configure(state="disabled");self.report_button.configure(state="disabled");self.clean_button.configure(state="disabled")
        self.progress.start(12);self.status.set("Analyzing locally…")
        def worker():
            try:self.results.put((True,analyze(text,meta),cleanup(text,options),current,len(text),options))
            except Exception as exc:self.results.put((False,str(exc),None,current,0,options))
        threading.Thread(target=worker,daemon=True).start();self.root.after(120,self.poll)
    def poll(self):
        try:ok,item,result,generation,length,options=self.results.get_nowait()
        except queue.Empty:self.root.after(120,self.poll);return
        self.busy=False;self.progress.stop()
        self.inspect_button.configure(state="normal");self.load_button.configure(state="normal");self.paste_button.configure(state="normal")
        if not ok:self.detail(item);self.status.set("Inspection failed");return
        if generation!=self.generation:self.status.set("Input/settings changed while running. Inspect again.");return
        self.report=item;self.cleaned=result;self.export_generation=generation
        self.preview.configure(state="normal");self.preview.delete("1.0","end");self.preview.insert("1.0",result[:DISPLAY_CAP]);self.preview.configure(state="disabled")
        self.preview_label.configure(text="CLEANUP PREVIEW"+(" (first 100k shown)" if len(result)>DISPLAY_CAP else ""))
        self.summary.set(f"{length:,} → {len(result):,} CODE POINTS  |  {item['finding_codepoints']} CHARACTER INDICATORS  |  {item['mixed_script_tokens']} MIXED-SCRIPT TOKENS")
        self.detail(render(item));self.report_button.configure(state="normal");self.clean_button.configure(state="normal")
        self.status.set("Preview ready • Explicit cleanup may change meaningful text or file encoding")
    def valid_export(self):
        return self.report is not None and self.export_generation==self.generation
    def save_report(self):
        if not self.valid_export():return
        path=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if path:
            try:save_report(self.report,Path(path));self.status.set("Metadata report saved without source text")
            except Exception as exc:messagebox.showerror("TextLens",str(exc))
    def save_clean(self):
        if not self.valid_export():return
        if not messagebox.askyesno("TextLens","Save the current cleaned preview as a new UTF-8 file? The selected cleanup may alter meaningful characters."):
            return
        path=filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Text file","*.txt"),("All files","*.*")])
        if path:
            try:save_cleaned(self.cleaned,Path(path));self.status.set("New UTF-8 text file saved")
            except UnicodeError:messagebox.showerror("TextLens","Output cannot be encoded as UTF-8.")
            except Exception as exc:messagebox.showerror("TextLens",str(exc))
def main():
    root=tk.Tk();Window(root);root.mainloop()
if __name__=="__main__":main()
