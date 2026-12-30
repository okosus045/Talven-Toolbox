"""Native Tk desktop receipt review workspace."""
import queue, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import ImageTk
from receiptdesk import CURRENCIES, candidates, reviewed, export, image_from, ocr, MAX_ROWS

BG="#111822"; PANEL="#1a2432"; FG="#ecf1f8"; MUTED="#a2afbf"; ACCENT="#54dbc3"
class App:
    def __init__(self,root):
        self.root=root; self.path=None; self.rows=[]; self.suggestions=[]; self.cancel=threading.Event()
        self.edit_index=None; self.busy=False; self.results=queue.Queue(); self.photo=None
        root.title("ReceiptDesk · Local receipt review"); root.geometry("1080x720"); root.minsize(890,640); root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW",self.close)
        s=ttk.Style(root); s.theme_use("clam")
        s.configure(".",background=BG,foreground=FG,font=("Segoe UI",10))
        s.configure("TButton",background=PANEL,padding=6); s.map("TButton",background=[("active","#345367")])
        s.configure("TLabel",background=BG,foreground=FG)
        s.configure("Muted.TLabel",foreground=MUTED)
        s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground=ACCENT)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=24)
        s.configure("Treeview.Heading",background="#253447",foreground=FG)
        s.configure("TEntry",fieldbackground=PANEL,foreground=FG)
        s.configure("TCombobox",fieldbackground=PANEL,foreground=FG)
        header=ttk.Frame(root,padding=(18,12)); header.pack(fill="x")
        ttk.Label(header,text="ReceiptDesk",style="Title.TLabel").pack(anchor="w")
        ttk.Label(header,text="Local review / OCR candidates are unverified. Confirm every value before export.",style="Muted.TLabel").pack(anchor="w")
        bar=ttk.Frame(root,padding=(18,0,18,8)); bar.pack(fill="x")
        self.open_btn=ttk.Button(bar,text="Open receipt…",command=self.open); self.open_btn.pack(side="left")
        self.ocr_btn=ttk.Button(bar,text="Suggest with OCR",command=self.scan); self.ocr_btn.pack(side="left",padx=6)
        self.stop_btn=ttk.Button(bar,text="Cancel OCR",command=self.cancel.set,state="disabled"); self.stop_btn.pack(side="left")
        ttk.Label(bar,text="OCR language:").pack(side="left",padx=(16,4)); self.lang=tk.StringVar(value="eng")
        ttk.Entry(bar,textvariable=self.lang,width=11).pack(side="left")
        ttk.Button(bar,text="Clear image / candidates",command=self.clear).pack(side="right")
        body=ttk.Panedwindow(root,orient=tk.HORIZONTAL); body.pack(fill="both",expand=True,padx=18,pady=4)
        left=ttk.Frame(body,padding=8); right=ttk.Frame(body,padding=8); body.add(left,weight=1); body.add(right,weight=2)
        ttk.Label(left,text="Receipt preview").pack(anchor="w")
        self.preview=tk.Canvas(left,width=260,height=190,bg=PANEL,highlightthickness=0); self.preview.pack(fill="both",expand=True,pady=6)
        ttk.Label(right,text="Unverified candidates · select to inspect / use",style="Muted.TLabel").pack(anchor="w")
        self.cand=self.table(right,("kind","value","line"),("Field","Candidate","Line"),(90,180,60),5)
        self.cand.bind("<<TreeviewSelect>>",self.show_context)
        self.context=tk.Text(right,height=2,width=28,bg=PANEL,fg=FG,wrap="word",relief="flat"); self.context.pack(fill="x",pady=4); self.context.configure(state="disabled")
        ttk.Button(right,text="Use selected candidate",command=self.use).pack(anchor="e")
        ttk.Label(right,text="Manually reviewed values").pack(anchor="w",pady=(7,4))
        fields=ttk.Frame(right); fields.pack(fill="x")
        self.date=tk.StringVar(); self.total=tk.StringVar(); self.currency=tk.StringVar()
        for i,(name,var) in enumerate((("Date YYYY-MM-DD",self.date),("Total 0.00",self.total),("Currency",self.currency))):
            fields.columnconfigure(i,weight=1)
            ttk.Label(fields,text=name).grid(row=0,column=i,sticky="w")
            if i==2: w=ttk.Combobox(fields,textvariable=var,values=CURRENCIES,width=9,state="readonly")
            else: w=ttk.Entry(fields,textvariable=var,width=12)
            w.grid(row=1,column=i,sticky="ew",padx=(0,5))
        self.confirm_btn=ttk.Button(right,text="Confirm / add row",command=self.add); self.confirm_btn.pack(anchor="e",pady=3)
        ttk.Label(right,text="Reviewed export table · date, total, currency only").pack(anchor="w")
        self.table_rows=self.table(right,("date","total","currency"),("Date","Total","Currency"),(130,100,100),4)
        actions=ttk.Frame(right); actions.pack(fill="x",pady=5)
        ttk.Button(actions,text="Edit selected",command=self.edit).pack(side="left")
        ttk.Button(actions,text="Remove selected",command=self.remove).pack(side="left",padx=5)
        ttk.Button(actions,text="Export CSV…",command=self.save).pack(side="right")
        self.status=tk.StringVar(value="Open an image or enter a reviewed row manually. No network use.")
        ttk.Label(root,textvariable=self.status,style="Muted.TLabel",padding=(18,8)).pack(fill="x")
    def table(self,parent,cols,labels,widths,height):
        holder=ttk.Frame(parent); holder.pack(fill="both",expand=True)
        t=ttk.Treeview(holder,columns=cols,show="headings",height=height,selectmode="browse")
        scroll=ttk.Scrollbar(holder,command=t.yview); t.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y"); t.pack(side="left",fill="both",expand=True)
        for c,h,w in zip(cols,labels,widths): t.heading(c,text=h); t.column(c,width=w,minwidth=50)
        return t
    def open(self):
        if self.busy: return
        path=filedialog.askopenfilename(filetypes=[("Receipt image","*.png *.jpg *.jpeg *.webp *.bmp *.tiff *.tif"),("All files","*.*")])
        if not path:return
        try:
            img=image_from(path); img.thumbnail((380,450))
            self.clear(); self.path=path; self.photo=ImageTk.PhotoImage(img)
            self.preview.create_image(8,8,anchor="nw",image=self.photo)
            self.status.set("Receipt loaded. OCR is optional; image stays local.")
        except Exception as e: messagebox.showerror("Open failed",str(e))
    def clear(self):
        if self.busy: return
        self.path=None; self.photo=None; self.preview.delete("all"); self.suggestions=[]
        self.cand.delete(*self.cand.get_children()); self.show_context()
        self.reset_fields()
        self.status.set("Image and candidates cleared; reviewed rows retained.")
    def scan(self):
        if self.busy or not self.path:return
        self.cancel.clear(); self.busy=True; self.open_btn.configure(state="disabled"); self.ocr_btn.configure(state="disabled");self.stop_btn.configure(state="normal")
        path=self.path; lang=self.lang.get(); self.status.set("Local OCR running…")
        def work():
            try:self.results.put((True,candidates(ocr(path,self.cancel,lang=lang))))
            except Exception as e:self.results.put((False,str(e)))
        threading.Thread(target=work,daemon=True).start();self.root.after(70,self.poll)
    def poll(self):
        try:ok,value=self.results.get_nowait()
        except queue.Empty:self.root.after(70,self.poll);return
        self.busy=False;self.open_btn.configure(state="normal");self.ocr_btn.configure(state="normal");self.stop_btn.configure(state="disabled")
        if ok and not self.cancel.is_set():
            self.suggestions=value;self.cand.delete(*self.cand.get_children());self.show_context()
            for i,c in enumerate(value):self.cand.insert("", "end",iid=str(i),values=(c.kind,c.value,c.line))
            self.status.set(f"{len(value)} unverified candidates. Confirm or correct manually.")
        else:self.status.set("OCR cancelled." if self.cancel.is_set() else value)
    def show_context(self,event=None):
        ids=self.cand.selection()
        self.context.configure(state="normal");self.context.delete("1.0","end")
        if ids and self.suggestions:self.context.insert("1.0",self.suggestions[int(ids[0])].context)
        self.context.configure(state="disabled")
    def use(self):
        ids=self.cand.selection()
        if not ids:return
        c=self.suggestions[int(ids[0])]
        if c.kind=="date":self.date.set(c.value)
        elif c.kind=="total":self.total.set(c.value)
        elif c.value in CURRENCIES:self.currency.set(c.value)
        else:self.status.set("Currency symbol is ambiguous. Choose currency manually.")
    def add(self):
        try:
            r=reviewed(self.date.get(),self.total.get(),self.currency.get())
            if self.edit_index is None:
                if len(self.rows)>=MAX_ROWS:raise ValueError("Reviewed row limit reached.")
                self.rows.append(r)
            else:self.rows[self.edit_index]=r
            self.reset_fields();self.refresh()
        except ValueError as e:messagebox.showerror("Check values",str(e))
    def reset_fields(self):
        self.edit_index=None;self.confirm_btn.configure(text="Confirm / add row")
        self.date.set("");self.total.set("");self.currency.set("")
    def refresh(self):
        self.table_rows.delete(*self.table_rows.get_children())
        for i,r in enumerate(self.rows):self.table_rows.insert("", "end",iid=str(i),values=(r.date,r.total,r.currency))
        self.status.set(f"{len(self.rows)} reviewed rows · no raw OCR or receipt filenames exported.")
    def remove(self):
        ids=self.table_rows.selection()
        if ids:self.rows.pop(int(ids[0]));self.reset_fields();self.refresh()
    def edit(self):
        ids=self.table_rows.selection()
        if not ids:return
        self.edit_index=int(ids[0]);r=self.rows[self.edit_index];self.date.set(r.date);self.total.set(r.total);self.currency.set(r.currency)
        self.confirm_btn.configure(text="Confirm / replace row")
        self.status.set("Edit values, then confirm replacement of the selected row.")
    def save(self):
        if not self.rows:return
        dest=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if dest:
            try:export(self.rows,dest);self.status.set("Exported reviewed date, total and currency only.")
            except (OSError,ValueError) as e:messagebox.showerror("Export failed",str(e))
    def close(self):
        self.cancel.set()
        if self.busy:self.root.after(100,self.close)
        else:self.root.destroy()
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
