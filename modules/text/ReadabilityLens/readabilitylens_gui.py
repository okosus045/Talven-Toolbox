"""Native Tk text analysis; never reads clipboard on its own."""
import bisect, tkinter as tk
from tkinter import ttk,filedialog,messagebox
from readabilitylens import analyze,load_text,export_report,MAX_CHARS
BG="#111822"; PANEL="#1a2432"; FG="#ecf1f8"; MUTED="#a2afbf"; ACC="#54dbc3"
class App:
    def __init__(self,root):
        self.root=root;self.result=None;self.positions=[];self.spans=[]
        root.title("ReadabilityLens · Local text review");root.geometry("1120x735");root.minsize(890,600);root.configure(bg=BG)
        s=ttk.Style(root);s.theme_use("clam");s.configure(".",background=BG,foreground=FG,font=("Segoe UI",10));s.configure("TButton",background=PANEL,padding=6);s.map("TButton",background=[("active","#345367")]);s.configure("TLabel",background=BG,foreground=FG);s.configure("Muted.TLabel",foreground=MUTED);s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground=ACC);s.configure("TEntry",fieldbackground=PANEL,foreground=FG);s.configure("TCheckbutton",background=BG,foreground=FG);s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=24);s.configure("Treeview.Heading",background="#253447",foreground=FG)
        head=ttk.Frame(root,padding=(18,12));head.pack(fill="x")
        ttk.Label(head,text="ReadabilityLens",style="Title.TLabel").pack(anchor="w")
        ttk.Label(head,text="Heuristic lengths and repetition, not writing quality or intelligence.",style="Muted.TLabel").pack(anchor="w")
        tools=ttk.Frame(root,padding=(18,0,18,8));tools.pack(fill="x")
        ttk.Button(tools,text="Open UTF-8…",command=self.open).pack(side="left")
        ttk.Button(tools,text="Clear",command=self.clear).pack(side="left",padx=5)
        self.wpm=tk.StringVar(value="200");self.threshold=tk.StringVar(value="25");self.phrase_size=tk.StringVar(value="3")
        for label,var in (("WPM",self.wpm),("Long sentence ≥",self.threshold),("Phrase words",self.phrase_size)):
            ttk.Label(tools,text=label).pack(side="left",padx=(8,3));ttk.Entry(tools,textvariable=var,width=5).pack(side="left")
        self.flesch=tk.BooleanVar(value=False);ttk.Checkbutton(tools,text="English Flesch (approx.)",variable=self.flesch).pack(side="left",padx=8)
        self.export_btn=ttk.Button(tools,text="Export aggregates…",command=self.save,state="disabled");self.export_btn.pack(side="right")
        ttk.Button(tools,text="Analyze",command=self.scan).pack(side="right",padx=8)
        body=ttk.Panedwindow(root,orient=tk.HORIZONTAL);body.pack(fill="both",expand=True,padx=18,pady=4)
        left=ttk.Frame(body,padding=8);right=ttk.Frame(body,padding=8);body.add(left,weight=3);body.add(right,weight=2)
        ttk.Label(left,text="Local text · paste normally or open UTF-8").pack(anchor="w")
        self.text=self.textbox(left,True,40,9)
        self.text.bind("<<Modified>>",self.modified)
        self.text.tag_configure("long",background="#725c32",foreground="#fff0ca");self.text.tag_configure("repeat",background="#24564f",foreground="#c9fff1");self.text.tag_configure("selected_phrase",background="#69d8bd",foreground="#132621")
        ttk.Label(left,text="Gold: long sentence  ·  Teal: repeated phrases",style="Muted.TLabel").pack(anchor="w",pady=4)
        ttk.Label(right,text="Aggregate metrics").pack(anchor="w")
        self.metrics=self.textbox(right,False,30,7)
        ttk.Label(right,text="Repeated phrases · local only (top 20)").pack(anchor="w",pady=(5,3))
        tf=ttk.Frame(right);tf.pack(fill="both",expand=True)
        self.phrases=ttk.Treeview(tf,columns=("phrase","count"),show="headings",height=4,selectmode="browse")
        self.phrases.heading("phrase",text="Phrase");self.phrases.heading("count",text="Count")
        self.phrases.column("phrase",width=230,minwidth=110);self.phrases.column("count",width=65,minwidth=45,stretch=False)
        scroll=ttk.Scrollbar(tf,command=self.phrases.yview);self.phrases.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");self.phrases.pack(fill="both",expand=True)
        self.phrases.bind("<<TreeviewSelect>>",self.select)
        self.status=tk.StringVar(value="Ready. Text stays in this window; default exports contain only aggregate numbers.")
        ttk.Label(root,textvariable=self.status,style="Muted.TLabel",padding=(18,8)).pack(fill="x")
        for v in (self.wpm,self.threshold,self.phrase_size,self.flesch):v.trace_add("write",lambda *a:self.invalidate())
    def textbox(self,parent,editable,width,height):
        holder=ttk.Frame(parent);holder.pack(fill="both",expand=True,pady=(4,0));t=tk.Text(holder,width=width,height=height,bg=PANEL,fg=FG,insertbackground=FG,wrap="word",relief="flat",padx=8,pady=8,undo=editable)
        scroll=ttk.Scrollbar(holder,command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");t.pack(fill="both",expand=True)
        if not editable:t.configure(state="disabled")
        return t
    def invalidate(self):
        if self.result is not None:
            self.result=None;self.export_btn.configure(state="disabled");self.status.set("Input changed. Analyze again before export.")
            for tag in ("long","repeat","selected_phrase"):self.text.tag_remove(tag,"1.0","end")
            self.phrases.delete(*self.phrases.get_children());self.set_metrics("")
    def modified(self,_=None):
        if self.text.edit_modified():self.text.edit_modified(False);self.invalidate()
    def replace_text(self,text):
        self.text.delete("1.0","end");self.text.insert("1.0",text);self.text.edit_reset();self.text.edit_modified(False);self.invalidate()
    def open(self):
        p=filedialog.askopenfilename(filetypes=[("Text / Markdown","*.txt *.md *.csv *.log"),("All files","*.*")])
        if p:
            try:self.replace_text(load_text(p));self.status.set("Text loaded. Analyze when ready.")
            except (OSError,ValueError) as e:messagebox.showerror("Open failed",str(e))
    def clear(self):self.replace_text("");self.status.set("Text cleared.")
    def set_metrics(self,text):
        self.metrics.configure(state="normal");self.metrics.delete("1.0","end");self.metrics.insert("1.0",text);self.metrics.configure(state="disabled")
    def index(self,offset):
        line=bisect.bisect_right(self.positions,offset)-1
        start=self.positions[line]
        col=offset-start
        if self.utf16:col+=bisect.bisect_left(self.spans,offset)-bisect.bisect_left(self.spans,start)
        return f"{line+1}.{col}"
    def scan(self):
        try:
            if int((self.text.count("1.0","end-1c","chars") or (0,))[0])>MAX_CHARS*2:raise ValueError("Text exceeds 250,000 characters.")
            text=self.text.get("1.0","end-1c");r=analyze(text,int(self.wpm.get()),int(self.threshold.get()),int(self.phrase_size.get()),self.flesch.get())
        except (ValueError,TypeError) as e:messagebox.showerror("Check input",str(e));return
        self.invalidate();self.result=r;self.text.edit_modified(False)
        self.positions=[0]+[i+1 for i,c in enumerate(text) if c=="\n"];self.utf16=int(self.root.tk.call("string","length","😀"))==2
        self.spans=[i for i,c in enumerate(text) if ord(c)>65535] if self.utf16 else []
        report=r.report
        rows=[f"Words: {report['words']:,}    Characters: {report['characters']:,}",f"Paragraphs: {report['paragraphs']:,}    Sentences: {report['sentences']:,}",f"Average words / sentence: {report['average_sentence_words']}",f"Longest sentence: {report['longest_sentence_words']} words",f"Average paragraph: {report['average_paragraph_words']} words",f"Average word: {report['average_word_characters']} characters",f"Estimated reading: {report['estimated_reading_seconds']:.1f} sec",f"Long sentences: {report['long_sentence_count']}",f"Repeated phrase types: {report['repeated_phrase_types']}"]
        if "flesch_reading_ease_approx" in report:rows.append(f"English Flesch (approx.): {report['flesch_reading_ease_approx']}")
        self.set_metrics("\n".join(rows))
        for span in r.long_sentences[:500]:self.text.tag_add("long",self.index(span.start),self.index(span.end))
        for i,p in enumerate(r.repeated):
            self.phrases.insert("", "end",iid=str(i),values=(p.text[:180],p.count))
            for a,b in p.spans:self.text.tag_add("repeat",self.index(a),self.index(b))
        self.export_btn.configure(state="normal");self.status.set("Analysis complete. Up to 500 long sentences, 20 phrases × 200 occurrences highlighted.")
    def select(self,_=None):
        self.text.tag_remove("selected_phrase","1.0","end");ids=self.phrases.selection()
        if not ids or self.result is None:return
        p=self.result.repeated[int(ids[0])]
        for a,b in p.spans:self.text.tag_add("selected_phrase",self.index(a),self.index(b))
        if p.spans:self.text.see(self.index(p.spans[0][0]))
    def save(self):
        if self.result is None:return
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if path:
            try:export_report(self.result,path);self.status.set("New aggregate-only JSON exported.")
            except (ValueError,OSError) as e:messagebox.showerror("Export failed",str(e))
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
