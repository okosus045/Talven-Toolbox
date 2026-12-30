#!/usr/bin/env python3
"""DataSlice native desktop preview and explicit new-directory export."""
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,simpledialog,ttk

import dataslice as core

BG='#101a25'; PANEL='#1c2936'; BORDER='#354958'; TEXT='#eaf2f8'; MUTED='#a2b3c5'; ACCENT='#60d8bc'; WARN='#f8cb86'; PAGE=200
FONT=('Segoe UI',10)


class App:
    def __init__(self,root):
        self.root=root;root.title('DataSlice');root.geometry('1110x710');root.minsize(890,650);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.filename=tk.StringVar(value='No table selected');self.mode=tk.StringVar(value='rows');self.amount=tk.StringVar(value='1000');self.encoding=tk.StringVar(value='auto');self.delimiter=tk.StringVar(value='auto');self.outdel=tk.StringVar(value='same');self.header=tk.BooleanVar(value=True);self.bom=tk.BooleanVar(value=True);self.escape=tk.BooleanVar(value=False)
        self.amount_label=tk.StringVar(value='Data rows per part');self.summary=tk.StringVar(value='No split preview');self.size=tk.StringVar(value='—');self.parts=tk.StringVar(value='—');self.rows=tk.StringVar(value='—');self.status=tk.StringVar(value='Select a local CSV or TSV file.');self.page_text=tk.StringVar(value='0 / 0')
        self.source=None;self.plan=None;self.plan_source=None;self.generation=0;self.worker=None;self.cancel=None;self.events=queue.Queue();self.page=0;self.closing=False
        self.theme();self.layout()
        for var in (self.mode,self.amount,self.encoding,self.delimiter,self.outdel,self.header,self.bom,self.escape):var.trace_add('write',self.changed)
        root.after(85,self.poll)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=FONT,background=BG,foreground=TEXT,bordercolor=BORDER)
        s.configure('TFrame',background=BG);s.configure('Panel.TFrame',background=PANEL);s.configure('TLabel',background=BG,foreground=TEXT);s.configure('Title.TLabel',font=('Segoe UI',26,'bold'));s.configure('Sub.TLabel',foreground=MUTED);s.configure('Accent.TLabel',foreground=ACCENT,font=('Segoe UI',10,'bold'))
        s.configure('Card.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',13,'bold'));s.configure('Panel.TLabel',background=PANEL,foreground=TEXT);s.configure('Muted.TLabel',background=PANEL,foreground=MUTED,font=('Segoe UI',9));s.configure('Hero.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',18,'bold'));s.configure('Summary.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',12,'bold'))
        s.configure('TEntry',fieldbackground=BG,foreground=TEXT,insertcolor=TEXT,padding=4);s.configure('TCombobox',fieldbackground=BG,background=BORDER,foreground=TEXT,arrowcolor=TEXT,padding=3);s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',TEXT)])
        s.configure('TCheckbutton',background=PANEL,foreground=TEXT,indicatorcolor=BG);s.map('TCheckbutton',background=[('active',PANEL)],indicatorcolor=[('selected',ACCENT)])
        s.configure('TButton',background=BORDER,foreground=TEXT,borderwidth=0,padding=(11,4));s.map('TButton',background=[('active','#486171'),('disabled',PANEL)],foreground=[('disabled',MUTED)])
        s.configure('Primary.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'));s.map('Primary.TButton',background=[('active','#8becd6'),('disabled',BORDER)],foreground=[('disabled',MUTED)])
        s.configure('Treeview',background=BG,fieldbackground=BG,foreground=TEXT,borderwidth=0,rowheight=26);s.configure('Treeview.Heading',background=BORDER,foreground=TEXT,font=('Segoe UI',9,'bold'),padding=6);s.map('Treeview',background=[('selected','#365f63')],foreground=[('selected',TEXT)])
        s.configure('Horizontal.TProgressbar',troughcolor=BORDER,background=ACCENT,bordercolor=BORDER)

    def layout(self):
        main=ttk.Frame(self.root,padding=(18,10));main.pack(fill='both',expand=True);main.columnconfigure(0,weight=2);main.columnconfigure(1,weight=4);main.rowconfigure(2,weight=1)
        head=ttk.Frame(main);head.grid(row=0,column=0,columnspan=2,sticky='ew');ttk.Label(head,text='DataSlice',style='Title.TLabel').pack(side='left');ttk.Label(head,text='LOCAL TABLE SLICER   /   '+core.VERSION,style='Accent.TLabel').pack(side='right')
        ttk.Label(main,text='Split a table by logical records or an exact byte budget. Preview every part before writing.',style='Sub.TLabel').grid(row=1,column=0,columnspan=2,sticky='w',pady=(4,16))
        left=ttk.Frame(main,style='Panel.TFrame',padding=10);left.grid(row=2,column=0,sticky='nsew',padx=(0,7));left.columnconfigure(0,weight=1);left.columnconfigure(1,weight=1)
        ttk.Label(left,text='01   Slice configuration',style='Card.TLabel').grid(row=0,column=0,columnspan=2,sticky='w')
        self.browse_button=ttk.Button(left,text='Choose CSV / TSV…',style='Primary.TButton',command=self.browse);self.browse_button.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(6,3));ttk.Label(left,textvariable=self.filename,style='Muted.TLabel',wraplength=280).grid(row=2,column=0,columnspan=2,sticky='w')
        self.label(left,'Split mode',3,0);ttk.Label(left,textvariable=self.amount_label,style='Muted.TLabel').grid(row=3,column=1,sticky='w',padx=(4,0),pady=(9,3))
        mode_box=ttk.Combobox(left,textvariable=self.mode,values=('rows','KiB'),state='readonly',width=10);mode_box.grid(row=4,column=0,sticky='ew',padx=(0,4));mode_box.bind('<<ComboboxSelected>>',self.mode_changed);ttk.Entry(left,textvariable=self.amount,width=10).grid(row=4,column=1,sticky='ew',padx=(4,0))
        self.label(left,'Source encoding',5,0);self.label(left,'Source delimiter',5,1)
        ttk.Combobox(left,textvariable=self.encoding,values=core.ENCODINGS,state='readonly',width=10).grid(row=6,column=0,sticky='ew',padx=(0,4));ttk.Combobox(left,textvariable=self.delimiter,values=['auto',*core.DELIMITERS],state='readonly',width=10).grid(row=6,column=1,sticky='ew',padx=(4,0))
        ttk.Label(left,text='Output delimiter (UTF-8)',style='Muted.TLabel').grid(row=7,column=0,columnspan=2,sticky='w',pady=(9,3));ttk.Combobox(left,textvariable=self.outdel,values=['same',*core.DELIMITERS],state='readonly').grid(row=8,column=0,columnspan=2,sticky='ew')
        ttk.Checkbutton(left,text='Repeat first record as header',variable=self.header).grid(row=9,column=0,columnspan=2,sticky='w',pady=(5,0));ttk.Checkbutton(left,text='Include UTF-8 BOM in each part',variable=self.bom).grid(row=10,column=0,columnspan=2,sticky='w');ttk.Checkbutton(left,text='Escape formula-like cells (changes values)',variable=self.escape).grid(row=11,column=0,columnspan=2,sticky='w')
        ttk.Label(left,text='Quoted multiline cells stay in a single logical record. Byte mode includes the repeated header, BOM and encoded fields.',style='Muted.TLabel',wraplength=280).grid(row=12,column=0,columnspan=2,sticky='w',pady=(9,7))
        self.preview_button=ttk.Button(left,text='Generate exact preview',style='Primary.TButton',command=self.start_preview);self.preview_button.grid(row=13,column=0,columnspan=2,sticky='ew',pady=(8,0));self.cancel_button=ttk.Button(left,text='Cancel operation',command=self.stop,state='disabled');self.cancel_button.grid(row=14,column=0,columnspan=2,sticky='ew',pady=(6,0))
        ttk.Label(left,text='No files written during preview. Split exports only to a new directory; originals and existing folders are never overwritten.',style='Muted.TLabel',wraplength=280).grid(row=15,column=0,columnspan=2,sticky='w',pady=(13,0))
        right=ttk.Frame(main,style='Panel.TFrame',padding=10);right.grid(row=2,column=1,sticky='nsew',padx=(7,0));right.columnconfigure(0,weight=1);right.rowconfigure(5,weight=1)
        ttk.Label(right,text='02   Verified part plan',style='Card.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(right,textvariable=self.summary,style='Summary.TLabel',wraplength=550).grid(row=1,column=0,sticky='w',pady=(8,6));self.progress=ttk.Progressbar(right,mode='indeterminate');self.progress.grid(row=2,column=0,sticky='ew',pady=(3,8))
        metrics=ttk.Frame(right,style='Panel.TFrame');metrics.grid(row=3,column=0,sticky='ew');metrics.columnconfigure((0,1,2),weight=1)
        for i,(label,var) in enumerate((('PARTS',self.parts),('DATA ROWS',self.rows),('TOTAL PART SIZE',self.size))):ttk.Label(metrics,text=label,style='Muted.TLabel').grid(row=0,column=i,sticky='w');ttk.Label(metrics,textvariable=var,style='Hero.TLabel').grid(row=1,column=i,sticky='w')
        ttk.Label(right,text='PART MAP  /  byte counts include headers and BOM',style='Muted.TLabel').grid(row=4,column=0,sticky='w',pady=(10,4))
        frame=ttk.Frame(right,style='Panel.TFrame');frame.grid(row=5,column=0,sticky='nsew');frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1);self.tree=ttk.Treeview(frame,columns=('file','rows','bytes'),show='headings',height=4)
        for col,title,width in [('file','PART FILE',210),('rows','DATA ROWS',105),('bytes','EXACT BYTES',125)]:self.tree.heading(col,text=title);self.tree.column(col,width=width,minwidth=60,anchor='w' if col=='file' else 'e')
        scroll=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);self.tree.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns')
        pager=ttk.Frame(right,style='Panel.TFrame');pager.grid(row=6,column=0,sticky='ew',pady=(6,4));ttk.Button(pager,text='‹ Previous',command=lambda:self.move_page(-1)).pack(side='left');ttk.Label(pager,textvariable=self.page_text,style='Muted.TLabel').pack(side='left',padx=12);ttk.Button(pager,text='Next ›',command=lambda:self.move_page(1)).pack(side='left')
        self.notes=tk.Text(right,bg=BG,fg=TEXT,relief='flat',wrap='word',padx=9,pady=8,font=FONT,width=45,height=5,state='disabled');self.notes.grid(row=7,column=0,sticky='ew',pady=(4,8));self.set_notes('No source data or row values are included in this preview. Formula-like cells are warned about; escaping is optional and changes values.')
        self.split_button=ttk.Button(right,text='Split into a new output directory…',style='Primary.TButton',command=self.start_split,state='disabled');self.split_button.grid(row=8,column=0,sticky='ew');ttk.Label(main,textvariable=self.status,style='Accent.TLabel',wraplength=850).grid(row=3,column=0,columnspan=2,sticky='w',pady=(6,0))

    def label(self,parent,text,row,col):ttk.Label(parent,text=text,style='Muted.TLabel').grid(row=row,column=col,sticky='w',padx=(4,0) if col==1 else (0,0),pady=(9,3))
    def set_notes(self,text):self.notes.configure(state='normal');self.notes.delete('1.0','end');self.notes.insert('1.0',text);self.notes.configure(state='disabled')
    def mode_changed(self,_event=None):self.amount_label.set('Data rows per part' if self.mode.get()=='rows' else 'Target KiB per part')
    def changed(self,*_):self.generation+=1;self.clear();self.status.set('Settings changed. Generate a fresh preview.')
    def clear(self):self.plan=None;self.plan_source=None;self.page=0;self.summary.set('No current preview');self.parts.set('—');self.rows.set('—');self.size.set('—');self.tree.delete(*self.tree.get_children());self.page_text.set('0 / 0');self.split_button.configure(state='disabled')
    def browse(self):
        if self.worker and self.worker.is_alive():return
        path=filedialog.askopenfilename(parent=self.root,title='Select table',filetypes=[('CSV/TSV','*.csv *.tsv *.txt'),('All files','*')]);
        if path:self.source=Path(path);self.filename.set(self.source.name);self.generation+=1;self.clear();self.status.set('Source selected. Choose split criterion and preview.')
    def options(self):
        rows=int(self.amount.get()) if self.mode.get()=='rows' else None;budget=int(float(self.amount.get())*1024) if self.mode.get()!='rows' else None
        options=core.Options(rows,budget,self.encoding.get(),self.delimiter.get(),self.outdel.get(),self.header.get(),self.bom.get(),self.escape.get());core.validate(options);return options
    def begin(self,worker):
        self.cancel=threading.Event();self.progress.start(14);self.preview_button.configure(state='disabled');self.browse_button.configure(state='disabled');self.split_button.configure(state='disabled');self.cancel_button.configure(state='normal');self.worker=threading.Thread(target=worker,daemon=False);self.worker.start()
    def start_preview(self):
        if self.worker and self.worker.is_alive():return
        if self.source is None:messagebox.showinfo('Select source','Choose a local CSV or TSV.',parent=self.root);return
        try:options=self.options();core.source_signature(self.source)
        except (ValueError,OverflowError,OSError,core.SliceError) as err:messagebox.showwarning('Check settings',str(err),parent=self.root);return
        source=self.source;generation=self.generation;self.clear();self.status.set('Calculating encoded logical records locally…')
        def work():
            try:r=core.preview(source,options,self.cancel,lambda phase,n:self.events.put(('progress',(phase,n))));self.events.put(('preview',(source,generation,r)))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.SliceError,ValueError,OSError) as exc:self.events.put(('error',str(exc)))
        self.begin(work)
    def start_split(self):
        if not self.plan or self.worker and self.worker.is_alive():return
        plan=self.plan;source=self.plan_source
        if plan.report['formula_like_source_cells'] and not plan.options.escape_formulas:
            if not messagebox.askyesno('Formula-like cells preserved','The source contains possible spreadsheet formula values. DataSlice does not execute them. Preserve them in the output as selected?',parent=self.root):return
        if plan.options.escape_formulas:
            if not messagebox.askyesno('Escape selected values?','Escaping prefixes apostrophes to flagged cells; this intentionally changes those values. Continue?',parent=self.root):return
        parent=filedialog.askdirectory(parent=self.root,title='Choose parent folder for a new output directory');
        if not parent:return
        name=simpledialog.askstring('New output folder','Name for a new directory (not an existing one):',initialvalue=source.stem+'-parts',parent=self.root)
        if not name:return
        if name in ('.','..') or any(c in name for c in '/\\') or name!=name.strip():messagebox.showwarning('Invalid folder name','Choose a single ordinary directory name.',parent=self.root);return
        dest=Path(parent)/name
        if dest.exists() or dest.is_symlink():messagebox.showwarning('Choose a new directory','Existing folders are never overwritten.',parent=self.root);return
        self.status.set('Rechecking exact part bytes and staging new directory…')
        def work():
            try:r=core.split(source,dest,plan.options,plan,self.cancel,lambda phase,n:self.events.put(('progress',(phase,n))));self.events.put(('split',r))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.SliceError,ValueError,OSError) as exc:self.events.put(('error',str(exc)))
        self.begin(work)
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=='progress':phase,n=data;self.status.set(f'Processing locally · {phase} {n:,}');continue
                self.progress.stop();self.preview_button.configure(state='normal');self.browse_button.configure(state='normal');self.cancel_button.configure(state='disabled')
                if kind=='preview':
                    source,generation,plan=data
                    if generation==self.generation:self.plan_source=source;self.plan=plan;self.render();self.status.set('Exact preview ready. No files written.')
                    else:self.status.set('Settings changed during preview; calculate a fresh plan.')
                elif kind=='split':self.status.set(f"Export complete · {data['part_count']} parts verified; COMPLETE.json marker created.")
                elif kind=='cancelled':self.status.set('Cancelled. No completed output.')
                else:self.status.set('Operation failed.');self.set_notes(data)
                if self.plan:self.split_button.configure(state='normal')
        except queue.Empty:pass
        if self.closing and not (self.worker and self.worker.is_alive()):self.root.destroy();return
        self.root.after(85,self.poll)
    def render(self):
        r=self.plan.report;self.summary.set(f"{r['input_encoding']} / {r['input_delimiter']} → {r['output_encoding']} / {r['output_delimiter']}");self.parts.set(str(r['part_count']));self.rows.set(f"{r['data_rows']:,}");self.size.set(f"{r['total_bytes']/1024:.1f} KiB");self.set_notes(f"Formula-like source cells: {r['formula_like_source_cells']:,} · escaped output cells: {r['formula_cells_escaped_in_output']:,} · ragged data rows: {r['ragged_data_rows']:,}\n"+'\n'.join(r['notes']));self.refresh_page()
    def refresh_page(self):
        rows=self.plan.report['parts'] if self.plan else [];pages=(len(rows)+PAGE-1)//PAGE;self.page=min(self.page,max(pages-1,0));self.page_text.set(f'{self.page+1 if pages else 0} / {pages} · {len(rows):,} parts');self.tree.delete(*self.tree.get_children())
        for row in rows[self.page*PAGE:(self.page+1)*PAGE]:self.tree.insert('','end',values=(row['filename'],f"{row['data_rows']:,}",f"{row['bytes']:,}"))
    def move_page(self,d):self.page=max(0,self.page+d);self.refresh_page()
    def stop(self):
        if self.cancel:self.cancel.set();self.cancel_button.configure(state='disabled');self.status.set('Cancelling and cleaning owned staging files…')
    def close(self):
        if self.worker and self.worker.is_alive():self.closing=True;self.stop()
        else:self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()

if __name__=='__main__':main()
