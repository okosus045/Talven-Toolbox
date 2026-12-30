#!/usr/bin/env python3
"""ImageBudget native image budget preview interface."""
from pathlib import Path
import io
import queue
import threading
import tkinter as tk
from tkinter import colorchooser,filedialog,messagebox,ttk

import imagebudget as core

BG='#101a25'; PANEL='#1c2936'; BORDER='#354958'; TEXT='#eaf2f8'; MUTED='#a2b3c5'; ACCENT='#60d8bc'; WARN='#f8cc85'
FONT=('Segoe UI',10)


class App:
    def __init__(self,root):
        self.root=root;root.title('ImageBudget');root.geometry('1110x750');root.minsize(890,675);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.filename=tk.StringVar(value='No image selected');self.format=tk.StringVar(value='jpeg');self.target=tk.StringVar(value='500');self.max_width=tk.StringVar(value='8192');self.max_height=tk.StringVar(value='8192');self.qmin=tk.StringVar(value='35');self.qmax=tk.StringVar(value='95');self.matte=tk.StringVar(value='');self.keep_dims=tk.BooleanVar(value=False);self.keep_meta=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value='Select an image and a target file size.');self.summary=tk.StringVar(value='No verified preview yet');self.size_text=tk.StringVar(value='—');self.dim_text=tk.StringVar(value='—');self.quality_text=tk.StringVar(value='—')
        self.source=None;self.preview_source=None;self.preview=None;self.photo=None;self.worker=None;self.cancel=None;self.generation=0;self.events=queue.Queue();self.closing=False
        self.theme();self.layout()
        for var in (self.format,self.target,self.max_width,self.max_height,self.qmin,self.qmax,self.matte,self.keep_dims,self.keep_meta):var.trace_add('write',self.changed)
        root.after(85,self.poll)

    def theme(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',font=FONT,background=BG,foreground=TEXT,bordercolor=BORDER)
        s.configure('TFrame',background=BG);s.configure('Panel.TFrame',background=PANEL);s.configure('TLabel',background=BG,foreground=TEXT);s.configure('Title.TLabel',font=('Segoe UI',26,'bold'));s.configure('Sub.TLabel',foreground=MUTED);s.configure('Accent.TLabel',foreground=ACCENT,font=('Segoe UI',10,'bold'))
        s.configure('Card.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',13,'bold'));s.configure('Panel.TLabel',background=PANEL,foreground=TEXT);s.configure('Muted.TLabel',background=PANEL,foreground=MUTED,font=('Segoe UI',9));s.configure('Hero.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',18,'bold'));s.configure('Summary.TLabel',background=PANEL,foreground=ACCENT,font=('Segoe UI',12,'bold'))
        s.configure('TEntry',fieldbackground=BG,foreground=TEXT,insertcolor=TEXT,padding=7);s.configure('TCombobox',fieldbackground=BG,background=BORDER,foreground=TEXT,arrowcolor=TEXT,padding=6);s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',TEXT)])
        s.configure('TCheckbutton',background=PANEL,foreground=TEXT,indicatorcolor=BG);s.map('TCheckbutton',background=[('active',PANEL)],indicatorcolor=[('selected',ACCENT)])
        s.configure('TButton',background=BORDER,foreground=TEXT,borderwidth=0,padding=(11,8));s.map('TButton',background=[('active','#486171'),('disabled',PANEL)],foreground=[('disabled',MUTED)])
        s.configure('Primary.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'));s.map('Primary.TButton',background=[('active','#8beaD6'),('disabled',BORDER)],foreground=[('disabled',MUTED)])
        s.configure('Horizontal.TProgressbar',troughcolor=BORDER,background=ACCENT,bordercolor=BORDER)

    def layout(self):
        main=ttk.Frame(self.root,padding=(22,18));main.pack(fill='both',expand=True);main.columnconfigure(0,weight=2);main.columnconfigure(1,weight=4);main.rowconfigure(2,weight=1)
        head=ttk.Frame(main);head.grid(row=0,column=0,columnspan=2,sticky='ew');ttk.Label(head,text='ImageBudget',style='Title.TLabel').pack(side='left');ttk.Label(head,text='VERIFIED BYTE SIZE   /   '+core.VERSION,style='Accent.TLabel').pack(side='right')
        ttk.Label(main,text='Convert and resize locally. Preview the actual encoded image before saving a new file.',style='Sub.TLabel').grid(row=1,column=0,columnspan=2,sticky='w',pady=(4,16))
        left=ttk.Frame(main,style='Panel.TFrame',padding=16);left.grid(row=2,column=0,sticky='nsew',padx=(0,7));left.columnconfigure(0,weight=1);left.columnconfigure(1,weight=1)
        ttk.Label(left,text='01   Output budget',style='Card.TLabel').grid(row=0,column=0,columnspan=2,sticky='w')
        self.browse_button=ttk.Button(left,text='Choose source image…',style='Primary.TButton',command=self.browse);self.browse_button.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(11,5));ttk.Label(left,textvariable=self.filename,style='Muted.TLabel',wraplength=275).grid(row=2,column=0,columnspan=2,sticky='w')
        self.label(left,'Output format',3,0);self.label(left,'Target (KiB)',3,1)
        format_box=ttk.Combobox(left,textvariable=self.format,values=('jpeg','png'),state='readonly',width=10);format_box.grid(row=4,column=0,sticky='ew',padx=(0,4));format_box.bind('<<ComboboxSelected>>',self.mode_changed);ttk.Entry(left,textvariable=self.target,width=10).grid(row=4,column=1,sticky='ew',padx=(4,0))
        self.label(left,'Max width (px)',5,0);self.label(left,'Max height (px)',5,1);ttk.Entry(left,textvariable=self.max_width,width=10).grid(row=6,column=0,sticky='ew',padx=(0,4));ttk.Entry(left,textvariable=self.max_height,width=10).grid(row=6,column=1,sticky='ew',padx=(4,0))
        self.label(left,'JPEG quality min',7,0);self.label(left,'JPEG quality max',7,1);self.qmin_entry=ttk.Entry(left,textvariable=self.qmin,width=10);self.qmin_entry.grid(row=8,column=0,sticky='ew',padx=(0,4));self.qmax_entry=ttk.Entry(left,textvariable=self.qmax,width=10);self.qmax_entry.grid(row=8,column=1,sticky='ew',padx=(4,0))
        ttk.Label(left,text='JPEG transparency matte (optional #RRGGBB)',style='Muted.TLabel',wraplength=280).grid(row=9,column=0,columnspan=2,sticky='w',pady=(10,3));self.matte_entry=ttk.Entry(left,textvariable=self.matte);self.matte_entry.grid(row=10,column=0,sticky='ew',padx=(0,4));self.matte_button=ttk.Button(left,text='Pick color…',command=self.pick_color);self.matte_button.grid(row=10,column=1,sticky='ew',padx=(4,0))
        ttk.Label(left,text='Transparent JPEG requires a selected matte. PNG preserves alpha.',style='Muted.TLabel',wraplength=280).grid(row=11,column=0,columnspan=2,sticky='w',pady=(3,8))
        ttk.Checkbutton(left,text='Keep original oriented dimensions',variable=self.keep_dims).grid(row=12,column=0,columnspan=2,sticky='w');ttk.Checkbutton(left,text='Keep supported metadata (may be private)',variable=self.keep_meta).grid(row=13,column=0,columnspan=2,sticky='w')
        self.preview_button=ttk.Button(left,text='Calculate verified preview',style='Primary.TButton',command=self.start);self.preview_button.grid(row=14,column=0,columnspan=2,sticky='ew',pady=(11,0));self.cancel_button=ttk.Button(left,text='Cancel conversion',command=self.stop,state='disabled');self.cancel_button.grid(row=15,column=0,columnspan=2,sticky='ew',pady=(6,0))
        ttk.Label(left,text='Metadata stripped by default. Source is not modified. No file is saved until you choose a new destination.',style='Muted.TLabel',wraplength=280).grid(row=16,column=0,columnspan=2,sticky='w',pady=(13,0))
        right=ttk.Frame(main,style='Panel.TFrame',padding=16);right.grid(row=2,column=1,sticky='nsew',padx=(7,0));right.columnconfigure(0,weight=1);right.rowconfigure(3,weight=1)
        ttk.Label(right,text='02   Actual encoded preview',style='Card.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(right,textvariable=self.summary,style='Summary.TLabel',wraplength=550).grid(row=1,column=0,sticky='w',pady=(8,4));self.progress=ttk.Progressbar(right,mode='indeterminate');self.progress.grid(row=2,column=0,sticky='ew',pady=(4,9))
        frame=tk.Frame(right,bg=BG,highlightbackground=BORDER,highlightthickness=1);frame.grid(row=3,column=0,sticky='nsew');frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        self.image_label=tk.Label(frame,text='No encoded image\nRun a budget preview to see the result.',bg=BG,fg=MUTED,font=('Segoe UI',12),compound='center');self.image_label.grid(row=0,column=0,sticky='nsew')
        ttk.Label(right,text='Display scaled for preview only. Saved file uses the tested bytes.',style='Muted.TLabel').grid(row=4,column=0,sticky='w',pady=(4,8))
        metrics=ttk.Frame(right,style='Panel.TFrame');metrics.grid(row=5,column=0,sticky='ew');metrics.columnconfigure((0,1,2),weight=1)
        for i,(name,var) in enumerate((('ENCODED SIZE',self.size_text),('DIMENSIONS',self.dim_text),('JPEG QUALITY',self.quality_text))):
            ttk.Label(metrics,text=name,style='Muted.TLabel').grid(row=0,column=i,sticky='w');ttk.Label(metrics,textvariable=var,style='Hero.TLabel').grid(row=1,column=i,sticky='w')
        self.notes=tk.Text(right,bg=BG,fg=TEXT,relief='flat',wrap='word',padx=9,pady=8,font=FONT,height=4,state='disabled');self.notes.grid(row=6,column=0,sticky='ew',pady=(8,7));self.set_notes('JPEG quality is selected from tested candidates. PNG encoding is lossless for resulting pixels. Resizing changes pixels.')
        self.save_button=ttk.Button(right,text='Save verified image as new file…',style='Primary.TButton',command=self.save,state='disabled');self.save_button.grid(row=7,column=0,sticky='ew')
        ttk.Label(main,textvariable=self.status,style='Accent.TLabel',wraplength=850).grid(row=3,column=0,columnspan=2,sticky='w',pady=(12,0));self.mode_changed()

    def label(self,parent,text,row,col):ttk.Label(parent,text=text,style='Muted.TLabel').grid(row=row,column=col,sticky='w',padx=(4,0) if col==1 else (0,0),pady=(9,3))
    def set_notes(self,text):self.notes.configure(state='normal');self.notes.delete('1.0','end');self.notes.insert('1.0',text);self.notes.configure(state='disabled')
    def mode_changed(self,_event=None):
        state='normal' if self.format.get()=='jpeg' else 'disabled'
        for widget in (self.qmin_entry,self.qmax_entry,self.matte_entry,self.matte_button):widget.configure(state=state)
    def changed(self,*_):self.generation+=1;self.clear_preview();self.status.set('Settings changed. Generate a fresh verified preview.')
    def clear_preview(self):
        self.preview=None;self.preview_source=None;self.photo=None;self.image_label.configure(image='',text='No current encoded preview');self.summary.set('No verified preview yet');self.size_text.set('—');self.dim_text.set('—');self.quality_text.set('—');self.save_button.configure(state='disabled')
    def browse(self):
        if self.worker and self.worker.is_alive():return
        path=filedialog.askopenfilename(parent=self.root,title='Select local image',filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff'),('All files','*')]);
        if path:self.source=Path(path);self.filename.set(self.source.name);self.generation+=1;self.clear_preview();self.status.set('Image selected. Set desired target and calculate preview.')
    def pick_color(self):
        import re
        current=self.matte.get()
        _,color=colorchooser.askcolor(initialcolor=current if re.fullmatch(r'#[0-9a-fA-F]{6}',current) else '#ffffff',parent=self.root,title='JPEG transparency matte')
        if color:self.matte.set(color)
    def options(self):
        fmt=self.format.get();target=int(float(self.target.get())*1024)
        qmin=int(self.qmin.get()) if fmt=='jpeg' else 35;qmax=int(self.qmax.get()) if fmt=='jpeg' else 95
        options=core.Options(fmt,target,int(self.max_width.get()),int(self.max_height.get()),qmin,qmax,self.matte.get().strip() or None if fmt=='jpeg' else None,self.keep_dims.get(),self.keep_meta.get());core.validate(options);return options
    def start(self):
        if self.worker and self.worker.is_alive():return
        if self.source is None:messagebox.showinfo('Choose image','Select a local source image first.',parent=self.root);return
        try:options=self.options();core.source_stat(self.source)
        except (ValueError,OverflowError,OSError,core.BudgetError) as err:messagebox.showwarning('Check settings',str(err),parent=self.root);return
        if options.keep_metadata and not messagebox.askyesno('Keep source metadata?','Supported EXIF, ICC and DPI may be retained, including private location or device details. Continue with metadata preservation?',parent=self.root):return
        source=self.source;generation=self.generation;self.clear_preview();self.cancel=threading.Event();self.progress.start(14);self.preview_button.configure(state='disabled');self.browse_button.configure(state='disabled');self.cancel_button.configure(state='normal');self.status.set('Encoding and verifying actual byte sizes locally…');self.set_notes('Working within the selected pixel and quality limits.')
        def work():
            try:r=core.run_worker(source,options,self.cancel);self.events.put(('done',(source,generation,r)))
            except core.Cancelled:self.events.put(('cancelled',None))
            except (core.BudgetError,ValueError,OSError) as exc:self.events.put(('error',str(exc)))
        self.worker=threading.Thread(target=work,daemon=False);self.worker.start()
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait();self.progress.stop();self.preview_button.configure(state='normal');self.browse_button.configure(state='normal');self.cancel_button.configure(state='disabled')
                if kind=='done':
                    source,generation,result=data
                    if generation==self.generation and not self.closing:self.preview_source=source;self.preview=result;self.render();self.status.set('Verified preview ready. Save a new file if you approve the result.')
                    else:self.status.set('Settings changed during processing; calculate a fresh preview.')
                elif kind=='cancelled':self.status.set('Cancelled. No output file created.')
                else:self.status.set('Preview failed.');self.set_notes(data)
        except queue.Empty:pass
        if self.closing and not (self.worker and self.worker.is_alive()):self.root.destroy();return
        self.root.after(85,self.poll)
    def render(self):
        r=self.preview.report;self.summary.set(f"Within target · {r['output_bytes']:,} / {r['target_bytes']:,} bytes")
        self.size_text.set(f"{r['output_bytes']/1024:.1f} KiB");self.dim_text.set(f"{r['output_dimensions'][0]} × {r['output_dimensions'][1]}");self.quality_text.set(str(r['jpeg_quality']) if r['jpeg_quality'] is not None else 'Lossless PNG')
        self.set_notes(f"Source: {r['source_bytes']/1024:.1f} KiB • {r['oriented_dimensions'][0]} × {r['oriented_dimensions'][1]} • {r['encodes']} encodes\n"+'\n'.join(r['notes'])+f"\nMetadata: {r['metadata_policy']}")
        try:
            from PIL import Image,ImageTk
            with Image.open(io.BytesIO(self.preview.data)) as image:
                display=image.convert('RGBA');display.thumbnail((530,300),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(display)
            self.image_label.configure(image=self.photo,text='')
        except (ImportError,OSError,ValueError,tk.TclError):self.image_label.configure(image='',text='Encoded bytes verified; thumbnail display unavailable.')
        self.save_button.configure(state='normal')
    def save(self):
        if not self.preview or not self.preview_source:return
        ext='.jpg' if self.preview.report['format']=='jpeg' else '.png';path=filedialog.asksaveasfilename(parent=self.root,defaultextension=ext,initialfile=self.preview_source.stem+'-budget'+ext,filetypes=[('JPEG','*.jpg *.jpeg')] if ext=='.jpg' else [('PNG','*.png')]);
        if not path:return
        try:core.save_new(self.preview_source,Path(path),self.preview);self.status.set(f"Saved exact verified bytes: {self.preview.report['output_bytes']:,}. Original unchanged.")
        except (core.BudgetError,OSError) as exc:messagebox.showerror('Could not save',str(exc),parent=self.root)
    def stop(self):
        if self.cancel:self.cancel.set();self.cancel_button.configure(state='disabled');self.status.set('Cancelling image worker…')
    def close(self):
        if self.worker and self.worker.is_alive():self.closing=True;self.stop()
        else:self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()

if __name__=='__main__':main()
