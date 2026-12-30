"""Native Tk desktop front end for SheetDiff."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import json
import sheetdiff as core
BG='#111b28';PANEL='#1d2c3b';FG='#e8f0f7';MUTED='#a9bbcc';ACCENT='#71d9b7'
class App:
    def __init__(self,root):
        self.root=root;root.title('SheetDiff');root.geometry('940x720');root.minsize(750,620);root.configure(bg=BG)
        self.paths=[None,None];self.tables=None;self.report=None
        self.names=[tk.StringVar(value='No file chosen') for _ in range(2)]
        self.sep=[tk.StringVar(value='auto') for _ in range(2)];self.enc=[tk.StringVar(value='auto') for _ in range(2)]
        self.preview=tk.BooleanVar(value=False);self.status=tk.StringVar(value='Choose two local tables, then load their headers.')
        self.style();body=ttk.Frame(root,padding=22);body.pack(fill='both',expand=True)
        ttk.Label(body,text='SHEETDIFF',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Compare tables by matching keys  •  Local only  •  Read-only inputs',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        cards=ttk.Frame(body);cards.pack(fill='x')
        for i,title in enumerate(('01  Original / left','02  Updated / right')):
            card=ttk.Frame(cards,style='Card.TFrame',padding=12);card.grid(row=0,column=i,sticky='nsew',padx=(0,6) if i==0 else (6,0));cards.columnconfigure(i,weight=1)
            ttk.Label(card,text=title,style='Card.TLabel').grid(row=0,column=0,columnspan=3,sticky='w')
            ttk.Button(card,text='Choose file…',command=lambda j=i:self.choose(j)).grid(row=1,column=0,sticky='w',pady=8)
            ttk.Label(card,textvariable=self.names[i],style='Card.TLabel',wraplength=230).grid(row=1,column=1,columnspan=2,sticky='w')
            ttk.Label(card,text='Separator',style='Card.TLabel').grid(row=2,column=0,sticky='w')
            ttk.Combobox(card,textvariable=self.sep[i],values=('auto',*core.DELIMITERS),state='readonly',width=11).grid(row=2,column=1,sticky='w')
            ttk.Label(card,text='Encoding',style='Card.TLabel').grid(row=3,column=0,sticky='w')
            ttk.Combobox(card,textvariable=self.enc[i],values=core.ENCODINGS,state='readonly',width=11).grid(row=3,column=1,sticky='w')
            for var in (self.sep[i],self.enc[i]):var.trace_add('write',lambda *_:self.invalidate())
        action=ttk.Frame(body);action.pack(fill='x',pady=10)
        ttk.Button(action,text='Load headers',style='Primary.TButton',command=self.load).pack(side='left')
        ttk.Label(action,text='Choose one or more matching key columns below.',style='Muted.TLabel').pack(side='left',padx=10)
        row=ttk.Frame(body);row.pack(fill='both',expand=True)
        keypanel=ttk.Frame(row,style='Card.TFrame',padding=12);keypanel.pack(side='left',fill='y',padx=(0,10))
        ttk.Label(keypanel,text='MATCHING KEY',style='Card.TLabel').pack(anchor='w')
        self.keys=tk.Listbox(keypanel,selectmode='extended',exportselection=False,width=23,background=BG,foreground=FG,selectbackground='#37665e',relief='flat',highlightthickness=0)
        self.keys.pack(fill='both',expand=True,pady=8)
        self.keys.bind('<<ListboxSelect>>',lambda _:self.clear_result())
        ttk.Checkbutton(keypanel,text='Reveal affected keys locally',variable=self.preview,command=self.clear_result).pack(anchor='w')
        ttk.Button(keypanel,text='Compare',style='Primary.TButton',command=self.compare).pack(fill='x',pady=8)
        ttk.Button(keypanel,text='Save counts report…',command=self.save).pack(fill='x')
        result=ttk.Frame(row,style='Card.TFrame',padding=12);result.pack(side='left',fill='both',expand=True)
        ttk.Label(result,text='RESULTS',style='Card.TLabel').pack(anchor='w')
        self.output=tk.Text(result,wrap='word',background=BG,foreground=FG,insertbackground=FG,relief='flat',font=('Consolas',11),padx=12,pady=12);self.output.pack(fill='both',expand=True,pady=(8,0));self.output.configure(state='disabled')
        ttk.Label(body,textvariable=self.status,style='Muted.TLabel',wraplength=820).pack(anchor='w',pady=(12,0))
    def style(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=('Segoe UI',10),background=BG,foreground=FG)
        s.configure('Title.TLabel',font=('Segoe UI',24,'bold'),foreground=ACCENT);s.configure('Muted.TLabel',foreground=MUTED);s.configure('Card.TFrame',background=PANEL);s.configure('Card.TLabel',background=PANEL)
        s.configure('TButton',background='#355064',foreground=FG,padding=(11,6),borderwidth=0);s.map('TButton',background=[('active','#48677a')]);s.configure('Primary.TButton',background=ACCENT,foreground=BG);s.map('Primary.TButton',background=[('active','#9ae8cd')])
        s.configure('TCombobox',fieldbackground=BG,foreground=FG,background='#355064');s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',FG)])
        s.configure('TCheckbutton',background=PANEL,foreground=FG);s.map('TCheckbutton',background=[('active',PANEL)])
    def display(self,content):
        self.output.configure(state='normal');self.output.delete('1.0','end');self.output.insert('1.0',content);self.output.configure(state='disabled')
    def clear_result(self):
        self.report=None;self.display('Select keys and compare.')
    def invalidate(self):
        self.tables=None
        if hasattr(self,'keys'):self.keys.delete(0,'end');self.clear_result()
    def choose(self,i):
        p=filedialog.askopenfilename(filetypes=[('Tables','*.csv *.tsv *.txt'),('All files','*')])
        if p:self.paths[i]=Path(p);self.names[i].set(Path(p).name);self.invalidate()
    def load(self):
        self.invalidate()
        if not all(self.paths):self.status.set('Choose both table files.');return
        try:self.tables=[core.load(self.paths[i],self.sep[i].get(),self.enc[i].get()) for i in range(2)]
        except core.DiffError as e:self.status.set(str(e));return
        a,b=self.tables
        for h in a.headers:
            if h in b.headers:self.keys.insert('end',h)
        self.status.set(f'Loaded {len(a.rows):,} and {len(b.rows):,} records. Separators: {a.delimiter}, {b.delimiter}. Headers shown locally.')
    def compare(self):
        if not self.tables:self.status.set('Load headers first.');return
        self.clear_result()
        try:self.report,details=core.compare(*self.tables,[self.keys.get(i) for i in self.keys.curselection()],preview=self.preview.get())
        except core.DiffError as e:self.status.set(str(e));return
        text='\n'.join(f'{key.replace("_"," ").title():28} {value}' for key,value in self.report.items())
        if self.preview.get():text+='\n\nLOCAL KEYS (up to 100)\n'+json.dumps(details,ensure_ascii=True,indent=2)
        self.display(text);self.status.set('Comparison complete. Report contains no key values or header names.')
    def save(self):
        if self.report is None:self.status.set('Compare successfully before saving.');return
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON report','*.json')])
        if p:
            try:core.save_report(self.report,p);self.status.set('Counts-only report saved.')
            except OSError:self.status.set('Cannot create report; existing files are not overwritten.')
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
