#!/usr/bin/env python3
"""RenamePlan native preview interface. There is deliberately no Apply button."""
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import renameplan as core

BG='#111b26'; PANEL='#1c2936'; BORDER='#354958'; TEXT='#e8f1f8'; MUTED='#a2b3c5'; ACCENT='#60d8bc'; WARN='#f9cd86'; BAD='#ff8d9d'; PAGE=200
FONT=('Segoe UI',10)


class App:
    def __init__(self,root):
        self.root=root;root.title('RenamePlan');root.geometry('1110x710');root.minsize(890,630);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.folder=tk.StringVar();self.mode=tk.StringVar(value='normalize');self.pattern=tk.StringVar(value=core.DEFAULT_PATTERN);self.match=tk.StringVar(value='*');self.start_number=tk.StringVar(value='1');self.fixed_date=tk.StringVar();self.recursive=tk.BooleanVar(value=False);self.hidden=tk.BooleanVar(value=False)
        self.summary=tk.StringVar(value='No preview yet');self.status=tk.StringVar(value='Select a folder and naming rule.');self.detail=tk.StringVar(value='Select a row to inspect warnings.');self.page_text=tk.StringVar(value='0 / 0');self.filter=tk.StringVar(value='All files')
        self.events=queue.Queue();self.worker=None;self.cancel=None;self.closing=False;self.report=None;self.report_root=None;self.page=0;self.visible={}
        self.theme();self.layout();root.after(85,self.poll)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=FONT,background=BG,foreground=TEXT,bordercolor=BORDER)
        s.configure('TFrame',background=BG);s.configure('Panel.TFrame',background=PANEL);s.configure('TLabel',background=BG,foreground=TEXT);s.configure('Title.TLabel',font=('Segoe UI',26,'bold'));s.configure('Sub.TLabel',foreground=MUTED);s.configure('Accent.TLabel',foreground=ACCENT,font=('Segoe UI',10,'bold'))
        s.configure('Card.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',13,'bold'));s.configure('Panel.TLabel',background=PANEL,foreground=TEXT);s.configure('Muted.TLabel',background=PANEL,foreground=MUTED,font=('Segoe UI',9));s.configure('Summary.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',12,'bold'))
        s.configure('TEntry',fieldbackground=BG,foreground=TEXT,insertcolor=TEXT,padding=4);s.configure('TCombobox',fieldbackground=BG,background=BORDER,foreground=TEXT,arrowcolor=TEXT,padding=3);s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',TEXT)])
        s.configure('TCheckbutton',background=PANEL,foreground=TEXT,indicatorcolor=BG);s.map('TCheckbutton',background=[('active',PANEL)],indicatorcolor=[('selected',ACCENT)])
        s.configure('TButton',background=BORDER,foreground=TEXT,borderwidth=0,padding=(11,4));s.map('TButton',background=[('active','#4a6070'),('disabled',PANEL)],foreground=[('disabled',MUTED)])
        s.configure('Primary.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'));s.map('Primary.TButton',background=[('active','#8becd6'),('disabled',BORDER)],foreground=[('disabled',MUTED)])
        s.configure('Treeview',background=BG,fieldbackground=BG,foreground=TEXT,borderwidth=0,rowheight=26);s.configure('Treeview.Heading',background=BORDER,foreground=TEXT,font=('Segoe UI',9,'bold'),padding=6);s.map('Treeview',background=[('selected','#365f63')],foreground=[('selected',TEXT)])
        s.configure('Horizontal.TProgressbar',troughcolor=BORDER,background=ACCENT,bordercolor=BORDER)

    def layout(self):
        main=ttk.Frame(self.root,padding=(18,10));main.pack(fill='both',expand=True);main.columnconfigure(0,weight=2);main.columnconfigure(1,weight=4);main.rowconfigure(2,weight=1)
        head=ttk.Frame(main);head.grid(row=0,column=0,columnspan=2,sticky='ew');ttk.Label(head,text='RenamePlan',style='Title.TLabel').pack(side='left');ttk.Label(head,text='PREVIEW ONLY   /   '+core.VERSION,style='Accent.TLabel').pack(side='right')
        ttk.Label(main,text='See exactly what a batch rename would do, and catch portability conflicts before touching files.',style='Sub.TLabel').grid(row=1,column=0,columnspan=2,sticky='w',pady=(4,8))
        left=ttk.Frame(main,style='Panel.TFrame',padding=10);left.grid(row=2,column=0,sticky='nsew',padx=(0,7));left.columnconfigure(0,weight=1)
        ttk.Label(left,text='01   Naming configuration',style='Card.TLabel').grid(row=0,column=0,columnspan=2,sticky='w')
        self.label(left,'Folder',1);ttk.Entry(left,textvariable=self.folder).grid(row=2,column=0,sticky='ew');ttk.Button(left,text='Browse…',command=self.browse).grid(row=2,column=1,padx=(6,0))
        self.label(left,'Naming mode',3);self.mode_box=ttk.Combobox(left,textvariable=self.mode,values=core.MODES,state='readonly');self.mode_box.grid(row=4,column=0,columnspan=2,sticky='ew');self.mode_box.bind('<<ComboboxSelected>>',self.mode_changed)
        self.label(left,'Output pattern (template mode)',5);self.pattern_entry=ttk.Entry(left,textvariable=self.pattern);self.pattern_entry.grid(row=6,column=0,columnspan=2,sticky='ew')
        ttk.Label(left,text='{stem}, {name}, {ext}, {date}, {n:03d}',style='Muted.TLabel',wraplength=275).grid(row=7,column=0,columnspan=2,sticky='w',pady=(3,0))
        self.label(left,'Include only names matching glob',8);ttk.Entry(left,textvariable=self.match).grid(row=9,column=0,columnspan=2,sticky='ew')
        self.label(left,'Start number',10);self.start_entry=ttk.Entry(left,textvariable=self.start_number);self.start_entry.grid(row=11,column=0,columnspan=2,sticky='ew')
        self.label(left,'Fixed date YYYY-MM-DD (optional)',12);self.date_entry=ttk.Entry(left,textvariable=self.fixed_date);self.date_entry.grid(row=13,column=0,columnspan=2,sticky='ew')
        ttk.Label(left,text='Date defaults to file modification date in UTC.',style='Muted.TLabel',wraplength=270).grid(row=14,column=0,columnspan=2,sticky='w',pady=(2,6))
        ttk.Checkbutton(left,text='Include subfolders',variable=self.recursive).grid(row=15,column=0,columnspan=2,sticky='w');ttk.Checkbutton(left,text='Include dot-prefixed names',variable=self.hidden).grid(row=16,column=0,columnspan=2,sticky='w')
        self.preview_button=ttk.Button(left,text='Generate preview',style='Primary.TButton',command=self.start);self.preview_button.grid(row=17,column=0,columnspan=2,sticky='ew',pady=(6,0));self.cancel_button=ttk.Button(left,text='Cancel scan',command=self.stop,state='disabled');self.cancel_button.grid(row=18,column=0,columnspan=2,sticky='ew',pady=(6,0))
        ttk.Label(left,text='No files are renamed. Only a new report can be created on explicit export.',style='Muted.TLabel',wraplength=275).grid(row=19,column=0,columnspan=2,sticky='w',pady=(5,0))
        right=ttk.Frame(main,style='Panel.TFrame',padding=10);right.grid(row=2,column=1,sticky='nsew',padx=(7,0));right.columnconfigure(0,weight=1);right.rowconfigure(4,weight=1)
        ttk.Label(right,text='02   Proposed filename map',style='Card.TLabel').grid(row=0,column=0,columnspan=2,sticky='w');ttk.Label(right,textvariable=self.summary,style='Summary.TLabel',wraplength=550).grid(row=1,column=0,columnspan=2,sticky='w',pady=(8,4))
        self.progress=ttk.Progressbar(right,mode='indeterminate');self.progress.grid(row=2,column=0,columnspan=2,sticky='ew',pady=(6,8))
        chooser=ttk.Combobox(right,textvariable=self.filter,values=('All files','Changed','Blocked','Warning','Ready','Unchanged'),state='readonly',width=16);chooser.grid(row=3,column=0,sticky='w');chooser.bind('<<ComboboxSelected>>',self.reset_page)
        self.export_button=ttk.Button(right,text='Export JSON plan…',command=self.export,state='disabled');self.export_button.grid(row=3,column=1,sticky='e')
        table=ttk.Frame(right,style='Panel.TFrame');table.grid(row=4,column=0,columnspan=2,sticky='nsew',pady=(9,0));table.columnconfigure(0,weight=1);table.rowconfigure(0,weight=1)
        self.tree=ttk.Treeview(table,columns=('before','after','status'),show='headings',selectmode='browse',height=5)
        for col,heading,w in [('before','ORIGINAL',230),('after','PROPOSED',230),('status','STATUS',90)]:self.tree.heading(col,text=heading);self.tree.column(col,width=w,minwidth=60,stretch=col!='status')
        for state,color in [('ready',ACCENT),('blocked',BAD),('warning',WARN),('unchanged',MUTED)]:self.tree.tag_configure(state,foreground=color)
        vscroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview);hscroll=ttk.Scrollbar(table,orient='horizontal',command=self.tree.xview);self.tree.configure(yscrollcommand=vscroll.set,xscrollcommand=hscroll.set);self.tree.grid(row=0,column=0,sticky='nsew');vscroll.grid(row=0,column=1,sticky='ns');hscroll.grid(row=1,column=0,sticky='ew');self.tree.bind('<<TreeviewSelect>>',self.show_details)
        pager=ttk.Frame(right,style='Panel.TFrame');pager.grid(row=5,column=0,columnspan=2,sticky='ew',pady=(6,4));ttk.Button(pager,text='‹ Previous',command=lambda:self.move_page(-1)).pack(side='left');ttk.Label(pager,textvariable=self.page_text,style='Muted.TLabel').pack(side='left',padx=12);ttk.Button(pager,text='Next ›',command=lambda:self.move_page(1)).pack(side='left')
        ttk.Label(right,text='ISSUES AND NOTES',style='Muted.TLabel').grid(row=6,column=0,columnspan=2,sticky='w',pady=(4,3))
        self.info=tk.Text(right,bg=BG,fg=TEXT,relief='flat',wrap='word',padx=8,pady=7,font=FONT,width=45,height=5,state='disabled');self.info.grid(row=7,column=0,columnspan=2,sticky='ew');self.set_info('Select a row to inspect filename portability and conflicts. The JSON plan includes inverse mappings only if all selected proposals pass conflict checks.')
        ttk.Label(main,textvariable=self.status,style='Accent.TLabel',wraplength=850).grid(row=3,column=0,columnspan=2,sticky='w',pady=(6,0));self.mode_changed()

    def label(self,parent,text,row):ttk.Label(parent,text=text,style='Muted.TLabel').grid(row=row,column=0,columnspan=2,sticky='w',pady=(5,2))
    def mode_changed(self,_event=None):
        mode=self.mode.get();self.pattern_entry.configure(state='normal' if mode=='pattern' else 'disabled');self.start_entry.configure(state='normal' if mode in ('pattern','date-number') else 'disabled');self.date_entry.configure(state='normal' if mode in ('pattern','date-number') else 'disabled')
    def browse(self):
        path=filedialog.askdirectory(parent=self.root,title='Select folder to preview');
        if path:self.folder.set(path)
    def start(self):
        if self.worker and self.worker.is_alive():return
        try:
            if not self.folder.get():raise ValueError('Choose a folder first.')
            root=core.root_path(Path(self.folder.get()));mode=self.mode.get();pattern=self.pattern.get();match=self.match.get();recursive=self.recursive.get();hidden=self.hidden.get()
            start=int(self.start_number.get()) if mode in ('pattern','date-number') else 1;fixed=core.validate_date(self.fixed_date.get()) if mode in ('pattern','date-number') else None
            if mode=='pattern':core.validate_pattern(pattern)
        except (ValueError,OSError) as exc:messagebox.showwarning('Check settings',str(exc),parent=self.root);return
        self.report=None;self.report_root=root;self.page=0;self.refresh();self.cancel=threading.Event();self.preview_button.configure(state='disabled');self.cancel_button.configure(state='normal');self.export_button.configure(state='disabled');self.progress.start(14);self.status.set('Reading names and metadata only…')
        def work():
            try:r=core.make_plan(root,mode,pattern,match,recursive,hidden,start,fixed,cancel=self.cancel,progress=lambda n:self.events.put(('progress',n)));self.events.put(('done',r))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (ValueError,OSError) as err:self.events.put(('error',str(err)))
        self.worker=threading.Thread(target=work,daemon=False);self.worker.start()
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=='progress':self.status.set(f'Checking names · {data:,} entries examined');continue
                self.progress.stop();self.cancel_button.configure(state='disabled');self.preview_button.configure(state='normal')
                if kind=='done':self.report=data;self.refresh();self.export_button.configure(state='normal');self.status.set('Preview complete · no filesystem changes. Review warnings before any manual rename.')
                elif kind=='cancelled':self.summary.set('Cancelled');self.status.set('Preview cancelled; no report produced.')
                else:self.status.set('Could not generate preview.');self.set_info(data)
        except queue.Empty:pass
        if self.closing and not (self.worker and self.worker.is_alive()):self.root.destroy();return
        self.root.after(85,self.poll)
    def set_info(self,text):self.info.configure(state='normal');self.info.delete('1.0','end');self.info.insert('1.0',text);self.info.configure(state='disabled')
    def reset_page(self,_event=None):self.page=0;self.refresh()
    def filtered(self):
        if not self.report:return []
        state=self.filter.get().lower();return [r for r in self.report['rows'] if state=='all files' or (state=='changed' and r['changed']) or r['status']==state]
    def refresh(self):
        rows=self.filtered();pages=(len(rows)+PAGE-1)//PAGE;self.page=min(self.page,max(pages-1,0));self.page_text.set(f'{self.page+1 if pages else 0} / {pages} · {len(rows):,} rows');self.tree.delete(*self.tree.get_children());self.visible={}
        for i,row in enumerate(rows[self.page*PAGE:(self.page+1)*PAGE]):
            key=str(i);self.visible[key]=row;self.tree.insert('','end',iid=key,values=(core.printable(row['original']),core.printable(row['proposed']),row['status'].upper()),tags=(row['status'],))
        if self.report:
            counts=self.report['counts'];changed=sum(r['changed'] for r in self.report['rows']);self.summary.set(f'{changed:,} proposed changes · {counts.get("blocked",0):,} blocked · {counts.get("warning",0):,} warnings')
            global_issues=self.report['global_issues'];self.set_info('\n'.join(f'{x["severity"].upper()}: {core.printable(x["message"])}' for x in global_issues) or 'Select a row for details. Nothing has been renamed; all results depend on the directory snapshot at scan time.')
        else:self.summary.set('No preview yet');self.set_info('Preparing preview…')
    def move_page(self,d):self.page=max(0,self.page+d);self.refresh()
    def show_details(self,_event=None):
        sel=self.tree.selection()
        if sel and sel[0] in self.visible:
            row=self.visible[sel[0]];text=core.printable(row['original'])+' → '+core.printable(row['proposed'])+'\n'+ ('\n'.join(f'{x["severity"].upper()}: {core.printable(x["message"])}' for x in row['issues']) or 'No listed conflict. Re-check the folder before manually renaming.')
            self.set_info(text)
    def export(self):
        if not self.report:return
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.json',initialfile='rename-plan.json',filetypes=[('JSON plan','*.json')]);
        if path:
            try:core.write_report(self.report_root,Path(path),self.report);self.status.set('Plan saved. Review relative filenames before sharing; it is not an executable script.')
            except (ValueError,OSError) as err:messagebox.showerror('Could not export',str(err),parent=self.root)
    def stop(self):
        if self.cancel:self.cancel.set();self.cancel_button.configure(state='disabled');self.status.set('Cancelling preview…')
    def close(self):
        if self.worker and self.worker.is_alive():self.closing=True;self.stop()
        else:self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()

if __name__=='__main__':main()
