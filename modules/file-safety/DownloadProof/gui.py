"""Native local checksum verification desktop UI."""
import tkinter as tk
from tkinter import ttk,filedialog
from pathlib import Path
import threading,queue,json
import downloadproof as core
BG='#111b28';PANEL='#1f2e3b';FG='#ecf4fa';MUTED='#9aafc1';ACCENT='#71d9b7'
class App:
    def __init__(self,root):
        self.root=root;root.title('DownloadProof');root.geometry('940x730');root.minsize(760,640);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.paths=[];self.manifest=None;self.report=None;self.thread=None;self.cancel=None;self.events=queue.Queue()
        self.files=tk.StringVar(value='No files selected');self.manifest_name=tk.StringVar(value='No manifest selected');self.mode=tk.StringVar(value='paste');self.digest=tk.StringVar();self.algorithm=tk.StringVar(value='auto');self.size=tk.StringVar();self.names=tk.BooleanVar(value=False);self.status=tk.StringVar(value='Choose local files and a trusted expected checksum.')
        s=ttk.Style(root);s.theme_use('clam');s.configure('.',font=('Segoe UI',10),background=BG,foreground=FG)
        s.configure('Title.TLabel',foreground=ACCENT,font=('Segoe UI',25,'bold'));s.configure('Muted.TLabel',foreground=MUTED);s.configure('Card.TFrame',background=PANEL);s.configure('Card.TLabel',background=PANEL)
        s.configure('TButton',background='#34546a',foreground=FG,padding=(11,6));s.map('TButton',background=[('active','#50748a')]);s.configure('Primary.TButton',background=ACCENT,foreground=BG)
        s.configure('TEntry',fieldbackground=BG,foreground=FG);s.configure('TCombobox',fieldbackground=BG,foreground=FG);s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',FG)])
        for style in ('TRadiobutton','TCheckbutton'):s.configure(style,background=PANEL,foreground=FG);s.map(style,background=[('active',PANEL)])
        body=ttk.Frame(root,padding=20);body.pack(fill='both',expand=True)
        ttk.Label(body,text='DOWNLOADPROOF',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Verify bytes locally  •  SHA-256 / SHA-512  •  No automatic execution',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        panel=ttk.Frame(body,style='Card.TFrame',padding=12);panel.pack(fill='x');panel.columnconfigure(1,weight=1)
        self.pick=ttk.Button(panel,text='Choose downloaded files…',command=self.choose);self.pick.grid(row=0,column=0,pady=4,sticky='w')
        ttk.Label(panel,textvariable=self.files,style='Card.TLabel',wraplength=530).grid(row=0,column=1,columnspan=3,sticky='w',padx=8)
        ttk.Radiobutton(panel,text='Paste expected checksum (one file)',variable=self.mode,value='paste',command=self.invalidate).grid(row=1,column=0,columnspan=3,sticky='w',pady=(8,0))
        ttk.Entry(panel,textvariable=self.digest).grid(row=2,column=0,columnspan=4,sticky='ew',pady=4)
        ttk.Label(panel,text='Expected bytes (optional)',style='Card.TLabel').grid(row=3,column=0,sticky='w')
        ttk.Entry(panel,textvariable=self.size,width=20).grid(row=3,column=1,sticky='w',pady=4)
        ttk.Radiobutton(panel,text='Use local checksum manifest',variable=self.mode,value='manifest',command=self.invalidate).grid(row=4,column=0,columnspan=3,sticky='w',pady=(8,0))
        self.pick_manifest=ttk.Button(panel,text='Choose manifest…',command=self.choose_manifest);self.pick_manifest.grid(row=5,column=0,sticky='w',pady=4)
        ttk.Label(panel,textvariable=self.manifest_name,style='Card.TLabel').grid(row=5,column=1,columnspan=3,sticky='w')
        ttk.Label(panel,text='Algorithm',style='Card.TLabel').grid(row=6,column=0,sticky='w')
        ttk.Combobox(panel,textvariable=self.algorithm,values=('auto',*core.ALGORITHMS),state='readonly',width=14).grid(row=6,column=1,sticky='w')
        ttk.Checkbutton(panel,text='Include basenames in report',variable=self.names,command=self.invalidate).grid(row=7,column=0,columnspan=3,sticky='w',pady=(8,0))
        for var in [self.digest,self.size,self.algorithm]:var.trace_add('write',lambda *_:self.invalidate())
        actions=ttk.Frame(body);actions.pack(fill='x',pady=10)
        self.run_button=ttk.Button(actions,text='Verify selected files',style='Primary.TButton',command=self.run);self.run_button.pack(side='left')
        self.cancel_button=ttk.Button(actions,text='Cancel',command=self.stop,state='disabled');self.cancel_button.pack(side='left',padx=6)
        self.save_button=ttk.Button(actions,text='Save new JSON report…',command=self.save,state='disabled');self.save_button.pack(side='right')
        self.output=tk.Text(body,wrap='word',background=PANEL,foreground=FG,relief='flat',font=('Consolas',10),padx=12,pady=10,height=10);self.output.pack(fill='both',expand=True);self.output.configure(state='disabled')
        ttk.Label(body,text=core.NOTICE,style='Muted.TLabel',wraplength=880).pack(anchor='w',pady=(10,4));ttk.Label(body,textvariable=self.status,style='Muted.TLabel',wraplength=880).pack(anchor='w')
        root.after(80,self.poll)
    def show(self,text):
        self.output.configure(state='normal');self.output.delete('1.0','end');self.output.insert('1.0',text);self.output.configure(state='disabled')
    def invalidate(self):
        self.report=None
        if hasattr(self,'save_button'):self.save_button.configure(state='disabled');self.show('Ready to verify.')
    def choose(self):
        paths=filedialog.askopenfilenames()
        if paths:self.paths=list(map(Path,paths));self.files.set(f'{len(paths)} selected file(s)');self.invalidate()
    def choose_manifest(self):
        path=filedialog.askopenfilename()
        if path:self.manifest=Path(path);self.manifest_name.set(self.manifest.name);self.mode.set('manifest');self.invalidate()
    def run(self):
        if self.thread:return
        self.invalidate()
        try:
            if not self.paths:raise core.ProofError('Choose files.')
            if self.mode.get()=='paste':
                if len(self.paths)!=1:raise core.ProofError('Pasted checksum requires one file.')
                try:size=int(self.size.get()) if self.size.get().strip() else None
                except ValueError:raise core.ProofError('Expected size must be an integer byte count.')
                ref=core.expected(self.digest.get(),self.algorithm.get(),size);records=None;manifest=None
            else:
                if not self.manifest:raise core.ProofError('Choose a manifest.')
                manifest=self.manifest;ref=None
        except core.ProofError as e:self.status.set(str(e));return
        paths=self.paths.copy();algorithm=self.algorithm.get();names=self.names.get();self.cancel=threading.Event()
        self.generation=(tuple(paths),self.mode.get(),self.digest.get(),self.size.get(),algorithm,names,self.manifest)
        def work():
            try:
                records=core.parse_manifest(manifest) if manifest else None
                data=core.report_files(paths,ref,records,algorithm,names,lambda i,x,y:self.events.put(('progress',(i,x,y))),self.cancel)
                self.events.put(('done',data))
            except core.ProofError as e:self.events.put(('error',str(e)))
        self.thread=threading.Thread(target=work,daemon=True);self.thread.start()
        self.run_button.configure(state='disabled');self.pick.configure(state='disabled');self.pick_manifest.configure(state='disabled');self.cancel_button.configure(state='normal')
    def stop(self):
        if self.cancel:self.cancel.set()
    def poll(self):
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=='progress':i,x,y=data;self.status.set(f'File {i}: {x:,} / {y:,} bytes…')
            else:
                self.thread=None
                for b in (self.run_button,self.pick,self.pick_manifest):b.configure(state='normal')
                self.cancel_button.configure(state='disabled')
                if kind=='error':self.status.set(data)
                elif self.generation!=(tuple(self.paths),self.mode.get(),self.digest.get(),self.size.get(),self.algorithm.get(),self.names.get(),self.manifest):self.status.set('Options changed; compare again.')
                else:self.report=data;self.show(json.dumps(data,indent=2));self.save_button.configure(state='normal');self.status.set('Verification complete.')
        self.root.after(80,self.poll)
    def save(self):
        if self.report:
            path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON report','*.json')])
            if path:
                try:core.save_report(self.report,path);self.status.set('New report saved.')
                except OSError:self.status.set('Cannot create report; existing files are not overwritten.')
    def close(self):self.stop();self.root.destroy()
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
