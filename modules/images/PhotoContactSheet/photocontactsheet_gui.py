"""Native desktop printable contact sheet editor; no network or source writes."""
from __future__ import annotations

from queue import Queue,Empty
from threading import Thread,Event
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk
from photocontactsheet import Layout,PRESETS,MAX_FILES,collect_folder,ordered_unique,safe_basename,render_sheet,export_png,Cancelled

BG='#101920';PANEL='#1d2a35';EDGE='#334657';TEXT='#e5edf1';MUTED='#9aadb8';ACCENT='#71d9ce';AMBER='#ffc46e'
FONT=('Segoe UI',10)


class Window:
    def __init__(self,root,paths=None,layout=None):
        layout=layout or Layout();self.root=root;self.paths=ordered_unique(paths or []);self.page=1
        self.width=tk.IntVar(value=layout.width);self.height=tk.IntVar(value=layout.height);self.rows=tk.IntVar(value=layout.rows);self.cols=tk.IntVar(value=layout.cols);self.margin=tk.IntVar(value=layout.margin);self.gap=tk.IntVar(value=layout.gap)
        self.mode=tk.StringVar(value=layout.mode);self.labels=tk.BooleanVar(value=layout.labels);self.recursive=tk.BooleanVar(value=False)
        matched=next((k for k,v in PRESETS.items() if v==(layout.width,layout.height)),'Custom pixels');self.preset=tk.StringVar(value=matched)
        self.status=tk.StringVar(value='Add selected files or a folder. No photos are changed.')
        self.pages=tk.StringVar(value='Page 1 / 1');self.count=tk.StringVar(value='0 selected')
        self.preview_sheet=None;self.stale=True;self.photo=None;self.resize_after=None;self.worker=None;self.kind=None;self.closing=False
        self.stop=Event();self.events=Queue();self.build();self.refresh_files()

    def build(self):
        w=self.root;w.title('PhotoContactSheet — Local printable photo layout');w.geometry('1160x790');w.minsize(890,650);w.configure(bg=BG)
        st=ttk.Style(w);st.theme_use('clam');st.configure('.',background=BG,foreground=TEXT,font=FONT,borderwidth=0)
        st.configure('TFrame',background=BG);st.configure('TLabel',background=BG,foreground=TEXT)
        st.configure('Muted.TLabel',foreground=MUTED);st.configure('Accent.TLabel',foreground=ACCENT)
        st.configure('TButton',background=PANEL,foreground=TEXT,padding=(10,7),bordercolor=EDGE,borderwidth=1)
        st.map('TButton',background=[('active','#334653'),('disabled','#181f27')],foreground=[('disabled','#71838e')])
        st.configure('Primary.TButton',background='#23655e',foreground='#fff');st.map('Primary.TButton',background=[('active','#347e75'),('disabled','#181f27')])
        st.configure('TSpinbox',fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT,arrowcolor=MUTED,padding=5)
        st.configure('TCombobox',fieldbackground=PANEL,foreground=TEXT,arrowcolor=MUTED,padding=5)
        st.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',TEXT)])
        st.configure('TCheckbutton',background=BG,foreground=TEXT,padding=4);st.map('TCheckbutton',background=[('active',BG)])
        st.configure('TRadiobutton',background=BG,foreground=TEXT,padding=4);st.map('TRadiobutton',background=[('active',BG)])
        st.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=29,borderwidth=0)
        st.configure('Treeview.Heading',background=BG,foreground=MUTED,padding=6,font=('Segoe UI',9,'bold'));st.map('Treeview',background=[('selected','#36545b')],foreground=[('selected',TEXT)])
        st.configure('TScrollbar',background=EDGE,troughcolor=BG,arrowcolor=MUTED)
        st.configure('Horizontal.TProgressbar',troughcolor=PANEL,background=ACCENT)
        outer=ttk.Frame(w,padding=(18,15));outer.pack(fill='both',expand=True)
        outer.columnconfigure(0,weight=1);outer.rowconfigure(2,weight=1)
        head=ttk.Frame(outer);head.grid(row=0,column=0,sticky='ew')
        ttk.Label(head,text='PhotoContactSheet',font=('Segoe UI',24,'bold')).pack(side='left')
        ttk.Label(head,text='LOCAL  /  PRINTABLE LAYOUT',style='Accent.TLabel',font=('Segoe UI',10,'bold')).pack(side='right')
        ttk.Label(outer,text='Arrange selected images into printable pages, with optional filename labels.',style='Muted.TLabel').grid(row=1,column=0,sticky='w',pady=(0,12))
        body=ttk.Panedwindow(outer,orient='horizontal');body.grid(row=2,column=0,sticky='nsew')
        left=ttk.Frame(body);right=ttk.Frame(body,padding=(14,0,0,0));body.add(left,weight=2);body.add(right,weight=3)
        left.columnconfigure(0,weight=1);left.rowconfigure(2,weight=1)
        title=ttk.Frame(left);title.grid(row=0,column=0,sticky='ew',pady=(0,6))
        ttk.Label(title,text='SELECTED IMAGES',style='Muted.TLabel',font=('Segoe UI',10,'bold')).pack(side='left')
        ttk.Label(title,textvariable=self.count,style='Accent.TLabel').pack(side='right')
        add=ttk.Frame(left);add.grid(row=1,column=0,sticky='ew',pady=(0,6))
        self.add_files_btn=ttk.Button(add,text='Add files…',command=self.add_files);self.add_files_btn.pack(side='left')
        self.add_folder_btn=ttk.Button(add,text='Add folder…',command=self.add_folder);self.add_folder_btn.pack(side='left',padx=5)
        self.rec_btn=ttk.Checkbutton(add,text='Subfolders',variable=self.recursive);self.rec_btn.pack(side='left')
        holder=ttk.Frame(left);holder.grid(row=2,column=0,sticky='nsew');holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1)
        self.list=ttk.Treeview(holder,columns=('order',),show='tree headings',selectmode='extended',height=6)
        self.list.heading('#0',text='File');self.list.heading('order',text='Order');self.list.column('#0',width=210,minwidth=130);self.list.column('order',width=58,minwidth=50,stretch=False)
        self.list.grid(row=0,column=0,sticky='nsew');ys=ttk.Scrollbar(holder,orient='vertical',command=self.list.yview);ys.grid(row=0,column=1,sticky='ns');self.list.configure(yscrollcommand=ys.set)
        order=ttk.Frame(left);order.grid(row=3,column=0,sticky='ew',pady=(6,10))
        self.up_btn=ttk.Button(order,text='↑ Up',command=lambda:self.move(-1));self.up_btn.pack(side='left')
        self.down_btn=ttk.Button(order,text='↓ Down',command=lambda:self.move(1));self.down_btn.pack(side='left',padx=4)
        self.remove_btn=ttk.Button(order,text='Remove',command=self.remove);self.remove_btn.pack(side='left')
        self.clear_btn=ttk.Button(order,text='Clear',command=self.clear);self.clear_btn.pack(side='right')
        settings=ttk.Frame(left);settings.grid(row=4,column=0,sticky='ew');settings.columnconfigure(1,weight=1);settings.columnconfigure(3,weight=1)
        ttk.Label(settings,text='PAGE SETTINGS',style='Muted.TLabel',font=('Segoe UI',10,'bold')).grid(row=0,column=0,columnspan=4,sticky='w',pady=(0,5))
        ttk.Label(settings,text='Paper preset').grid(row=1,column=0,sticky='w')
        self.paper=ttk.Combobox(settings,textvariable=self.preset,values=[*PRESETS,'Custom pixels'],state='readonly',width=17);self.paper.grid(row=1,column=1,columnspan=3,sticky='ew',padx=(4,0));self.paper.bind('<<ComboboxSelected>>',self.apply_preset)
        self.spins=[]
        for row,(first,a,lo1,hi1,second,b,lo2,hi2) in enumerate((('Width px',self.width,64,12000,'Height px',self.height,64,12000),('Rows',self.rows,1,10,'Columns',self.cols,1,10),('Margin px',self.margin,0,1000,'Gap px',self.gap,0,500)),2):
            ttk.Label(settings,text=first).grid(row=row,column=0,sticky='w',pady=3)
            s=ttk.Spinbox(settings,textvariable=a,from_=lo1,to=hi1,width=7);s.grid(row=row,column=1,sticky='ew',padx=(4,7));self.spins.append(s)
            ttk.Label(settings,text=second).grid(row=row,column=2,sticky='w',pady=3)
            s=ttk.Spinbox(settings,textvariable=b,from_=lo2,to=hi2,width=7);s.grid(row=row,column=3,sticky='ew',padx=(4,0));self.spins.append(s)
        modes=ttk.Frame(left);modes.grid(row=5,column=0,sticky='ew',pady=(5,0))
        self.fit_btn=ttk.Radiobutton(modes,text='Fit whole photo',variable=self.mode,value='fit');self.fit_btn.pack(side='left')
        self.cover_btn=ttk.Radiobutton(modes,text='Cover / center crop',variable=self.mode,value='cover');self.cover_btn.pack(side='left',padx=7)
        self.labels_btn=ttk.Checkbutton(left,text='Include basenames (optional; may reveal private names)',variable=self.labels);self.labels_btn.grid(row=6,column=0,sticky='w',pady=(4,0))
        right.columnconfigure(0,weight=1);right.rowconfigure(1,weight=1)
        controls=ttk.Frame(right);controls.grid(row=0,column=0,sticky='ew',pady=(0,6))
        ttk.Label(controls,text='PAGE PREVIEW',style='Muted.TLabel',font=('Segoe UI',10,'bold')).pack(side='left')
        self.next_btn=ttk.Button(controls,text='Next ›',command=lambda:self.change_page(1));self.next_btn.pack(side='right')
        ttk.Label(controls,textvariable=self.pages,style='Accent.TLabel').pack(side='right',padx=7)
        self.prev_btn=ttk.Button(controls,text='‹ Prev',command=lambda:self.change_page(-1));self.prev_btn.pack(side='right')
        self.canvas=tk.Canvas(right,width=300,height=160,background='#0a1118',highlightthickness=0);self.canvas.grid(row=1,column=0,sticky='nsew');self.canvas.bind('<Configure>',self.resize)
        action=ttk.Frame(right);action.grid(row=2,column=0,sticky='ew',pady=(7,5))
        self.preview_btn=ttk.Button(action,text='Render preview',command=self.preview,style='Primary.TButton');self.preview_btn.pack(side='left')
        self.cancel_btn=ttk.Button(action,text='Cancel',command=self.cancel,state='disabled');self.cancel_btn.pack(side='left',padx=5)
        self.save_btn=ttk.Button(action,text='Export this page PNG…',command=self.save,state='disabled');self.save_btn.pack(side='right')
        ttk.Label(right,text='Paper presets use approximate 300 ppi pixel dimensions. Select the corresponding paper size and scaling when printing. Export contains RGB pixels only.',style='Muted.TLabel',wraplength=460,justify='left').grid(row=3,column=0,sticky='ew')
        footer=ttk.Frame(outer);footer.grid(row=3,column=0,sticky='ew',pady=(10,0));footer.columnconfigure(0,weight=1)
        ttk.Label(footer,textvariable=self.status,style='Muted.TLabel',wraplength=900).grid(row=0,column=0,sticky='ew')
        self.progress=ttk.Progressbar(footer,mode='determinate',length=130,maximum=100);self.progress.grid(row=0,column=1,sticky='e')
        self.controls=[self.add_files_btn,self.add_folder_btn,self.rec_btn,self.up_btn,self.down_btn,self.remove_btn,self.clear_btn,self.paper,*self.spins,self.fit_btn,self.cover_btn,self.labels_btn,self.prev_btn,self.next_btn,self.preview_btn]
        for v in (self.width,self.height,self.rows,self.cols,self.margin,self.gap,self.mode,self.labels):v.trace_add('write',self.settings_changed)
        w.bind('<Control-o>',lambda _:self.add_files());w.bind('<Control-s>',lambda _:self.save());w.protocol('WM_DELETE_WINDOW',self.close)

    def layout(self):return Layout(self.width.get(),self.height.get(),self.rows.get(),self.cols.get(),self.margin.get(),self.gap.get(),self.mode.get(),self.labels.get()).validate()

    def apply_preset(self,_=None):
        if self.preset.get() in PRESETS:
            a,b=PRESETS[self.preset.get()];self.width.set(a);self.height.set(b)
            self.preset.set(next(k for k,v in PRESETS.items() if v==(a,b)))

    def settings_changed(self,*_):
        if self.kind is not None:return
        try:
            pair=(self.width.get(),self.height.get());self.preset.set(next((k for k,v in PRESETS.items() if v==pair),'Custom pixels'))
        except tk.TclError:self.preset.set('Custom pixels')
        self.invalidate()

    def invalidate(self):
        self.stale=True;self.preview_sheet=None;self.save_btn.configure(state='disabled');self.update_pages();self.draw()
        if self.paths:self.status.set('Selection or layout changed. Render preview before exporting.')

    def refresh_files(self,selected=()):
        for node in self.list.get_children():self.list.delete(node)
        for i,path in enumerate(self.paths):
            key=str(i);self.list.insert('','end',iid=key,text=safe_basename(path),values=(i+1,))
            if i in selected:self.list.selection_add(key)
        self.count.set(f'{len(self.paths)} selected');self.invalidate()

    def add(self,files):
        try:combined=ordered_unique([*self.paths,*files])
        except ValueError as exc:messagebox.showwarning('Selection limit',str(exc));return
        self.paths=combined;self.refresh_files()

    def add_files(self):
        if self.kind:return
        files=filedialog.askopenfilenames(filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tiff *.tif'),('All files','*')]);
        if files:self.add([Path(x) for x in files])

    def add_folder(self):
        if self.kind:return
        folder=filedialog.askdirectory()
        if not folder:return
        try:files,limited=collect_folder(Path(folder),self.recursive.get())
        except (OSError,ValueError) as exc:messagebox.showwarning('Folder unavailable',str(exc));return
        self.add(files)
        if limited:messagebox.showwarning('Folder limit','Folder enumeration reached a safety limit. Some files may be omitted.')
        elif not files:self.status.set('No supported image filenames found in this folder.')

    def move(self,direction):
        if self.kind:return
        ids=sorted(int(i) for i in self.list.selection());selected=set(ids)
        for i in (ids if direction<0 else reversed(ids)):
            j=i+direction
            if 0<=j<len(self.paths) and j not in selected:
                self.paths[i],self.paths[j]=self.paths[j],self.paths[i];selected.remove(i);selected.add(j)
        self.refresh_files(selected)

    def remove(self):
        if self.kind:return
        ids={int(i) for i in self.list.selection()};self.paths=[p for i,p in enumerate(self.paths) if i not in ids];self.refresh_files()

    def clear(self):
        if self.kind:return
        self.paths=[];self.refresh_files();self.status.set('Selection cleared. Source files remain untouched.')

    def update_pages(self):
        try:n=self.layout().pages(len(self.paths))
        except (ValueError,tk.TclError):n=1
        self.page=max(1,min(self.page,n));self.pages.set(f'Page {self.page} / {n}')
        self.prev_btn.configure(state='normal' if self.page>1 and self.kind is None else 'disabled')
        self.next_btn.configure(state='normal' if self.page<n and self.kind is None else 'disabled')

    def change_page(self,direction):
        if self.kind:return
        self.page+=direction;self.invalidate();self.preview()

    def _begin(self,kind):
        self.kind=kind;self.stop=Event();self.progress.configure(value=0);self.cancel_btn.configure(state='normal');self.save_btn.configure(state='disabled')
        for w in self.controls:w.configure(state='disabled')

    def _finish(self):
        self.kind=None;self.progress.configure(value=0);self.cancel_btn.configure(state='disabled')
        for w in self.controls:w.configure(state='readonly' if w is self.paper else 'normal')
        self.update_pages();self.save_btn.configure(state='normal' if not self.stale and self.preview_sheet is not None else 'disabled')

    def preview(self):
        if self.kind:return
        try:
            layout=self.layout()
            if not self.paths:raise ValueError('Add images first')
        except (ValueError,tk.TclError) as exc:messagebox.showwarning('Layout',str(exc));return
        self._begin('preview');self.status.set('Rendering page preview locally…');self.start_render(layout,900)

    def save(self):
        if self.kind or self.stale or self.preview_sheet is None:return
        name=filedialog.asksaveasfilename(defaultextension='.png',initialfile=f'contact-sheet-{self.page}.png',filetypes=[('New RGB PNG','*.png')]);
        if not name:return
        try:layout=self.layout()
        except (ValueError,tk.TclError) as exc:messagebox.showwarning('Layout',str(exc));return
        self._begin('render_export');self.status.set('Rendering full-size print page…');self.start_render(layout,None,Path(name))

    def start_render(self,layout,preview_max,path=None):
        paths=tuple(self.paths);page=self.page;flag=self.stop
        def worker():
            try:
                sheet=render_sheet(paths,layout,page,preview_max,cancel=flag.is_set,progress=lambda a,b:self.events.put(('progress',100*a/b)))
                self.events.put(('rendered',(sheet,path)))
            except Cancelled:self.events.put(('cancel',None))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.worker=Thread(target=worker,daemon=True);self.worker.start();self.root.after(70,self.poll)

    def write_full(self,sheet,path,allow):
        self.kind='writing';self.status.set('Writing new PNG…');flag=self.stop
        def worker():
            try:
                if flag.is_set():raise Cancelled()
                export_png(sheet,path,allow_missing=allow);self.events.put(('saved',None))
            except Cancelled:self.events.put(('cancel',None))
            except Exception as exc:self.events.put(('error',str(exc)))
        self.worker=Thread(target=worker,daemon=True);self.worker.start();self.root.after(70,self.poll)

    def poll(self):
        try:
            while True:
                what,data=self.events.get_nowait()
                if what=='progress':
                    if not self.closing:self.progress.configure(value=data)
                    continue
                if self.closing:self.root.destroy();return
                if what=='rendered':
                    sheet,path=data
                    if self.stop.is_set():self._finish();self.status.set('Cancelled. No output written.');return
                    if path is None:
                        self.preview_sheet=sheet;self.stale=False;self.draw();self._finish();self.status.set(f'Page {sheet.page}/{sheet.page_count}: {sheet.count} images, {len(sheet.issues)} unavailable. Preview ready.')
                    else:
                        if sheet.issues:
                            issue_text='\n'.join(f'#{x.slot} {x.basename}: {x.reason}' for x in sheet.issues[:8])
                            if not messagebox.askyesno('Unavailable images',f'{len(sheet.issues)} images could not be read. Export this page with visible placeholders?\n\n{issue_text}'):
                                self._finish();self.status.set('Export declined. No file written.');return
                        self.write_full(sheet,path,bool(sheet.issues))
                    return
                self._finish()
                if what=='saved':self.status.set('New RGB PNG created. Source files untouched, source metadata not copied.')
                elif what=='cancel':self.status.set('Cancelled. No new output written.')
                else:messagebox.showwarning('Operation failed',data);self.status.set('Operation failed. Originals unchanged.')
                return
        except Empty:pass
        self.root.after(70,self.poll)

    def cancel(self):
        self.stop.set();self.cancel_btn.configure(state='disabled');self.status.set('Stopping after the current bounded operation…')

    def resize(self,_):
        if self.resize_after is not None:self.root.after_cancel(self.resize_after)
        self.resize_after=self.root.after(100,self.resize_done)

    def resize_done(self):self.resize_after=None;self.draw()

    def draw(self):
        self.canvas.delete('all');self.photo=None
        if self.preview_sheet is None:
            self.canvas.create_text(self.canvas.winfo_width()//2,self.canvas.winfo_height()//2,text='Render preview to see your page',fill=MUTED,font=FONT);return
        image=self.preview_sheet.image.copy();image.thumbnail((max(30,self.canvas.winfo_width()-20),max(30,self.canvas.winfo_height()-20)),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(image);self.canvas.create_image(self.canvas.winfo_width()//2,self.canvas.winfo_height()//2,image=self.photo)

    def close(self):
        self.closing=True;self.stop.set()
        if self.kind:self.root.withdraw()
        else:self.root.destroy()


def launch(paths=None,layout=None):
    try:w=tk.Tk()
    except tk.TclError as exc:raise RuntimeError(str(exc)) from exc
    Window(w,paths,layout);w.mainloop();return 0

if __name__=='__main__':launch()
