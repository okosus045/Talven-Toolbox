"""Native desktop SheetPivot."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import json
import sheetpivot as core
BG='#111b28';PANEL='#1f2e3b';FG='#ecf4fa';MUTED='#9aafc1';ACCENT='#71d9b7'
class App:
    def __init__(self,root):
        self.root=root;root.title('SheetPivot');root.geometry('940x700');root.minsize(760,590);root.configure(bg=BG)
        self.path=None;self.table=None;self.report=None;self.results=None;self.group_names=[];self.numeric_name=None
        self.filename=tk.StringVar(value='No table selected');self.sep=tk.StringVar(value='auto');self.enc=tk.StringVar(value='auto');self.preview=tk.BooleanVar(value=False);self.status=tk.StringVar(value='Choose a local table and load headers.')
        s=ttk.Style(root);s.theme_use('clam');s.configure('.',font=('Segoe UI',10),background=BG,foreground=FG)
        s.configure('Title.TLabel',foreground=ACCENT,font=('Segoe UI',25,'bold'));s.configure('Muted.TLabel',foreground=MUTED);s.configure('Card.TFrame',background=PANEL)
        s.configure('TButton',background='#34546a',foreground=FG,padding=(11,6));s.map('TButton',background=[('active','#50748a')]);s.configure('Primary.TButton',background=ACCENT,foreground=BG)
        s.configure('TCombobox',fieldbackground=PANEL,foreground=FG);s.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)]);s.configure('TCheckbutton',background=PANEL,foreground=FG);s.map('TCheckbutton',background=[('active',PANEL)])
        body=ttk.Frame(root,padding=20);body.pack(fill='both',expand=True)
        ttk.Label(body,text='SHEETPIVOT',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Local categorical summaries  •  Decimal arithmetic  •  Read-only original',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        panel=ttk.Frame(body,padding=12,style='Card.TFrame');panel.pack(fill='x')
        ttk.Button(panel,text='Choose table…',command=self.choose).grid(row=0,column=0,sticky='w')
        ttk.Label(panel,textvariable=self.filename,background=PANEL).grid(row=0,column=1,columnspan=3,sticky='w',padx=8)
        ttk.Label(panel,text='Separator',background=PANEL).grid(row=1,column=0,sticky='w',pady=8)
        ttk.Combobox(panel,textvariable=self.sep,values=('auto',*core.DELIMITERS),state='readonly',width=12).grid(row=1,column=1,sticky='w')
        ttk.Label(panel,text='Encoding',background=PANEL).grid(row=1,column=2,padx=10)
        ttk.Combobox(panel,textvariable=self.enc,values=core.ENCODINGS,state='readonly',width=12).grid(row=1,column=3,sticky='w')
        ttk.Button(panel,text='Load headers',style='Primary.TButton',command=self.load).grid(row=1,column=4,padx=8)
        for v in (self.sep,self.enc):v.trace_add('write',lambda *_:self.invalidate())
        content=ttk.Frame(body);content.pack(fill='both',expand=True,pady=12)
        controls=ttk.Frame(content,style='Card.TFrame',padding=12);controls.pack(side='left',fill='y',padx=(0,12))
        ttk.Label(controls,text='GROUP COLUMNS (multi-select)',background=PANEL).pack(anchor='w')
        self.groups=tk.Listbox(controls,selectmode='extended',exportselection=False,width=32,height=8,bg=BG,fg=FG,selectbackground='#37665e',highlightthickness=0,relief='flat');self.groups.pack(fill='both',expand=True,pady=(4,10));self.groups.bind('<<ListboxSelect>>',lambda _:self.clear())
        ttk.Label(controls,text='OPTIONAL NUMERIC COLUMN',background=PANEL).pack(anchor='w')
        self.numeric=ttk.Combobox(controls,state='readonly',values=['(count only)']);self.numeric.current(0);self.numeric.pack(fill='x',pady=4);self.numeric.bind('<<ComboboxSelected>>',lambda _:self.clear())
        ttk.Checkbutton(controls,text='Reveal aggregate labels locally',variable=self.preview,command=self.clear).pack(anchor='w',pady=6)
        ttk.Button(controls,text='Aggregate',style='Primary.TButton',command=self.aggregate).pack(fill='x',pady=4)
        ttk.Button(controls,text='Export aggregates CSV…',command=self.export).pack(fill='x',pady=3)
        ttk.Button(controls,text='Save counts JSON…',command=self.save).pack(fill='x')
        self.out=tk.Text(content,wrap='word',background=PANEL,foreground=FG,relief='flat',font=('Consolas',10),padx=12,pady=10);self.out.pack(side='left',fill='both',expand=True);self.out.configure(state='disabled')
        ttk.Label(body,text='Exact Decimal totals; mean shown to 28 significant digits plus exact numerator/denominator. Exports reveal aggregate labels and values; formula-like labels receive an apostrophe.',style='Muted.TLabel',wraplength=880).pack(anchor='w',pady=(2,6))
        ttk.Label(body,textvariable=self.status,style='Muted.TLabel',wraplength=880).pack(anchor='w')
    def show(self,t):
        self.out.configure(state='normal');self.out.delete('1.0','end');self.out.insert('1.0',t);self.out.configure(state='disabled')
    def clear(self):
        self.report=None;self.results=None
        if hasattr(self,'out'):self.show('Choose columns and aggregate.')
    def invalidate(self):
        self.table=None
        if hasattr(self,'groups'):
            self.groups.delete(0,'end');self.numeric.configure(values=['(count only)']);self.numeric.current(0);self.clear()
    def choose(self):
        p=filedialog.askopenfilename()
        if p:self.path=Path(p);self.filename.set(self.path.name);self.invalidate()
    def load(self):
        self.invalidate()
        if not self.path:self.status.set('Choose a local table.');return
        try:self.table=core.load(self.path,self.sep.get(),self.enc.get())
        except core.TableError as e:self.status.set(str(e));return
        for h in self.table.headers:self.groups.insert('end',h)
        self.numeric.configure(values=('(count only)',*self.table.headers));self.numeric.current(0)
        self.status.set(f'Loaded {len(self.table.rows)} records. Separator: {self.table.delimiter}.')
    def aggregate(self):
        if not self.table:self.status.set('Load headers first.');return
        self.clear();self.group_names=[self.groups.get(i) for i in self.groups.curselection()];idx=self.numeric.current();self.numeric_name=self.table.headers[idx-1] if idx>0 else None
        try:self.report,self.results=core.aggregate(self.table,self.group_names,self.numeric_name)
        except core.PivotError as e:self.status.set(str(e));return
        data={'report':self.report}
        if self.preview.get():data['local_preview']=[core.group_record(k,g,self.numeric_name is not None) for k,g in list(self.results.items())[:core.MAX_PREVIEW]]
        self.show(json.dumps(data,ensure_ascii=True,indent=2));self.status.set('Aggregation complete. Default report contains counts only.')
    def export(self):
        if self.results is None:self.status.set('Aggregate first.');return
        if not messagebox.askyesno('Export aggregate data','This exports group labels and numeric aggregates. Formula-like labels are escaped, but review before sharing. Continue?',parent=self.root):return
        p=filedialog.asksaveasfilename(defaultextension='.csv')
        if p:
            try:core.export(p,self.group_names,self.results,self.numeric_name is not None);self.status.set('New CSV created.')
            except OSError:self.status.set('Cannot create CSV; existing files are not overwritten.')
    def save(self):
        if self.report is None:self.status.set('Aggregate first.');return
        p=filedialog.asksaveasfilename(defaultextension='.json')
        if p:
            try:
                with Path(p).open('x',encoding='utf-8') as f:json.dump(self.report,f,indent=2);f.write('\n')
                self.status.set('New counts report created.')
            except OSError:self.status.set('Cannot create report; existing files are not overwritten.')
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
