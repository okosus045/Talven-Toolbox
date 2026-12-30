#!/usr/bin/env python3
"""JsonWorkbench native local JSON navigator and formatter."""
from pathlib import Path
import json
import queue
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,ttk

import jsonworkbench as core

BG='#101a25'; PANEL='#1c2936'; BORDER='#354958'; TEXT='#eaf2f8'; MUTED='#a2b3c5'; ACCENT='#60d8bc'; WARN='#f8cb86'; BAD='#ff8d97'; BATCH=300; PREVIEW_LIMIT=100_000
FONT=('Segoe UI',10)


class App:
    def __init__(self,root):
        self.root=root;root.title('JsonWorkbench');root.geometry('1150x740');root.minsize(910,650);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.filename=tk.StringVar(value='No JSON file selected');self.schema_name=tk.StringVar(value='No schema selected');self.summary=tk.StringVar(value='No document parsed');self.status=tk.StringVar(value='Select a local JSON file.');self.detail=tk.StringVar(value='Select a node to inspect its location.');self.style=tk.StringVar(value='pretty');self.indent=tk.StringVar(value='2');self.schema_status=tk.StringVar(value='Schema not checked')
        self.source=None;self.doc=None;self.schema_report=None;self.events=queue.Queue();self.worker=None;self.cancel=None;self.closing=False;self.nodes={};self.loaded={};self.more={};self.counter=0
        self.theme();self.layout();root.after(90,self.poll)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=FONT,background=BG,foreground=TEXT,bordercolor=BORDER)
        s.configure('TFrame',background=BG);s.configure('Panel.TFrame',background=PANEL);s.configure('TLabel',background=BG,foreground=TEXT);s.configure('Title.TLabel',font=('Segoe UI',26,'bold'));s.configure('Sub.TLabel',foreground=MUTED);s.configure('Accent.TLabel',foreground=ACCENT,font=('Segoe UI',10,'bold'))
        s.configure('Card.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',13,'bold'));s.configure('Panel.TLabel',background=PANEL,foreground=TEXT);s.configure('Muted.TLabel',background=PANEL,foreground=MUTED,font=('Segoe UI',9));s.configure('Summary.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',12,'bold'))
        s.configure('TCombobox',fieldbackground=BG,background=BORDER,foreground=TEXT,arrowcolor=TEXT,padding=3);s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',TEXT)])
        s.configure('TButton',background=BORDER,foreground=TEXT,borderwidth=0,padding=(11,4));s.map('TButton',background=[('active','#486171'),('disabled',PANEL)],foreground=[('disabled',MUTED)])
        s.configure('Primary.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'));s.map('Primary.TButton',background=[('active','#8becd6'),('disabled',BORDER)],foreground=[('disabled',MUTED)])
        s.configure('Treeview',background=BG,fieldbackground=BG,foreground=TEXT,borderwidth=0,rowheight=26);s.configure('Treeview.Heading',background=BORDER,foreground=TEXT,font=('Segoe UI',9,'bold'),padding=6);s.map('Treeview',background=[('selected','#365f63')],foreground=[('selected',TEXT)])
        s.configure('TNotebook',background=PANEL,borderwidth=0);s.configure('TNotebook.Tab',background=PANEL,foreground=MUTED,padding=(12,4));s.map('TNotebook.Tab',background=[('selected',BORDER)],foreground=[('selected',TEXT)])
        s.configure('Horizontal.TProgressbar',troughcolor=BORDER,background=ACCENT,bordercolor=BORDER)

    def layout(self):
        main=ttk.Frame(self.root,padding=(18,10));main.pack(fill='both',expand=True);main.columnconfigure(0,weight=2);main.columnconfigure(1,weight=4);main.rowconfigure(2,weight=1)
        head=ttk.Frame(main);head.grid(row=0,column=0,columnspan=2,sticky='ew');ttk.Label(head,text='JsonWorkbench',style='Title.TLabel').pack(side='left');ttk.Label(head,text='LOCAL JSON TOOLKIT   /   '+core.VERSION,style='Accent.TLabel').pack(side='right')
        ttk.Label(main,text='Parse, locate duplicate keys, navigate structure and format JSON without an upload.',style='Sub.TLabel').grid(row=1,column=0,columnspan=2,sticky='w',pady=(4,8))
        left=ttk.Frame(main,style='Panel.TFrame',padding=10);left.grid(row=2,column=0,sticky='nsew',padx=(0,7));left.columnconfigure(0,weight=1);left.columnconfigure(1,weight=1)
        ttk.Label(left,text='01   Local document',style='Card.TLabel').grid(row=0,column=0,columnspan=2,sticky='w')
        self.choose=ttk.Button(left,text='Choose JSON file…',style='Primary.TButton',command=self.browse);self.choose.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(6,3));ttk.Label(left,textvariable=self.filename,style='Muted.TLabel',wraplength=275).grid(row=2,column=0,columnspan=2,sticky='w')
        self.reload=ttk.Button(left,text='Re-parse selected file',command=self.start_parse,state='disabled');self.reload.grid(row=3,column=0,columnspan=2,sticky='ew',pady=(7,0))
        self.cancel_button=ttk.Button(left,text='Cancel operation',command=self.stop,state='disabled');self.cancel_button.grid(row=4,column=0,columnspan=2,sticky='ew',pady=(6,0))
        ttk.Separator(left,orient='horizontal').grid(row=5,column=0,columnspan=2,sticky='ew',pady=7)
        ttk.Label(left,text='02   Optional local schema',style='Card.TLabel').grid(row=6,column=0,columnspan=2,sticky='w')
        self.schema_button=ttk.Button(left,text='Validate against schema…',command=self.choose_schema,state='disabled');self.schema_button.grid(row=7,column=0,columnspan=2,sticky='ew',pady=(9,5));ttk.Label(left,textvariable=self.schema_name,style='Muted.TLabel',wraplength=275).grid(row=8,column=0,columnspan=2,sticky='w');ttk.Label(left,textvariable=self.schema_status,style='Summary.TLabel',wraplength=275).grid(row=9,column=0,columnspan=2,sticky='w',pady=(5,0))
        ttk.Label(left,text='Only local # fragment references. No external $ref lookup, even for file URLs. Optional jsonschema dependency.',style='Muted.TLabel',wraplength=275).grid(row=10,column=0,columnspan=2,sticky='w',pady=(7,0))
        ttk.Separator(left,orient='horizontal').grid(row=11,column=0,columnspan=2,sticky='ew',pady=7)
        ttk.Label(left,text='03   Format / export',style='Card.TLabel').grid(row=12,column=0,columnspan=2,sticky='w')
        ttk.Label(left,text='Style',style='Muted.TLabel').grid(row=13,column=0,sticky='w',pady=(8,3));ttk.Label(left,text='Indent',style='Muted.TLabel').grid(row=13,column=1,sticky='w',padx=(4,0),pady=(8,3))
        ttk.Combobox(left,textvariable=self.style,values=('pretty','compact'),state='readonly',width=10).grid(row=14,column=0,sticky='ew',padx=(0,4));ttk.Combobox(left,textvariable=self.indent,values=('2','4'),state='readonly',width=9).grid(row=14,column=1,sticky='ew',padx=(4,0))
        self.preview_button=ttk.Button(left,text='Reveal formatted preview…',command=self.format_preview,state='disabled');self.preview_button.grid(row=15,column=0,columnspan=2,sticky='ew',pady=(9,0))
        self.export_button=ttk.Button(left,text='Save new JSON file…',style='Primary.TButton',command=self.export,state='disabled');self.export_button.grid(row=16,column=0,columnspan=2,sticky='ew',pady=(6,0))
        self.report_button=ttk.Button(left,text='Save redacted diagnostic…',command=self.save_report,state='disabled');self.report_button.grid(row=17,column=0,columnspan=2,sticky='ew',pady=(6,0))
        ttk.Label(left,text='Original stays unchanged. Duplicate keys block formatting so no values are silently discarded.',style='Muted.TLabel',wraplength=280).grid(row=18,column=0,columnspan=2,sticky='w',pady=(5,0))

        right=ttk.Frame(main,style='Panel.TFrame',padding=10);right.grid(row=2,column=1,sticky='nsew',padx=(7,0));right.columnconfigure(0,weight=1);right.rowconfigure(3,weight=1)
        ttk.Label(right,text='04   Document workbench',style='Card.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(right,textvariable=self.summary,style='Summary.TLabel',wraplength=550).grid(row=1,column=0,sticky='w',pady=(8,5));self.progress=ttk.Progressbar(right,mode='indeterminate');self.progress.grid(row=2,column=0,sticky='ew',pady=(3,9))
        book=ttk.Notebook(right);book.grid(row=3,column=0,sticky='nsew');self.book=book
        nav=ttk.Frame(book,padding=6);issues=ttk.Frame(book,padding=6);formatted=ttk.Frame(book,padding=6);book.add(nav,text='Tree navigation');book.add(issues,text='Diagnostics');book.add(formatted,text='Formatted preview')
        nav.columnconfigure(0,weight=1);nav.rowconfigure(0,weight=1)
        frame=ttk.Frame(nav);frame.grid(row=0,column=0,columnspan=2,sticky='nsew');frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        self.tree=ttk.Treeview(frame,columns=('type','position'),show='tree headings',selectmode='browse',height=6);self.tree.heading('#0',text='KEY / INDEX');self.tree.heading('type',text='TYPE');self.tree.heading('position',text='LINE:COL');self.tree.column('#0',width=280,minwidth=100);self.tree.column('type',width=105,minwidth=60);self.tree.column('position',width=90,minwidth=65)
        vs=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);hs=ttk.Scrollbar(frame,orient='horizontal',command=self.tree.xview);self.tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set);self.tree.grid(row=0,column=0,sticky='nsew');vs.grid(row=0,column=1,sticky='ns');hs.grid(row=1,column=0,sticky='ew');self.tree.bind('<<TreeviewOpen>>',self.on_open);self.tree.bind('<<TreeviewSelect>>',self.select_node);self.tree.bind('<Double-1>',self.double_click)
        ttk.Label(nav,textvariable=self.detail,style='Sub.TLabel',wraplength=550).grid(row=1,column=0,columnspan=2,sticky='w',pady=(8,4));self.node_value=self.text_box(nav,row=2,height=4,colspan=2);self.set_text(self.node_value,'Values are hidden until explicitly revealed.')
        self.reveal_button=ttk.Button(nav,text='Reveal selected value…',command=self.reveal_node,state='disabled');self.reveal_button.grid(row=3,column=0,sticky='w',pady=(6,0));self.more_button=ttk.Button(nav,text='Load next children',command=self.load_more,state='disabled');self.more_button.grid(row=3,column=1,sticky='e',pady=(6,0))
        issues.columnconfigure(0,weight=1);issues.rowconfigure(1,weight=1);ttk.Label(issues,text='Redacted messages: no property names, values or source fragments.',style='Sub.TLabel').grid(row=0,column=0,sticky='w',pady=(0,6))
        issue_frame=ttk.Frame(issues);issue_frame.grid(row=1,column=0,sticky='nsew');issue_frame.columnconfigure(0,weight=1);issue_frame.rowconfigure(0,weight=1);self.issues=ttk.Treeview(issue_frame,columns=('code','where','message'),show='headings',height=6)
        for col,title,w in [('code','ISSUE',140),('where','LINE:COL',80),('message','DETAIL',300)]:self.issues.heading(col,text=title);self.issues.column(col,width=w,minwidth=60)
        self.issues.tag_configure('issue',foreground=WARN);scroll=ttk.Scrollbar(issue_frame,orient='vertical',command=self.issues.yview);self.issues.configure(yscrollcommand=scroll.set);self.issues.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns');self.issues.bind('<<TreeviewSelect>>',self.select_issue);self.issue_detail=self.text_box(issues,row=2,height=4);self.set_text(self.issue_detail,'Choose a diagnostic for location details.')
        formatted.columnconfigure(0,weight=1);formatted.rowconfigure(0,weight=1);self.formatted=self.text_box(formatted,row=0,height=12);self.set_text(self.formatted,'Formatted JSON may contain private values. Reveal only after explicit confirmation; default report stays redacted.')
        ttk.Label(main,textvariable=self.status,style='Accent.TLabel',wraplength=850).grid(row=3,column=0,columnspan=2,sticky='w',pady=(6,0))

    def text_box(self,parent,row,height,colspan=1):
        frame=ttk.Frame(parent);frame.grid(row=row,column=0,columnspan=colspan,sticky='nsew',pady=(3,0));frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        text=tk.Text(frame,bg=BG,fg=TEXT,relief='flat',wrap='word',padx=9,pady=8,font=('Consolas',10),width=45,height=height,state='disabled');scroll=ttk.Scrollbar(frame,orient='vertical',command=text.yview);text.configure(yscrollcommand=scroll.set);text.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns');return text
    @staticmethod
    def set_text(widget,text):widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def browse(self):
        if self.worker and self.worker.is_alive():return
        path=filedialog.askopenfilename(parent=self.root,title='Select local JSON',filetypes=[('JSON','*.json'),('All files','*')]);
        if path:self.source=Path(path);self.filename.set(self.source.name);self.start_parse()
    def clear(self):
        self.doc=None;self.schema_report=None;self.nodes={};self.loaded={};self.more={};self.counter=0;self.tree.delete(*self.tree.get_children());self.issues.delete(*self.issues.get_children());self.summary.set('No document parsed');self.schema_name.set('No schema selected');self.schema_status.set('Schema not checked');self.detail.set('Select a node to inspect its location.');self.set_text(self.node_value,'Values hidden.');self.set_text(self.formatted,'No formatted preview.');self.set_text(self.issue_detail,'No diagnostics yet.')
        for b in (self.schema_button,self.preview_button,self.export_button,self.report_button,self.reveal_button,self.more_button):b.configure(state='disabled')
    def busy(self,worker):
        self.cancel=threading.Event();self.progress.start(14)
        for b in (self.choose,self.reload,self.schema_button,self.preview_button,self.export_button,self.report_button):b.configure(state='disabled')
        self.cancel_button.configure(state='normal');self.worker=threading.Thread(target=worker,daemon=False);self.worker.start()
    def start_parse(self):
        if self.source is None or self.worker and self.worker.is_alive():return
        source=self.source;self.clear();self.status.set('Parsing local JSON…')
        def work():
            try:self.events.put(('parse',core.parse_file(source,self.cancel)))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.WorkbenchError,OSError,ValueError) as exc:self.events.put(('error',str(exc)))
        self.busy(work)
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait();self.progress.stop();self.cancel_button.configure(state='disabled');self.choose.configure(state='normal');self.reload.configure(state='normal' if self.source else 'disabled')
                if kind=='parse':self.doc=data;self.render();self.status.set('Parse finished. Diagnostics are redacted.')
                elif kind=='schema':self.schema_report=data;self.schema_status.set('Schema: '+data['status']);self.render_issues();self.book.select(1);self.status.set('Local schema check finished; no external references fetched.')
                elif kind=='preview':self.set_text(self.formatted,data[:PREVIEW_LIMIT]+('\n[Display truncated — export can save complete formatted JSON]' if len(data)>PREVIEW_LIMIT else ''));self.book.select(2);self.status.set('Private formatted preview revealed locally.')
                elif kind=='export':self.status.set('New formatted JSON saved. Original unchanged.')
                elif kind=='cancelled':self.status.set('Operation cancelled.')
                else:self.status.set('Operation failed.');messagebox.showerror('JsonWorkbench',data,parent=self.root)
                if self.doc:
                    self.report_button.configure(state='normal')
                    if self.doc.report['valid']:
                        for b in (self.schema_button,self.preview_button,self.export_button):b.configure(state='normal')
        except queue.Empty:pass
        if self.closing and not (self.worker and self.worker.is_alive()):self.root.destroy();return
        self.root.after(90,self.poll)
    def new_id(self):self.counter+=1;return f'n{self.counter}'
    def add_node(self,parent,label,node):
        key=self.new_id();loc=self.doc.location(node.offset);self.tree.insert(parent,'end',iid=key,text=core.printable(label[:100]),values=(node.kind,f"{loc['line']}:{loc['column']}"));self.nodes[key]=node
        if node.kind in ('array','object') and node.value:self.tree.insert(key,'end',iid=self.new_id(),text='Expand to load children…')
        return key
    def render(self):
        r=self.doc.report;self.summary.set(f"{'Valid' if r['valid'] else 'Invalid / incomplete'} · {r['node_count']:,} nodes · {r['duplicate_keys']:,} duplicate keys · depth {r['maximum_depth']}")
        if self.doc.root:
            root=self.add_node('','$',self.doc.root);self.load_children(root);self.tree.item(root,open=True);self.tree.selection_set(root);self.select_node();self.book.select(0)
        else:self.book.select(1)
        self.render_issues()
    def load_children(self,key):
        node=self.nodes.get(key)
        if node is None or node.kind not in ('object','array'):return
        start=self.loaded.get(key,0)
        if start==0:
            for item in self.tree.get_children(key):self.tree.delete(item)
        else:
            for item in list(self.tree.get_children(key)):
                if item in self.more:self.more.pop(item,None);self.tree.delete(item)
        end=min(start+BATCH,len(node.value))
        for i in range(start,end):
            if node.kind=='object':member=node.value[i];label=json.dumps(member.key[:100],ensure_ascii=True)+('…' if len(member.key)>100 else '');child=member.node
            else:label=f'[{i}]';child=node.value[i]
            self.add_node(key,label,child)
        self.loaded[key]=end
        if end<len(node.value):marker=self.new_id();self.more[marker]=key;self.tree.insert(key,'end',iid=marker,text=f'Load next {min(BATCH,len(node.value)-end)} children…',values=('', ''))
    def on_open(self,_event=None):
        key=self.tree.focus()
        if key in self.nodes and key not in self.loaded:self.load_children(key)
    def double_click(self,_event=None):
        key=self.tree.focus()
        if key in self.more:self.load_children(self.more[key])
    def load_more(self):
        sel=self.tree.selection()
        if not sel:return
        key=self.more.get(sel[0],sel[0]);self.load_children(key);self.tree.item(key,open=True)
    def select_node(self,_event=None):
        sel=self.tree.selection()
        if not sel:return
        key=sel[0];node=self.nodes.get(key);self.reveal_button.configure(state='disabled');self.more_button.configure(state='disabled')
        if key in self.more:self.more_button.configure(state='normal');return
        if node is None:return
        loc=self.doc.location(node.offset);self.detail.set(f"{node.kind} · line {loc['line']}, column {loc['column']}")
        if node.kind in ('object','array'):
            self.set_text(self.node_value,f'{len(node.value):,} child values. Expand or load next children.');
            if self.loaded.get(key,0)<len(node.value):self.more_button.configure(state='normal')
        else:self.set_text(self.node_value,'[Scalar value hidden]');self.reveal_button.configure(state='normal')
    def reveal_node(self):
        sel=self.tree.selection()
        if not sel or sel[0] not in self.nodes:return
        node=self.nodes[sel[0]]
        if node.kind in ('object','array'):return
        if messagebox.askyesno('Reveal private value?','Show this scalar value on screen? It may contain personal data. No report will include it.',parent=self.root):
            value=node.value if node.kind=='number' else json.dumps(node.value,ensure_ascii=True);self.set_text(self.node_value,value[:3000]+('… [display truncated]' if len(value)>3000 else ''))
    def render_issues(self):
        self.issues.delete(*self.issues.get_children());self.issue_map={};items=list(self.doc.report['issues'])
        if self.schema_report:items+=self.schema_report['issues']
        for i,issue in enumerate(items):
            key=str(i);self.issue_map[key]=issue;self.issues.insert('','end',iid=key,values=(issue['code'],f"{issue.get('line','?')}:{issue.get('column','?')}",issue['message']),tags=('issue',))
        self.set_text(self.issue_detail,'Select an issue to see redacted location details.' if items else 'No listed syntax/duplicate/schema issues.')
    def select_issue(self,_event=None):
        sel=self.issues.selection()
        if sel and sel[0] in self.issue_map:self.set_text(self.issue_detail,json.dumps(self.issue_map[sel[0]],ensure_ascii=True,indent=2))
    def choose_schema(self):
        if not self.doc or not self.doc.report['valid'] or self.worker and self.worker.is_alive():return
        path=filedialog.askopenfilename(parent=self.root,title='Select local JSON schema',filetypes=[('JSON','*.json'),('All files','*')]);
        if not path:return
        self.schema_name.set(Path(path).name);self.schema_status.set('Checking locally…');source=self.source;signature=self.doc.source_signature;self.status.set('Checking schema with external references disabled…')
        def work():
            try:
                if core.source_signature(source)!=signature:raise core.WorkbenchError('Instance changed; re-parse first.')
                r=core.run_schema(source,Path(path),self.cancel)
                if core.source_signature(source)!=signature:raise core.WorkbenchError('Instance changed; re-parse first.')
                self.events.put(('schema',r))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.WorkbenchError,OSError,ValueError) as exc:self.events.put(('error',str(exc)))
        self.busy(work)
    def format_preview(self):
        if not self.doc or not self.doc.report['valid'] or self.worker and self.worker.is_alive():return
        if not messagebox.askyesno('Reveal formatted data?','Formatted JSON contains actual source values. Display them locally? Default diagnostics remain redacted.',parent=self.root):return
        self.start_format(None)
    def export(self):
        if not self.doc or not self.doc.report['valid'] or self.worker and self.worker.is_alive():return
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.json',initialfile=self.source.stem+'-formatted.json',filetypes=[('JSON','*.json')]);
        if path:self.start_format(Path(path))
    def start_format(self,dest):
        doc=self.doc;source=self.source;style=self.style.get();indent=int(self.indent.get());self.status.set('Formatting from parsed values locally…')
        def work():
            try:
                if core.source_signature(source)!=doc.source_signature:raise core.WorkbenchError('Source changed; re-parse first.')
                text=core.format_document(doc,style,indent,self.cancel)
                if dest:
                    core.check_cancel(self.cancel);core.save_formatted(source,dest,text);self.events.put(('export',None))
                else:self.events.put(('preview',text))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.WorkbenchError,OSError,ValueError) as exc:self.events.put(('error',str(exc)))
        self.busy(work)
    def save_report(self):
        if not self.doc:return
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.json',initialfile='jsonworkbench-diagnostic.json',filetypes=[('JSON','*.json')]);
        if path:
            try:
                report=dict(self.doc.report)
                if self.schema_report is not None:report['schema']=self.schema_report
                with Path(path).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=True,indent=2);f.write('\n')
                self.status.set('Redacted diagnostic saved to a new file.')
            except OSError as exc:messagebox.showerror('Could not save report',str(exc),parent=self.root)
    def stop(self):
        if self.cancel:self.cancel.set();self.cancel_button.configure(state='disabled');self.status.set('Cancelling local operation…')
    def close(self):
        if self.worker and self.worker.is_alive():self.closing=True;self.stop()
        else:self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()

if __name__=='__main__':main()
