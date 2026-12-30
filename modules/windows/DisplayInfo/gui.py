#!/usr/bin/env python3
"""DisplayInfo native read-only monitor and EDID report interface."""
from pathlib import Path
import json
import queue
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,ttk

import displayinfo as core

BG='#101a25'; PANEL='#1c2936'; BORDER='#354958'; TEXT='#eaf2f8'; MUTED='#a2b3c5'; ACCENT='#60d8bc'; WARN='#f8cb86'; BAD='#ff8d97'
FONT=('Segoe UI',10)


def mode_text(mode):
    if not mode:return 'Unknown'
    hz=mode.get('refresh_hz');return f"{mode['width']} × {mode['height']}  /  {hz:g} Hz" if hz is not None else f"{mode['width']} × {mode['height']}  /  unknown Hz"


class App:
    def __init__(self,root):
        self.root=root;root.title('DisplayInfo');root.geometry('1110x720');root.minsize(890,650);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.status=tk.StringVar(value='Refresh to read the current display session.');self.live_summary=tk.StringVar(value='No session report');self.edid_summary=tk.StringVar(value='No selected EDID');self.current=tk.StringVar(value='Unknown');self.scaling=tk.StringVar(value='Unknown');self.modes_count=tk.StringVar(value='—');self.edid_file=tk.StringVar(value='No EDID file selected')
        self.events=queue.Queue();self.worker=None;self.cancel=None;self.closing=False;self.live=None;self.edid=None;self.displays=[]
        self.theme();self.layout();root.after(85,self.poll)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=FONT,background=BG,foreground=TEXT,bordercolor=BORDER)
        s.configure('TFrame',background=BG);s.configure('Panel.TFrame',background=PANEL);s.configure('TLabel',background=BG,foreground=TEXT);s.configure('Title.TLabel',font=('Segoe UI',26,'bold'));s.configure('Sub.TLabel',foreground=MUTED);s.configure('Accent.TLabel',foreground=ACCENT,font=('Segoe UI',10,'bold'))
        s.configure('Card.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',13,'bold'));s.configure('Panel.TLabel',background=PANEL,foreground=TEXT);s.configure('Muted.TLabel',background=PANEL,foreground=MUTED,font=('Segoe UI',9));s.configure('Hero.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',16,'bold'));s.configure('Summary.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',12,'bold'))
        s.configure('TButton',background=BORDER,foreground=TEXT,borderwidth=0,padding=(11,8));s.map('TButton',background=[('active','#486171'),('disabled',PANEL)],foreground=[('disabled',MUTED)])
        s.configure('Primary.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'));s.map('Primary.TButton',background=[('active','#8becd6'),('disabled',BORDER)],foreground=[('disabled',MUTED)])
        s.configure('Treeview',background=BG,fieldbackground=BG,foreground=TEXT,borderwidth=0,rowheight=29);s.configure('Treeview.Heading',background=BORDER,foreground=TEXT,font=('Segoe UI',9,'bold'),padding=6);s.map('Treeview',background=[('selected','#365f63')],foreground=[('selected',TEXT)])
        s.configure('TNotebook',background=BG,borderwidth=0);s.configure('TNotebook.Tab',background=PANEL,foreground=MUTED,padding=(14,8));s.map('TNotebook.Tab',background=[('selected',BORDER)],foreground=[('selected',TEXT)])
        s.configure('Horizontal.TProgressbar',troughcolor=BORDER,background=ACCENT,bordercolor=BORDER)

    def layout(self):
        main=ttk.Frame(self.root,padding=(22,18));main.pack(fill='both',expand=True)
        head=ttk.Frame(main);head.pack(fill='x');ttk.Label(head,text='DisplayInfo',style='Title.TLabel').pack(side='left');ttk.Label(head,text='READ-ONLY DISPLAY REPORT   /   '+core.VERSION,style='Accent.TLabel').pack(side='right')
        ttk.Label(main,text='Configured modes and advertised timings, without changing settings or testing the panel.',style='Sub.TLabel').pack(anchor='w',pady=(4,16))
        book=ttk.Notebook(main);book.pack(fill='both',expand=True);self.book=book
        live=ttk.Frame(book,padding=10);edid=ttk.Frame(book,padding=10);book.add(live,text='Live displays');book.add(edid,text='Selected EDID')
        live.columnconfigure(0,weight=2);live.columnconfigure(1,weight=3);live.rowconfigure(0,weight=1)
        left=ttk.Frame(live,style='Panel.TFrame',padding=14);left.grid(row=0,column=0,sticky='nsew',padx=(0,7));left.columnconfigure(0,weight=1);left.rowconfigure(3,weight=1)
        ttk.Label(left,text='01   Display sources',style='Card.TLabel').grid(row=0,column=0,sticky='w');self.refresh_button=ttk.Button(left,text='Refresh read-only report',style='Primary.TButton',command=lambda:self.start('live'));self.refresh_button.grid(row=1,column=0,sticky='ew',pady=(10,7));ttk.Label(left,textvariable=self.live_summary,style='Muted.TLabel',wraplength=310).grid(row=2,column=0,sticky='w',pady=(2,8))
        self.display_tree=ttk.Treeview(left,columns=('name','source','state'),show='headings',selectmode='browse',height=8)
        for name,title,width in [('name','DISPLAY',125),('source','SOURCE',92),('state','STATUS',85)]:self.display_tree.heading(name,text=title);self.display_tree.column(name,width=width,minwidth=55)
        self.display_tree.grid(row=3,column=0,sticky='nsew');self.display_tree.bind('<<TreeviewSelect>>',self.select_display)
        self.live_export=ttk.Button(left,text='Export report JSON…',command=lambda:self.save('live'),state='disabled');self.live_export.grid(row=4,column=0,sticky='ew',pady=(10,0))
        ttk.Label(left,text='Session outputs and kernel connectors are separate evidence. Device serials and identifying raw records are omitted.',style='Muted.TLabel',wraplength=300).grid(row=5,column=0,sticky='w',pady=(10,0))
        right=ttk.Frame(live,style='Panel.TFrame',padding=14);right.grid(row=0,column=1,sticky='nsew',padx=(7,0));right.columnconfigure(0,weight=1);right.rowconfigure(4,weight=1)
        ttk.Label(right,text='02   Selected display',style='Card.TLabel').grid(row=0,column=0,sticky='w')
        metrics=ttk.Frame(right,style='Panel.TFrame');metrics.grid(row=1,column=0,sticky='ew',pady=(12,7));metrics.columnconfigure(0,weight=2);metrics.columnconfigure(1,weight=1)
        ttk.Label(metrics,text='CURRENT MODE (REPORTED)',style='Muted.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(metrics,text='OS SCALE',style='Muted.TLabel').grid(row=0,column=1,sticky='w');ttk.Label(metrics,textvariable=self.current,style='Hero.TLabel').grid(row=1,column=0,sticky='w');ttk.Label(metrics,textvariable=self.scaling,style='Hero.TLabel').grid(row=1,column=1,sticky='w')
        ttk.Label(right,text='ADVERTISED / DRIVER MODES · not measured',style='Muted.TLabel').grid(row=2,column=0,sticky='w',pady=(7,3));ttk.Label(right,textvariable=self.modes_count,style='Muted.TLabel').grid(row=3,column=0,sticky='w')
        self.modes=self.tree_box(right,[('res','RESOLUTION',145),('hz','REFRESH',100),('kind','FLAGS',140)],row=4)
        self.live_notes=self.text_box(right,row=5,height=6);self.set_text(self.live_notes,'No live report yet. Unknown is not zero or unsupported. Refresh values are not measured panel performance.')
        edid.columnconfigure(0,weight=2);edid.columnconfigure(1,weight=3);edid.rowconfigure(0,weight=1)
        el=ttk.Frame(edid,style='Panel.TFrame',padding=14);el.grid(row=0,column=0,sticky='nsew',padx=(0,7));el.columnconfigure(0,weight=1);el.rowconfigure(4,weight=1)
        ttk.Label(el,text='03   Select EDID binary',style='Card.TLabel').grid(row=0,column=0,sticky='w');self.edid_button=ttk.Button(el,text='Choose EDID file…',style='Primary.TButton',command=self.browse_edid);self.edid_button.grid(row=1,column=0,sticky='ew',pady=(10,6));ttk.Label(el,textvariable=self.edid_file,style='Muted.TLabel',wraplength=305).grid(row=2,column=0,sticky='w');ttk.Label(el,textvariable=self.edid_summary,style='Summary.TLabel',wraplength=305).grid(row=3,column=0,sticky='w',pady=(10,7))
        self.edid_info=self.text_box(el,row=4,height=13);self.set_text(self.edid_info,'Select a local EDID binary. Raw descriptors, serial fields and raw bytes are not shown or exported.')
        self.edid_export=ttk.Button(el,text='Export EDID report JSON…',command=lambda:self.save('edid'),state='disabled');self.edid_export.grid(row=5,column=0,sticky='ew',pady=(10,0))
        er=ttk.Frame(edid,style='Panel.TFrame',padding=14);er.grid(row=0,column=1,sticky='nsew',padx=(7,0));er.columnconfigure(0,weight=1);er.rowconfigure(2,weight=1)
        ttk.Label(er,text='04   Declared timing evidence',style='Card.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(er,text='EDID data is not active configuration or measured refresh.',style='Muted.TLabel').grid(row=1,column=0,sticky='w',pady=(8,5))
        self.timings=self.tree_box(er,[('res','ACTIVE PIXELS',125),('hz','NOMINAL HZ',108),('source','DESCRIPTOR',200)],row=2)
        self.edid_notes=self.text_box(er,row=3,height=8);self.set_text(self.edid_notes,'Partial parser: base standard/detailed timing and valid CTA detailed timing. HDR, VRR and other capabilities remain unknown.')
        footer=ttk.Frame(main);footer.pack(fill='x',pady=(11,0));self.progress=ttk.Progressbar(footer,mode='indeterminate',length=100);self.progress.pack(side='left',padx=(0,10));ttk.Label(footer,textvariable=self.status,style='Accent.TLabel',wraplength=740).pack(side='left');self.cancel_button=ttk.Button(footer,text='Cancel',state='disabled',command=self.stop);self.cancel_button.pack(side='right')

    def tree_box(self,parent,cols,row):
        frame=ttk.Frame(parent,style='Panel.TFrame');frame.grid(row=row,column=0,sticky='nsew',pady=4);frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1);tree=ttk.Treeview(frame,columns=[a for a,_,_ in cols],show='headings',height=8)
        for key,title,width in cols:tree.heading(key,text=title);tree.column(key,width=width,minwidth=55)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);tree.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns');return tree
    def text_box(self,parent,row,height):
        frame=ttk.Frame(parent,style='Panel.TFrame');frame.grid(row=row,column=0,sticky='nsew',pady=(8,0));frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        text=tk.Text(frame,bg=BG,fg=TEXT,relief='flat',wrap='word',padx=9,pady=8,font=FONT,height=height,state='disabled');scroll=ttk.Scrollbar(frame,orient='vertical',command=text.yview);text.configure(yscrollcommand=scroll.set);text.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns');return text
    @staticmethod
    def set_text(widget,text):widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def browse_edid(self):
        if self.worker and self.worker.is_alive():return
        path=filedialog.askopenfilename(parent=self.root,title='Select EDID binary',filetypes=[('EDID binary','*.bin *.edid *.dat'),('All files','*')]);
        if path:self.edid_file.set(Path(path).name);self.start('edid',Path(path))
    def start(self,operation,path=None):
        if self.worker and self.worker.is_alive():return
        self.cancel=threading.Event();self.progress.start(14);self.refresh_button.configure(state='disabled');self.edid_button.configure(state='disabled');self.cancel_button.configure(state='normal');self.status.set('Reading local information… no display settings changed.')
        def work():
            try:r=core.run_report(operation,path,self.cancel);self.events.put((operation,r))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (ValueError,OSError) as exc:self.events.put(('error',str(exc)))
        self.worker=threading.Thread(target=work,daemon=False);self.worker.start()
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait();self.progress.stop();self.refresh_button.configure(state='normal');self.edid_button.configure(state='normal');self.cancel_button.configure(state='disabled')
                if kind=='live':self.live=data;self.render_live();self.status.set('Read-only report finished. No settings changed.')
                elif kind=='edid':self.edid=data;self.render_edid();self.status.set('EDID inspection finished. No hardware query or settings changes.')
                elif kind=='cancelled':self.status.set('Report cancelled.')
                else:self.status.set('Report unavailable.');messagebox.showerror('DisplayInfo',data,parent=self.root)
        except queue.Empty:pass
        if self.closing and not (self.worker and self.worker.is_alive()):self.root.destroy();return
        self.root.after(85,self.poll)
    def render_live(self):
        r=self.live;self.displays=r['session_displays']+r['kernel_connectors'];self.live_summary.set(f"{len(r['session_displays'])} session outputs · {len(r['kernel_connectors'])} kernel connectors")
        self.display_tree.delete(*self.display_tree.get_children())
        for i,d in enumerate(self.displays):self.display_tree.insert('','end',iid=str(i),values=(d['label'],d['source'].replace('Windows User32/Shcore','Windows').replace('Linux DRM sysfs','DRM').replace('Xrandr session','Xrandr'),d['status']))
        self.live_export.configure(state='normal')
        if self.displays:self.display_tree.selection_set('0');self.select_display()
        else:self.current.set('Unknown');self.scaling.set('Unknown');self.modes_count.set('0 reported');self.modes.delete(*self.modes.get_children());self.set_text(self.live_notes,'\n'.join(r['notes']))
    def select_display(self,_event=None):
        sel=self.display_tree.selection()
        if not sel:return
        d=self.displays[int(sel[0])];self.current.set(mode_text(d['current_mode']));self.scaling.set(str(d['scale_percent'])+'%' if d['scale_percent'] is not None else 'Unknown');self.modes.delete(*self.modes.get_children());self.modes_count.set(f"{len(d['advertised_modes'])} modes reported")
        for m in d['advertised_modes']:
            flags=('interlaced ' if m.get('interlaced') else '')+('preferred' if m.get('preferred') else '')
            self.modes.insert('','end',values=(f"{m['width']} × {m['height']}",f"{m['refresh_hz']:g} Hz" if m['refresh_hz'] is not None else 'unknown',flags.strip() or '—'))
        lines=[f"Source: {d['source']}",f"Desktop geometry: {d['desktop_geometry'] or 'unknown'}",f"Physical size (reported mm): {d['physical_size_mm'] or 'unknown'}",f"Scaling evidence: {d['scale_evidence'] or 'unknown'}",'HDR/VRR, measured refresh, latency and brightness: unknown.','']+self.live['notes'];self.set_text(self.live_notes,'\n'.join(lines))
    def render_edid(self):
        r=self.edid;self.edid_summary.set(f"{'Checksum/header validation passed' if r['valid'] else 'Validation failed'} · {r['byte_count']} bytes");lines=[]
        if r['base']:
            lines.extend(f'{key}: {value if value is not None else "unknown"}' for key,value in r['base'].items())
        for block in r['block_checksums']:lines.append(f"Block {block['block']} checksum: {'valid' if block['checksum_valid'] else 'INVALID'}")
        for ext in r['extensions']:lines.append(f"Block {ext['block']}: {ext['kind']} (0x{ext['tag_hex']})")
        lines.extend('ERROR: '+x for x in r['errors']);self.set_text(self.edid_info,'\n'.join(lines) or 'No valid base information.');self.timings.delete(*self.timings.get_children())
        for mode in r['detailed_timings']+r['standard_timings']:
            self.timings.insert('','end',values=(f"{mode['width']} × {mode['height']}",str(mode['nominal_refresh_hz']) if mode['nominal_refresh_hz'] is not None else 'unknown',mode['source']))
        self.set_text(self.edid_notes,'\n'.join(r['notes'])+'\n'+r['privacy']);self.edid_export.configure(state='normal')
    def save(self,kind):
        report=self.live if kind=='live' else self.edid
        if not report:return
        path=filedialog.asksaveasfilename(parent=self.root,initialfile=f'displayinfo-{kind}.json',defaultextension='.json',filetypes=[('JSON report','*.json')]);
        if path:
            try:
                with Path(path).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=True,indent=2);f.write('\n')
                self.status.set('Report saved locally without raw EDID or serial fields.')
            except OSError as exc:messagebox.showerror('Could not save report',str(exc),parent=self.root)
    def stop(self):
        if self.cancel:self.cancel.set();self.cancel_button.configure(state='disabled');self.status.set('Cancelling read-only worker…')
    def close(self):
        if self.worker and self.worker.is_alive():self.closing=True;self.stop()
        else:self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()

if __name__=='__main__':main()
