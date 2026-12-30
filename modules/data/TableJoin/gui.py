"""Native desktop TableJoin."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import json
import tablejoin as core
BG='#111b28';PANEL='#1f2e3b';FG='#ecf4fa';MUTED='#9aafc1';ACCENT='#71d9b7'
class App:
    def __init__(self,root):
        self.root=root;root.title('TableJoin');root.geometry('990x700');root.minsize(800,610);root.configure(bg=BG);self.paths=[None,None];self.tables=None;self.plan=None
        self.names=[tk.StringVar(value='No table selected') for _ in range(2)];self.sep=[tk.StringVar(value='auto') for _ in range(2)];self.enc=[tk.StringVar(value='auto') for _ in range(2)];self.mode=tk.StringVar(value='inner');self.status=tk.StringVar(value='Choose two local tables, then load their headers.')
        s=ttk.Style(root);s.theme_use('clam');s.configure('.',font=('Segoe UI',10),background=BG,foreground=FG)
        s.configure('Title.TLabel',foreground=ACCENT,font=('Segoe UI',25,'bold'));s.configure('Muted.TLabel',foreground=MUTED);s.configure('Card.TFrame',background=PANEL)
        s.configure('TButton',background='#34546a',foreground=FG,padding=(11,6));s.map('TButton',background=[('active','#50748a')]);s.configure('Primary.TButton',background=ACCENT,foreground=BG)
        s.configure('TCombobox',fieldbackground=PANEL,foreground=FG);s.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)])
        body=ttk.Frame(root,padding=20);body.pack(fill='both',expand=True)
        ttk.Label(body,text='TABLEJOIN',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Local inner / left joins  •  Unique exact keys  •  Read-only originals',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        cards=ttk.Frame(body);cards.pack(fill='both',expand=True)
        self.keys=[]
        for i,title in enumerate(('01  LEFT TABLE','02  RIGHT TABLE')):
            panel=ttk.Frame(cards,style='Card.TFrame',padding=12);panel.grid(row=0,column=i,sticky='nsew',padx=(0,6) if i==0 else (6,0));cards.columnconfigure(i,weight=1);cards.rowconfigure(0,weight=1)
            ttk.Label(panel,text=title,background=PANEL,font=('Segoe UI',12,'bold')).pack(anchor='w')
            ttk.Button(panel,text='Choose file…',command=lambda j=i:self.choose(j)).pack(anchor='w',pady=4)
            ttk.Label(panel,textvariable=self.names[i],background=PANEL,wraplength=280).pack(anchor='w')
            ttk.Label(panel,text='Separator / encoding',background=PANEL).pack(anchor='w',pady=(8,0));row=ttk.Frame(panel,style='Card.TFrame');row.pack(fill='x')
            ttk.Combobox(row,textvariable=self.sep[i],values=('auto',*core.DELIMITERS),state='readonly',width=11).pack(side='left');ttk.Combobox(row,textvariable=self.enc[i],values=core.ENCODINGS,state='readonly',width=11).pack(side='left',padx=6)
            ttk.Label(panel,text='KEY COLUMNS (multi-select)',background=PANEL).pack(anchor='w',pady=(8,0))
            keys=tk.Listbox(panel,selectmode='extended',exportselection=False,bg=BG,fg=FG,selectbackground='#37665e',highlightthickness=0,relief='flat',height=6);keys.pack(fill='both',expand=True,pady=4);keys.bind('<<ListboxSelect>>',lambda _:self.clear());self.keys.append(keys)
            for var in (self.sep[i],self.enc[i]):var.trace_add('write',lambda *_:self.invalidate())
        action=ttk.Frame(body);action.pack(fill='x',pady=10)
        ttk.Button(action,text='Load both headers',command=self.load).pack(side='left');ttk.Label(action,text='Join mode').pack(side='left',padx=8)
        mode=ttk.Combobox(action,state='readonly',textvariable=self.mode,values=('inner','left'),width=8);mode.pack(side='left');mode.bind('<<ComboboxSelected>>',lambda _:self.clear())
        ttk.Button(action,text='Preview counts',style='Primary.TButton',command=self.preview).pack(side='left',padx=10)
        ttk.Button(action,text='Export joined CSV…',command=self.export).pack(side='right');ttk.Button(action,text='Save counts JSON…',command=self.save).pack(side='right',padx=6)
        self.out=tk.Text(body,wrap='word',background=PANEL,foreground=FG,relief='flat',font=('Consolas',10),padx=12,pady=10,height=8);self.out.pack(fill='both',expand=True);self.out.configure(state='disabled')
        ttk.Label(body,text='Selected left and right keys pair in displayed header order. Preview shows counts only; export includes joined values, formula-like text prefixed with an apostrophe.',style='Muted.TLabel',wraplength=930).pack(anchor='w',pady=(8,4))
        ttk.Label(body,textvariable=self.status,style='Muted.TLabel',wraplength=930).pack(anchor='w')
    def show(self,t):
        self.out.configure(state='normal');self.out.delete('1.0','end');self.out.insert('1.0',t);self.out.configure(state='disabled')
    def clear(self):
        self.plan=None
        if hasattr(self,'out'):self.show('Select paired key columns and preview.')
    def invalidate(self):
        self.tables=None
        for keys in self.keys:keys.delete(0,'end')
        self.clear()
    def choose(self,i):
        path=filedialog.askopenfilename()
        if path:self.paths[i]=Path(path);self.names[i].set(Path(path).name);self.invalidate()
    def load(self):
        self.invalidate()
        if not all(self.paths):self.status.set('Choose both files.');return
        try:self.tables=[core.load(self.paths[i],self.sep[i].get(),self.enc[i].get()) for i in range(2)]
        except core.TableError as e:self.status.set(str(e));return
        for i,table in enumerate(self.tables):
            for h in table.headers:self.keys[i].insert('end',h)
        self.status.set(f'Loaded {len(self.tables[0].rows)} and {len(self.tables[1].rows)} records.')
    def preview(self):
        self.clear()
        if not self.tables:self.status.set('Load headers first.');return
        keys=[[box.get(i) for i in box.curselection()] for box in self.keys]
        try:self.plan=core.plan(*self.tables,*keys,self.mode.get())
        except core.JoinError as e:self.status.set(str(e));return
        self.show(json.dumps(self.plan.report,indent=2));self.status.set('Preview complete. No row values shown.')
    def export(self):
        if not self.plan:self.status.set('Preview first.');return
        if not messagebox.askyesno('Export joined values','The new CSV contains both tables’ matched values. Formula-like text is escaped; review before sharing. Continue?',parent=self.root):return
        path=filedialog.asksaveasfilename(defaultextension='.csv')
        if path:
            try:core.export(self.plan,path);self.status.set('New CSV created.')
            except (OSError,core.JoinError) as e:self.status.set(str(e) if isinstance(e,core.JoinError) else 'Cannot create CSV; existing files are not overwritten.')
    def save(self):
        if not self.plan:self.status.set('Preview first.');return
        path=filedialog.asksaveasfilename(defaultextension='.json')
        if path:
            try:
                with Path(path).open('x',encoding='utf-8') as f:json.dump(self.plan.report,f,indent=2);f.write('\n')
                self.status.set('New counts report created.')
            except OSError:self.status.set('Cannot create report; existing files are not overwritten.')
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
