"""Native desktop side-by-side approximate color vision preview."""
from __future__ import annotations

from queue import Queue,Empty
from threading import Thread,Event
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk
from colorvisionpreview import load_image,simulate,export_png,Cancelled,LABELS

BG='#101920';PANEL='#1d2a35';EDGE='#334657';TEXT='#e5edf1';MUTED='#9aadb8';ACCENT='#71d9ce';AMBER='#ffc46e'
FONT=('Segoe UI',10)


class Window:
    def __init__(self,root,initial=None,mode='deutan',amount=100):
        self.root=root;self.source=None;self.small=None;self.simulated=None;self.path=None;self.generation=0
        self.mode=tk.StringVar(value=mode);self.amount=tk.DoubleVar(value=amount);self.amount_label=tk.StringVar(value=f'{amount}%')
        self.status=tk.StringVar(value='Open an image to begin. Originals are never modified.')
        self.pending=False;self.after_preview=None;self.after_resize=None;self.worker=None;self.kind=None;self.closing=False
        self.events=Queue();self.stop=Event();self.photos=[None,None]
        self.build()
        if initial:self.open(Path(initial))

    def build(self):
        w=self.root;w.title('ColorVisionPreview — Approximate design simulation');w.geometry('1120x735');w.minsize(890,560);w.configure(bg=BG)
        st=ttk.Style(w);st.theme_use('clam');st.configure('.',background=BG,foreground=TEXT,font=FONT,borderwidth=0)
        st.configure('TFrame',background=BG);st.configure('TLabel',background=BG,foreground=TEXT)
        st.configure('Muted.TLabel',foreground=MUTED);st.configure('Accent.TLabel',foreground=ACCENT)
        st.configure('TButton',background=PANEL,foreground=TEXT,padding=(11,8),bordercolor=EDGE,borderwidth=1)
        st.map('TButton',background=[('active','#334653'),('disabled','#181f27')],foreground=[('disabled','#71838e')])
        st.configure('Primary.TButton',background='#23655e',foreground='#fff');st.map('Primary.TButton',background=[('active','#347e75'),('disabled','#181f27')])
        st.configure('TRadiobutton',background=BG,foreground=TEXT,padding=5);st.map('TRadiobutton',background=[('active',BG)])
        st.configure('Horizontal.TScale',background=ACCENT,troughcolor=PANEL)
        st.configure('Horizontal.TProgressbar',troughcolor=PANEL,background=ACCENT)
        outer=ttk.Frame(w,padding=(18,15));outer.pack(fill='both',expand=True)
        outer.columnconfigure(0,weight=1);outer.rowconfigure(4,weight=1)
        head=ttk.Frame(outer);head.grid(row=0,column=0,sticky='ew')
        ttk.Label(head,text='ColorVisionPreview',font=('Segoe UI',24,'bold')).pack(side='left')
        ttk.Label(head,text='LOCAL  /  DESIGN REVIEW',style='Accent.TLabel',font=('Segoe UI',10,'bold')).pack(side='right')
        ttk.Label(outer,text='Approximate color-vision simulation — not a medical test or an exact individual view.',style='Muted.TLabel').grid(row=1,column=0,sticky='w',pady=(0,12))
        tools=ttk.Frame(outer);tools.grid(row=2,column=0,sticky='ew',pady=(0,8));tools.columnconfigure(1,weight=1)
        self.open_btn=ttk.Button(tools,text='Open image…',command=self.open);self.open_btn.grid(row=0,column=0,sticky='w',padx=(0,8))
        self.file_label=ttk.Label(tools,text='No image selected',style='Muted.TLabel',wraplength=450);self.file_label.grid(row=0,column=1,sticky='w')
        self.cancel_btn=ttk.Button(tools,text='Cancel',command=self.cancel,state='disabled');self.cancel_btn.grid(row=0,column=2,padx=5)
        self.save_btn=ttk.Button(tools,text='Export full-size PNG…',command=self.save,style='Primary.TButton',state='disabled');self.save_btn.grid(row=0,column=3,sticky='e')
        controls=ttk.Frame(outer);controls.grid(row=3,column=0,sticky='ew',pady=(0,12));controls.columnconfigure(4,weight=1)
        self.radios=[]
        for i,(tag,label) in enumerate((('protan','Protan (L)'),('deutan','Deutan (M)'),('tritan','Tritan (S)'))):
            b=ttk.Radiobutton(controls,text=label,variable=self.mode,value=tag,command=self.change);b.grid(row=0,column=i,sticky='w',padx=(0,5));self.radios.append(b)
        ttk.Label(controls,text='Simulation amount:',style='Muted.TLabel').grid(row=0,column=3,padx=(12,6))
        self.slider=ttk.Scale(controls,from_=0,to=100,variable=self.amount,command=lambda _:self.change());self.slider.grid(row=0,column=4,sticky='ew')
        ttk.Label(controls,textvariable=self.amount_label,style='Accent.TLabel',width=6).grid(row=0,column=5,padx=(8,0))
        self.reset_btn=ttk.Button(controls,text='100%',command=lambda:(self.amount.set(100),self.change()));self.reset_btn.grid(row=0,column=6,padx=(0,0))
        comparison=ttk.Frame(outer);comparison.grid(row=4,column=0,sticky='nsew');comparison.columnconfigure(0,weight=1,uniform='image');comparison.columnconfigure(1,weight=1,uniform='image');comparison.rowconfigure(1,weight=1)
        ttk.Label(comparison,text='ORIGINAL · sRGB ASSUMED',style='Muted.TLabel',font=('Segoe UI',10,'bold')).grid(row=0,column=0,sticky='w',pady=(0,7))
        self.sim_label=ttk.Label(comparison,text='SIMULATED',style='Accent.TLabel',font=('Segoe UI',10,'bold'));self.sim_label.grid(row=0,column=1,sticky='w',padx=(8,0),pady=(0,7))
        self.canvases=[tk.Canvas(comparison,width=260,height=125,background='#0a1118',highlightthickness=0) for _ in range(2)]
        for i,c in enumerate(self.canvases):
            c.grid(row=1,column=i,sticky='nsew',padx=((8,0) if i else (0,0)));c.bind('<Configure>',self.resize)
        ttk.Label(outer,text='Compare color-coded states, charts and interface elements. Use text labels and shapes too; a simulation alone does not establish accessibility.',style='Muted.TLabel',wraplength=950,justify='left').grid(row=5,column=0,sticky='ew',pady=(10,0))
        footer=ttk.Frame(outer);footer.grid(row=6,column=0,sticky='ew',pady=(10,0));footer.columnconfigure(0,weight=1)
        ttk.Label(footer,textvariable=self.status,style='Muted.TLabel',wraplength=900).grid(row=0,column=0,sticky='ew')
        self.progress=ttk.Progressbar(footer,mode='determinate',length=140,maximum=100);self.progress.grid(row=0,column=1,sticky='e')
        w.bind('<Control-o>',lambda _:self.open());w.bind('<Control-s>',lambda _:self.save());w.protocol('WM_DELETE_WINDOW',self.close)
        self.change();w.after(80,self.draw)

    def current(self):return self.mode.get(),max(0,min(100,round(self.amount.get())))

    def open(self,path=None):
        if self.kind=='export' or self.closing:return
        if path is None:
            name=filedialog.askopenfilename(filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tiff *.tif'),('All files','*')])
            if not name:return
            path=Path(name)
        try:source=load_image(path)
        except Exception as exc:messagebox.showerror('Cannot open image',str(exc));return
        self.source=source;self.path=path;self.small=source.copy();self.small.thumbnail((900,900),Image.Resampling.LANCZOS);self.simulated=None
        self.file_label.configure(text=f'{path.name} · {source.width} × {source.height}')
        self.change();self.draw()

    def change(self):
        if not hasattr(self,'sim_label'):return
        mode,amount=self.current();self.amount_label.set(f'{amount}%')
        self.sim_label.configure(text=f'{LABELS[mode].upper()} · {amount}%')
        if self.source is None or self.closing:return
        self.generation+=1;self.pending=True;self.simulated=None;self.save_btn.configure(state='disabled');self.draw()
        if self.kind=='preview':self.stop.set()
        if self.after_preview is not None:self.root.after_cancel(self.after_preview)
        self.after_preview=self.root.after(120,self.launch_preview)

    def launch_preview(self):
        self.after_preview=None
        if not self.pending or self.kind is not None or self.closing:return
        self.pending=False;self.kind='preview';self.stop=Event();flag=self.stop
        mode,amount=self.current();gen=self.generation;source=self.small
        self.status.set('Calculating local preview…');self.progress.configure(value=0);self.cancel_btn.configure(state='normal')
        def worker():
            try:r=simulate(source,mode,amount,cancel=flag.is_set);self.events.put(('preview',gen,r))
            except Cancelled:self.events.put(('cancel',gen,None))
            except Exception as exc:self.events.put(('error',gen,str(exc)))
        self.worker=Thread(target=worker,daemon=True);self.worker.start();self.root.after(60,self.poll)

    def save(self):
        if self.source is None or self.kind is not None or self.pending or self.simulated is None or self.closing:return
        path=filedialog.asksaveasfilename(defaultextension='.png',initialfile='color-vision-preview.png',filetypes=[('New RGB PNG','*.png')]);
        if not path:return
        self.kind='export';self.stop=Event();flag=self.stop;mode,amount=self.current();src=self.source;gen=self.generation
        for w in [self.open_btn,self.save_btn,self.slider,self.reset_btn,*self.radios]:w.configure(state='disabled')
        self.cancel_btn.configure(state='normal');self.progress.configure(value=0);self.status.set('Rendering full-size local simulation…')
        def worker():
            try:
                image=simulate(src,mode,amount,cancel=flag.is_set,progress=lambda a,b:self.events.put(('progress',gen,100*a/b)))
                if flag.is_set():raise Cancelled()
                export_png(image,Path(path));self.events.put(('saved',gen,None))
            except Cancelled:self.events.put(('cancel',gen,None))
            except Exception as exc:self.events.put(('error',gen,str(exc)))
        self.worker=Thread(target=worker,daemon=True);self.worker.start();self.root.after(60,self.poll)

    def cancel(self):
        self.stop.set();self.pending=False;self.cancel_btn.configure(state='disabled');self.status.set('Stopping after the current bounded operation…')
        if self.after_preview is not None:self.root.after_cancel(self.after_preview);self.after_preview=None

    def poll(self):
        try:
            while True:
                what,gen,value=self.events.get_nowait()
                if what=='progress':
                    if not self.closing:self.progress.configure(value=value)
                    continue
                last=self.kind;self.kind=None
                if self.closing:self.root.destroy();return
                self.cancel_btn.configure(state='disabled');self.progress.configure(value=0)
                if last=='export':
                    for w in [self.open_btn,self.slider,self.reset_btn,*self.radios]:w.configure(state='normal')
                    if self.simulated is not None:self.save_btn.configure(state='normal')
                if what=='preview' and gen==self.generation and not self.pending and not self.stop.is_set():
                    self.simulated=value;self.draw();self.save_btn.configure(state='normal');self.status.set('Preview ready. Export creates a new full-size simulation, not a medical assessment.')
                elif what=='saved':self.status.set('New RGB PNG saved. Original untouched; source metadata was not copied.')
                elif what=='error' and gen==self.generation:
                    messagebox.showwarning('Operation failed',value);self.status.set('Operation failed. Originals unchanged.')
                elif what=='cancel' and not self.pending:self.status.set('Operation cancelled. No new preview produced.')
                if self.pending:self.launch_preview()
                return
        except Empty:pass
        self.root.after(60,self.poll)

    def resize(self,_):
        if self.after_resize is not None:self.root.after_cancel(self.after_resize)
        self.after_resize=self.root.after(100,self.resize_done)

    def resize_done(self):
        self.after_resize=None
        self.draw()

    def draw(self):
        width=min(max(1,c.winfo_width()) for c in self.canvases);height=min(max(1,c.winfo_height()) for c in self.canvases)
        for i,(c,img) in enumerate(zip(self.canvases,(self.small,self.simulated))):
            c.delete('all');self.photos[i]=None
            if img is None:
                c.create_text(c.winfo_width()//2,c.winfo_height()//2,text='Open an image' if self.source is None else 'Waiting for preview…',fill=MUTED,font=FONT);continue
            fitted=img.copy();fitted.thumbnail((max(30,width-20),max(30,height-20)),Image.Resampling.LANCZOS)
            self.photos[i]=ImageTk.PhotoImage(fitted);c.create_image(c.winfo_width()//2,c.winfo_height()//2,image=self.photos[i])

    def close(self):
        self.closing=True;self.pending=False;self.stop.set()
        if self.after_preview is not None:self.root.after_cancel(self.after_preview);self.after_preview=None
        if self.kind is not None:self.root.withdraw()
        else:self.root.destroy()


def launch(initial=None,mode='deutan',amount=100):
    try:w=tk.Tk()
    except tk.TclError as exc:raise RuntimeError(str(exc)) from exc
    Window(w,initial,mode,amount);w.mainloop();return 0

if __name__=='__main__':launch()
