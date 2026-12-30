"""Native Tk visual comparison desktop; all images remain local."""
from __future__ import annotations

from pathlib import Path
from queue import Queue,Empty
from threading import Thread,Event
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk,ImageDraw
from screendiff import load_image,compare,export_report,export_heatmap,Cancelled

BG='#10171e';PANEL='#1e2a35';EDGE='#334657';TEXT='#e5edf1';MUTED='#9aadb8';ACCENT='#71d9ce';AMBER='#ffc46e'
FONT=('Segoe UI',10)


class Desktop:
    def __init__(self,root,first=None,second=None):
        self.root=root;self.paths=[Path(x) if x else None for x in (first,second)]
        self.result=None;self.busy=False;self.stale=False;self.stop=Event();self.queue=Queue()
        self.mode=tk.StringVar(value='All');self.focus=tk.BooleanVar(value=True)
        self.threshold=tk.IntVar(value=0);self.resize=tk.BooleanVar(value=False);self.tile=tk.IntVar(value=32)
        self.status=tk.StringVar(value='Choose two files. No images are changed or uploaded.')
        self.photo_refs=[];self.refresh_id=None;self.build()

    def build(self):
        w=self.root;w.title('ScreenDiff — Local image comparison');w.geometry('1390x800');w.minsize(890,560);w.configure(bg=BG)
        style=ttk.Style(w);style.theme_use('clam')
        style.configure('.',background=BG,foreground=TEXT,font=FONT,borderwidth=0)
        style.configure('TFrame',background=BG);style.configure('TLabel',background=BG,foreground=TEXT)
        style.configure('Muted.TLabel',foreground=MUTED);style.configure('Accent.TLabel',foreground=ACCENT)
        style.configure('TButton',background=PANEL,foreground=TEXT,padding=(11,8),bordercolor=EDGE,borderwidth=1)
        style.map('TButton',background=[('active','#334653'),('disabled','#181f27')],foreground=[('disabled','#71838e')])
        style.configure('Primary.TButton',background='#23655e',foreground='#fff');style.map('Primary.TButton',background=[('active','#347e75'),('disabled','#181f27')])
        style.configure('TSpinbox',fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT,arrowcolor=MUTED,padding=5)
        style.configure('TCheckbutton',background=BG,foreground=TEXT,padding=4);style.map('TCheckbutton',background=[('active',BG)])
        style.configure('TCombobox',fieldbackground=PANEL,foreground=TEXT,arrowcolor=MUTED,padding=4)
        style.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',TEXT)])
        style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=29,borderwidth=0)
        style.configure('Treeview.Heading',background=BG,foreground=MUTED,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36545b')],foreground=[('selected',TEXT)])
        style.configure('TScrollbar',background=EDGE,troughcolor=BG,arrowcolor=MUTED)
        style.configure('Horizontal.TProgressbar',troughcolor=PANEL,background=ACCENT)
        outer=ttk.Frame(w,padding=(18,15));outer.pack(fill='both',expand=True)
        outer.columnconfigure(0,weight=1);outer.rowconfigure(4,weight=1)
        head=ttk.Frame(outer);head.grid(row=0,column=0,sticky='ew')
        ttk.Label(head,text='ScreenDiff',font=('Segoe UI',25,'bold')).pack(side='left')
        ttk.Label(head,text='LOCAL  /  READ ONLY',style='Accent.TLabel',font=('Segoe UI',10,'bold')).pack(side='right')
        ttk.Label(outer,text='See exactly which visible pixels changed between two images.',style='Muted.TLabel').grid(row=1,column=0,sticky='w',pady=(0,12))
        files=ttk.Frame(outer);files.grid(row=2,column=0,sticky='ew',pady=(0,8));files.columnconfigure(1,weight=1);files.columnconfigure(3,weight=1)
        self.open_buttons=[];self.names=[]
        for i,label in enumerate(('Reference A…','Compare B…')):
            btn=ttk.Button(files,text=label,command=lambda j=i:self.choose(j));btn.grid(row=0,column=i*2,sticky='w',padx=(0,6));self.open_buttons.append(btn)
            name=ttk.Label(files,text=str(self.paths[i].name) if self.paths[i] else 'No file selected',style='Muted.TLabel',wraplength=300);name.grid(row=0,column=i*2+1,sticky='w',padx=(0,12));self.names.append(name)
        options=ttk.Frame(outer);options.grid(row=3,column=0,sticky='ew',pady=(0,12))
        ttk.Label(options,text='Threshold (0–255):',style='Muted.TLabel').pack(side='left')
        self.th_entry=ttk.Spinbox(options,from_=0,to=255,textvariable=self.threshold,width=6);self.th_entry.pack(side='left',padx=(4,9))
        ttk.Label(options,text='Region tile:',style='Muted.TLabel').pack(side='left')
        self.tile_entry=ttk.Spinbox(options,from_=8,to=128,increment=8,textvariable=self.tile,width=5);self.tile_entry.pack(side='left',padx=(4,9))
        self.align_btn=ttk.Checkbutton(options,text='Resize B to A (approximate)',variable=self.resize);self.align_btn.pack(side='left')
        self.cancel_btn=ttk.Button(options,text='Cancel',command=self.cancel,state='disabled');self.cancel_btn.pack(side='right',padx=(6,0))
        self.run_btn=ttk.Button(options,text='Compare images',command=self.start,style='Primary.TButton');self.run_btn.pack(side='right',padx=(6,0))
        self.threshold.trace_add('write',self.settings_changed);self.tile.trace_add('write',self.settings_changed);self.resize.trace_add('write',self.settings_changed)
        body=ttk.Panedwindow(outer,orient='horizontal');body.grid(row=4,column=0,sticky='nsew')
        self.visual=ttk.Frame(body);side=ttk.Frame(body,padding=(14,0,0,0));body.add(self.visual,weight=3);body.add(side,weight=1)
        self.visual.columnconfigure(0,weight=1);self.visual.rowconfigure(1,weight=1)
        controls=ttk.Frame(self.visual);controls.grid(row=0,column=0,sticky='ew',pady=(0,7))
        self.caption=ttk.Label(controls,text='IMAGE PREVIEWS',style='Muted.TLabel',font=('Segoe UI',10,'bold'));self.caption.pack(side='left')
        ttk.Checkbutton(controls,text='Focus selected region',variable=self.focus,command=self.render).pack(side='right')
        selector=ttk.Combobox(controls,textvariable=self.mode,values=['All','Side by side','Heatmap'],state='readonly',width=14);selector.pack(side='right',padx=(4,10));selector.bind('<<ComboboxSelected>>',lambda _:self.render())
        self.panes=ttk.Frame(self.visual);self.panes.grid(row=1,column=0,sticky='nsew');self.panes.bind('<Configure>',self.resize_view)
        ttk.Label(self.visual,text='Red / orange marks changed pixels. The rest is dimmed from A. Focus crops the selected area; no files are altered.',style='Muted.TLabel',wraplength=750).grid(row=2,column=0,sticky='ew',pady=(10,0))
        side.columnconfigure(0,weight=1);side.rowconfigure(4,weight=1)
        ttk.Label(side,text='COMPARISON RESULT',style='Muted.TLabel',font=('Segoe UI',10,'bold')).grid(row=0,column=0,sticky='w')
        self.metric=ttk.Label(side,text='—',style='Accent.TLabel',font=('Segoe UI',21,'bold'));self.metric.grid(row=1,column=0,sticky='w',pady=(5,0))
        self.details=ttk.Label(side,text='No comparison yet',wraplength=300,justify='left');self.details.grid(row=2,column=0,sticky='ew',pady=(0,13))
        ttk.Label(side,text='CHANGED REGIONS',style='Muted.TLabel',font=('Segoe UI',10,'bold')).grid(row=3,column=0,sticky='w',pady=(0,5))
        treeframe=ttk.Frame(side);treeframe.grid(row=4,column=0,sticky='nsew');treeframe.rowconfigure(0,weight=1);treeframe.columnconfigure(0,weight=1)
        self.tree=ttk.Treeview(treeframe,columns=('pixels',),show='tree headings',selectmode='browse')
        self.tree.heading('#0',text='Region bounds');self.tree.heading('pixels',text='Pixels')
        self.tree.column('#0',width=200,minwidth=150);self.tree.column('pixels',width=85,minwidth=65)
        self.tree.grid(row=0,column=0,sticky='nsew');scroll=ttk.Scrollbar(treeframe,orient='vertical',command=self.tree.yview);scroll.grid(row=0,column=1,sticky='ns');self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind('<<TreeviewSelect>>',lambda _:self.render())
        self.report_btn=ttk.Button(side,text='Export JSON report…',command=lambda:self.export('json'),state='disabled');self.report_btn.grid(row=5,column=0,sticky='ew',pady=(8,4))
        self.heat_btn=ttk.Button(side,text='Export PNG heatmap…',command=lambda:self.export('png'),state='disabled');self.heat_btn.grid(row=6,column=0,sticky='ew',pady=(0,8))
        ttk.Label(side,text='Pixel evidence only. Resizing is approximate; this is not OCR, document authentication, or an assessment of meaning.',style='Muted.TLabel',wraplength=280,justify='left').grid(row=7,column=0,sticky='ew')
        footer=ttk.Frame(outer);footer.grid(row=5,column=0,sticky='ew',pady=(12,0));footer.columnconfigure(0,weight=1)
        ttk.Label(footer,textvariable=self.status,style='Muted.TLabel').grid(row=0,column=0,sticky='w');self.progress=ttk.Progressbar(footer,mode='indeterminate',length=130);self.progress.grid(row=0,column=1,sticky='e')
        w.protocol('WM_DELETE_WINDOW',lambda:(self.stop.set(),w.destroy()))
        w.bind('<Return>',lambda _:self.start())
        self.render()

    def choose(self,i):
        if self.busy:return
        filename=filedialog.askopenfilename(filetypes=[('Images','*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff'),('All files','*')])
        if filename:
            self.paths[i]=Path(filename);self.names[i].configure(text=self.paths[i].name)
            self.settings_changed();self.status.set('Files selected. Click Compare images.')

    def settings_changed(self,*_):
        if self.result is not None:
            self.stale=True;self.report_btn.configure(state='disabled');self.heat_btn.configure(state='disabled')
            if not self.busy:self.status.set('Inputs changed. Display shows the previous comparison; run Compare again.')

    def start(self):
        if self.busy:return
        if not all(self.paths):messagebox.showwarning('Choose images','Select both image files.');return
        try:
            threshold=self.threshold.get();tile=self.tile.get()
            if not 0<=threshold<=255 or not 8<=tile<=128:raise ValueError()
        except (tk.TclError,ValueError):messagebox.showwarning('Invalid settings','Use threshold 0–255 and tile 8–128.');return
        self.busy=True;self.stop.clear();self.run_btn.configure(state='disabled');self.cancel_btn.configure(state='normal');self.report_btn.configure(state='disabled');self.heat_btn.configure(state='disabled')
        for btn in [*self.open_buttons,self.th_entry,self.tile_entry,self.align_btn]:btn.configure(state='disabled')
        self.progress.start(16);self.status.set('Comparing locally…')
        paths=tuple(self.paths);align='resize-second' if self.resize.get() else 'strict'
        def worker():
            try:
                a=load_image(paths[0]);b=load_image(paths[1]);r=compare(a,b,threshold,align,tile,self.stop.is_set)
                self.queue.put(('done',r))
            except Cancelled:self.queue.put(('cancel',None))
            except Exception as err:self.queue.put(('error',str(err)))
        Thread(target=worker,daemon=True).start();self.root.after(70,self.poll)

    def cancel(self):
        self.stop.set();self.cancel_btn.configure(state='disabled');self.status.set('Stopping after current operation…')

    def poll(self):
        try:kind,data=self.queue.get_nowait()
        except Empty:self.root.after(70,self.poll);return
        self.busy=False;self.progress.stop();self.cancel_btn.configure(state='disabled');self.run_btn.configure(state='normal')
        for btn in [*self.open_buttons,self.th_entry,self.tile_entry,self.align_btn]:btn.configure(state='normal')
        if kind=='done':
            self.result=data;self.stale=False;self.populate();self.status.set('Comparison complete. Select a region to inspect. Originals unchanged.')
        elif kind=='cancel':self.status.set('Comparison cancelled. Previous result retained.')
        else:messagebox.showerror('Comparison failed',data);self.status.set('Comparison failed. Previous result retained.')
        if self.result is not None and not self.stale:self.report_btn.configure(state='normal');self.heat_btn.configure(state='normal')

    def populate(self):
        r=self.result;report=r.report()
        self.metric.configure(text=f"{report['changed_percent']:.4f}% changed")
        align='APPROXIMATE: B resized' if report['approximate'] else 'STRICT: same dimensions'
        self.details.configure(text=f"{r.changed:,} / {report['total_pixels']:,} pixels\n{len(r.regions)} coarse regions · threshold {r.threshold}\nMax channel delta {r.max_delta} / 255\n{align}\n{r.first.width} × {r.first.height} comparison pixels",foreground=AMBER if report['approximate'] else TEXT)
        for item in self.tree.get_children():self.tree.delete(item)
        for i,region in enumerate(r.regions[:1500]):
            l,t,rr,bb=region.bounds;self.tree.insert('','end',iid=str(i),text=f'#{i+1}  {l},{t} → {rr},{bb}',values=(f'{region.pixels:,}',))
        if len(r.regions)>1500:self.tree.insert('','end',iid='more',text='More in JSON report')
        self.render()

    def resize_view(self,_):
        if self.refresh_id is not None:self.root.after_cancel(self.refresh_id)
        self.refresh_id=self.root.after(120,self.redraw)
    def redraw(self):self.refresh_id=None;self.render()

    def render(self):
        # Static image widgets inside a stable container; layout changes and
        # resize debounce are separated to avoid repeated geometry feedback.
        for child in self.panes.winfo_children():child.destroy()
        self.photo_refs=[]
        if self.result is None:
            ttk.Label(self.panes,text='Choose two screenshots to start',style='Muted.TLabel',font=('Segoe UI',14)).place(relx=.5,rely=.5,anchor='center');return
        r=self.result;selection=self.tree.selection();region=None
        if selection and selection[0].isdigit():region=r.regions[int(selection[0])]
        if self.focus.get() and region:
            l,t,right,bottom=region.bounds;pad=max(16,int(max(right-l,bottom-t)*.18))
            box=(max(0,l-pad),max(0,t-pad),min(r.first.width,right+pad),min(r.first.height,bottom+pad))
            self.caption.configure(text=f'FOCUSED REGION #{int(selection[0])+1}')
        else:box=(0,0,*r.first.size);self.caption.configure(text='IMAGE PREVIEWS')
        samples=[('Reference A',r.first),('Compare B'+(' · resized' if r.alignment=='resize-second' else ''),r.second),('Heatmap',r.heatmap)]
        if self.mode.get()=='Side by side':samples=samples[:2]
        elif self.mode.get()=='Heatmap':samples=samples[2:]
        width=max(100,self.panes.winfo_width());height=max(100,self.panes.winfo_height());num=len(samples)
        for i in range(3):self.panes.columnconfigure(i,weight=0,minsize=0)
        self.panes.rowconfigure(0,weight=1)
        for i,(label,image) in enumerate(samples):
            self.panes.columnconfigure(i,weight=1,uniform='pane')
            frame=ttk.Frame(self.panes);frame.grid(row=0,column=i,sticky='nsew',padx=((5,0) if i else (0,0)));frame.columnconfigure(0,weight=1);frame.rowconfigure(1,weight=1)
            ttk.Label(frame,text=label,style='Accent.TLabel' if label=='Heatmap' else 'Muted.TLabel').grid(row=0,column=0,sticky='w',pady=(0,5))
            canvas=tk.Canvas(frame,background='#0a1118',highlightthickness=0);canvas.grid(row=1,column=0,sticky='nsew')
            visual=image.crop(box);visual.thumbnail((max(80,width//num-16),max(80,height-36)),Image.Resampling.LANCZOS)
            if region:
                sx=visual.width/(box[2]-box[0]);sy=visual.height/(box[3]-box[1]);l,t,rr,bb=region.bounds
                coords=(max(0,round((l-box[0])*sx)),max(0,round((t-box[1])*sy)),min(visual.width-1,round((rr-box[0])*sx)),min(visual.height-1,round((bb-box[1])*sy)))
                ImageDraw.Draw(visual).rectangle(coords,outline=ACCENT if label!='Heatmap' else '#ffffff',width=2)
            pic=ImageTk.PhotoImage(visual);self.photo_refs.append(pic)
            # Center relative to canvas using its final geometry, independent of
            # image dimensions and without prescribing a giant widget size.
            canvas.create_image(max(40,(width//num-6)//2),max(40,(height-30)//2),image=pic)

    def export(self,kind):
        if self.result is None or self.stale or self.busy:return
        path=filedialog.asksaveasfilename(defaultextension='.'+kind,initialfile='screendiff-report.'+kind if kind=='json' else 'screendiff-heatmap.png',filetypes=[(kind.upper(),'*.'+kind)])
        if not path:return
        try:
            if kind=='json':export_report(self.result,Path(path))
            else:export_heatmap(self.result,Path(path))
        except (OSError,ValueError) as err:messagebox.showerror('Export failed',str(err));return
        self.status.set('New export written. Source files unchanged.')


def launch(first=None,second=None):
    try:root=tk.Tk()
    except tk.TclError as err:raise RuntimeError(str(err)) from err
    Desktop(root,first,second);root.mainloop();return 0

if __name__=='__main__':launch()
