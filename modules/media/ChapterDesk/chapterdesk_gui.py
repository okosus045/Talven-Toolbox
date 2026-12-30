"""Native Tk chapter editor and validator."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from chapterdesk import review,read_text,parse_time,format_time,export,MAX_CHARS,MAX_TITLE
BG="#111822";PANEL="#1a2432";FG="#ecf1f8";MUTED="#a2afbf";ACC="#54dbc3"
class App:
    def __init__(self,root):
        self.root=root;self.result=None;self.selected_line=None
        root.title("ChapterDesk · Local chapter editor");root.geometry("1120x735");root.minsize(890,600);root.configure(bg=BG)
        s=ttk.Style(root);s.theme_use("clam");s.configure(".",background=BG,foreground=FG,font=("Segoe UI",10));s.configure("TButton",background=PANEL,padding=6);s.map("TButton",background=[("active","#345367")]);s.configure("TLabel",background=BG,foreground=FG);s.configure("Muted.TLabel",foreground=MUTED);s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground=ACC);s.configure("TEntry",fieldbackground=PANEL,foreground=FG);s.configure("TCheckbutton",background=BG,foreground=FG);s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=24);s.configure("Treeview.Heading",background="#253447",foreground=FG)
        head=ttk.Frame(root,padding=(18,12));head.pack(fill="x")
        ttk.Label(head,text="ChapterDesk",style="Title.TLabel").pack(anchor="w");ttk.Label(head,text="Validate and edit your own chapter timestamps · no video/audio access.",style="Muted.TLabel").pack(anchor="w")
        bar=ttk.Frame(root,padding=(18,0,18,8));bar.pack(fill="x")
        ttk.Button(bar,text="Open text…",command=self.open).pack(side="left")
        ttk.Button(bar,text="Clear",command=self.clear).pack(side="left",padx=5)
        self.duration=tk.StringVar();self.zero=tk.BooleanVar(value=True)
        ttk.Label(bar,text="Duration (optional):").pack(side="left",padx=(8,4));ttk.Entry(bar,textvariable=self.duration,width=12).pack(side="left")
        ttk.Checkbutton(bar,text="Require zero start",variable=self.zero).pack(side="left",padx=8)
        self.export_json=ttk.Button(bar,text="Export JSON…",command=lambda:self.save("json"),state="disabled");self.export_json.pack(side="right")
        self.export_text=ttk.Button(bar,text="Export text…",command=lambda:self.save("text"),state="disabled");self.export_text.pack(side="right",padx=5)
        ttk.Button(bar,text="Validate",command=self.scan).pack(side="right",padx=5)
        body=ttk.Panedwindow(root,orient=tk.HORIZONTAL);body.pack(fill="both",expand=True,padx=18,pady=4)
        left=ttk.Frame(body,padding=8);right=ttk.Frame(body,padding=8);body.add(left,weight=1);body.add(right,weight=1)
        ttk.Label(left,text="Chapter text · mm:ss or hh:mm:ss followed by title").pack(anchor="w")
        frame=ttk.Frame(left);frame.pack(fill="both",expand=True,pady=5)
        self.text=tk.Text(frame,width=37,height=10,bg=PANEL,fg=FG,insertbackground=FG,wrap="none",undo=True,relief="flat",padx=8,pady=8)
        sy=ttk.Scrollbar(frame,command=self.text.yview);sx=ttk.Scrollbar(frame,orient="horizontal",command=self.text.xview);self.text.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1);self.text.grid(row=0,column=0,sticky="nsew");sy.grid(row=0,column=1,sticky="ns");sx.grid(row=1,column=0,sticky="ew")
        self.text.tag_configure("error",background="#71414a",foreground="#ffe2e2");self.text.tag_configure("selected",background="#24564f",foreground="#c9fff1");self.text.bind("<<Modified>>",self.modified)
        ttk.Label(right,text="Parsed chapter list · select a row to edit").pack(anchor="w")
        self.table=self.tree(right,("line","time","title"),("Line","Start","Title"),(48,100,200),6)
        self.table.bind("<<TreeviewSelect>>",self.select)
        edit=ttk.Frame(right);edit.pack(fill="x",pady=4)
        self.time=tk.StringVar();self.title=tk.StringVar()
        ttk.Label(edit,text="Timestamp").grid(row=0,column=0,sticky="w");ttk.Label(edit,text="Title").grid(row=0,column=1,sticky="w")
        edit.columnconfigure(1,weight=1);ttk.Entry(edit,textvariable=self.time,width=12).grid(row=1,column=0,sticky="ew",padx=(0,5));ttk.Entry(edit,textvariable=self.title,width=24).grid(row=1,column=1,sticky="ew")
        buttons=ttk.Frame(right);buttons.pack(fill="x",pady=4)
        ttk.Button(buttons,text="Add",command=lambda:self.edit("add")).pack(side="left")
        ttk.Button(buttons,text="Replace selected",command=lambda:self.edit("replace")).pack(side="left",padx=4)
        ttk.Button(buttons,text="Remove selected",command=lambda:self.edit("remove")).pack(side="left")
        ttk.Label(right,text="Validation problems · select to jump").pack(anchor="w")
        self.errors=self.tree(right,("line","code","message"),("Line","Issue","Message"),(48,80,240),4);self.errors.bind("<<TreeviewSelect>>",self.jump)
        self.status=tk.StringVar(value="Enter your own chapter text and validate. No source media is opened.")
        ttk.Label(root,textvariable=self.status,style="Muted.TLabel",padding=(18,8)).pack(fill="x")
        self.duration.trace_add("write",lambda *a:self.invalidate());self.zero.trace_add("write",lambda *a:self.invalidate())
    def tree(self,parent,cols,heads,widths,height):
        holder=ttk.Frame(parent);holder.pack(fill="both",expand=True,pady=4);t=ttk.Treeview(holder,columns=cols,show="headings",height=height,selectmode="browse")
        sy=ttk.Scrollbar(holder,command=t.yview);sx=ttk.Scrollbar(holder,orient="horizontal",command=t.xview);t.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1);t.grid(row=0,column=0,sticky="nsew");sy.grid(row=0,column=1,sticky="ns");sx.grid(row=1,column=0,sticky="ew")
        for c,h,w in zip(cols,heads,widths):t.heading(c,text=h);t.column(c,width=w,minwidth=40,stretch=c in ("title","message"))
        return t
    def invalidate(self):
        if self.result is not None:
            self.result=None;self.selected_line=None;self.table.delete(*self.table.get_children());self.errors.delete(*self.errors.get_children())
            self.text.tag_remove("error","1.0","end");self.text.tag_remove("selected","1.0","end")
            self.export_text.configure(state="disabled");self.export_json.configure(state="disabled");self.status.set("Input changed. Validate again.")
    def modified(self,_=None):
        if self.text.edit_modified():self.text.edit_modified(False);self.invalidate()
    def replace_text(self,text):
        self.text.delete("1.0","end");self.text.insert("1.0",text.replace("\r\n","\n").replace("\r","\n"));self.text.edit_reset();self.text.edit_modified(False);self.invalidate();self.selected_line=None
    def open(self):
        p=filedialog.askopenfilename(filetypes=[("Text","*.txt *.md"),("All files","*.*")])
        if p:
            try:self.replace_text(read_text(p));self.scan()
            except (OSError,ValueError) as e:messagebox.showerror("Open failed",str(e))
    def clear(self):self.replace_text("");self.status.set("Chapter text cleared.")
    def scan(self):
        self.invalidate()
        try:
            if int((self.text.count("1.0","end-1c","chars") or (0,))[0])>MAX_CHARS*2:raise ValueError("Text exceeds 100,000 characters.")
            text=self.text.get("1.0","end-1c");r=review(text,parse_time(self.duration.get()) if self.duration.get().strip() else None,self.zero.get())
        except ValueError as e:self.status.set(str(e));return
        self.result=r;self.text.edit_modified(False)
        for i,c in enumerate(r.chapters):self.table.insert("", "end",iid=str(i),values=(c.line,format_time(c.seconds),c.title))
        for i,p in enumerate(r.problems):
            self.errors.insert("", "end",iid=str(i),values=(p.line,p.code,p.message))
            if p.line:self.text.tag_add("error",f"{p.line}.0",f"{p.line}.end")
        state="normal" if r.valid else "disabled";self.export_text.configure(state=state);self.export_json.configure(state=state)
        self.status.set(f"{len(r.chapters)} parsed chapters · {len(r.problems)} issues" if not r.valid else f"{len(r.chapters)} chapters validated. Ready to export a new file.")
    def select(self,_=None):
        ids=self.table.selection()
        if not ids or self.result is None:return
        c=self.result.chapters[int(ids[0])];self.selected_line=c.line;self.time.set(format_time(c.seconds));self.title.set(c.title)
        self.text.tag_remove("selected","1.0","end");self.text.tag_add("selected",f"{c.line}.0",f"{c.line}.end");self.text.see(f"{c.line}.0")
    def jump(self,_=None):
        ids=self.errors.selection()
        if ids and self.result:
            p=self.result.problems[int(ids[0])]
            if p.line:self.text.see(f"{p.line}.0");self.text.mark_set("insert",f"{p.line}.0")
    def edit(self,kind):
        if kind!="add" and self.selected_line is None:messagebox.showinfo("Select chapter","Select a parsed row first.");return
        if kind!="remove":
            try:
                line=f"{format_time(parse_time(self.time.get()))} {self.title.get().strip()}"
                parsed=review(line)
                if "\n" in line or "\r" in line or not parsed.valid or len(parsed.chapters)!=1:raise ValueError("Enter one valid timestamp and title.")
            except ValueError as e:messagebox.showerror("Check chapter",str(e));return
        text=self.text.get("1.0","end-1c").split("\n")
        if kind=="add":text.append(line)
        elif kind=="replace":text[self.selected_line-1]=line
        else:text.pop(self.selected_line-1)
        self.replace_text("\n".join(text));self.scan()
    def save(self,kind):
        if self.result is None or not self.result.valid:return
        extension=".txt" if kind=="text" else ".json"
        p=filedialog.asksaveasfilename(defaultextension=extension,filetypes=[(kind.upper(),"*"+extension)])
        if p:
            try:export(self.result,p,kind);self.status.set("New chapter file exported.")
            except (OSError,ValueError) as e:messagebox.showerror("Export failed",str(e))
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
