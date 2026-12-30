"""Native interface for FileSplitProof."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog
from pathlib import Path
import threading,queue,json
import filesplitproof as core
BG='#111b28';PANEL='#1f2e3b';FG='#ecf4fa';MUTED='#9aafc1';ACCENT='#71d9b7'
class App:
    def __init__(self,root):
        self.root=root;root.title('FileSplitProof');root.geometry('870x660');root.minsize(720,550);root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.close)
        self.mode=tk.StringVar(value='split');self.first=tk.StringVar();self.second=tk.StringVar();self.output=tk.StringVar();self.size=tk.StringVar(value='104857600');self.status=tk.StringVar(value='Select files and an unused output path.');self.thread=None;self.cancel=None;self.events=queue.Queue()
        s=ttk.Style(root);s.theme_use('clam');s.configure('.',font=('Segoe UI',10),background=BG,foreground=FG)
        s.configure('Title.TLabel',foreground=ACCENT,font=('Segoe UI',25,'bold'));s.configure('Muted.TLabel',foreground=MUTED);s.configure('Card.TFrame',background=PANEL)
        s.configure('TButton',background='#34546a',foreground=FG,padding=(11,6));s.map('TButton',background=[('active','#50748a')]);s.configure('Primary.TButton',background=ACCENT,foreground=BG)
        s.configure('TEntry',fieldbackground=PANEL,foreground=FG);s.configure('TRadiobutton',background=PANEL,foreground=FG)
        body=ttk.Frame(root,padding=20);body.pack(fill='both',expand=True)
        ttk.Label(body,text='FILESPLITPROOF',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Transport large files  •  SHA-256 verified rejoin  •  Originals untouched',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        panel=ttk.Frame(body,padding=12,style='Card.TFrame');panel.pack(fill='x');panel.columnconfigure(1,weight=1)
        ttk.Radiobutton(panel,text='Split',variable=self.mode,value='split',command=self.mode_changed).grid(row=0,column=0,sticky='w')
        ttk.Radiobutton(panel,text='Rejoin',variable=self.mode,value='rejoin',command=self.mode_changed).grid(row=0,column=1,sticky='w')
        self.labels=[];self.entries=[];self.browse=[]
        for i,var in enumerate((self.first,self.second,self.output,self.size),1):
            label=ttk.Label(panel,text='',background=PANEL);label.grid(row=i,column=0,sticky='w',pady=6);self.labels.append(label)
            entry=ttk.Entry(panel,textvariable=var);entry.grid(row=i,column=1,sticky='ew',padx=8,pady=4);self.entries.append(entry)
            if i<4:
                b=ttk.Button(panel,text='Browse…',command=lambda j=i:self.choose(j));b.grid(row=i,column=2);self.browse.append(b)
        actions=ttk.Frame(body);actions.pack(fill='x',pady=12)
        self.run_button=ttk.Button(actions,text='Start',style='Primary.TButton',command=self.run);self.run_button.pack(side='left')
        self.cancel_button=ttk.Button(actions,text='Cancel',command=self.stop,state='disabled');self.cancel_button.pack(side='left',padx=8)
        self.progress=ttk.Progressbar(actions,maximum=100);self.progress.pack(side='left',fill='x',expand=True,padx=12)
        self.log=tk.Text(body,wrap='word',background=PANEL,foreground=FG,relief='flat',font=('Consolas',10),padx=12,pady=10);self.log.pack(fill='both',expand=True);self.log.configure(state='disabled')
        ttk.Label(body,text='Use stable trusted folders. A checksum match is not authentication. Failed operations may leave a new empty directory or uncertain partial output; originals are never removed.',style='Muted.TLabel',wraplength=790).pack(anchor='w',pady=(10,4));ttk.Label(body,textvariable=self.status,style='Muted.TLabel',wraplength=790).pack(anchor='w')
        self.mode_changed();root.after(80,self.poll)
    def mode_changed(self):
        if self.thread:return
        split=self.mode.get()=='split';labels=('Source file','New output directory','Not used','Exact part bytes') if split else ('Manifest JSON','Parts directory','New output file','Not used')
        for label,text in zip(self.labels,labels):label.configure(text=text)
        self.entries[2].configure(state='disabled' if split else 'normal');self.browse[2].configure(state='disabled' if split else 'normal');self.entries[3].configure(state='normal' if split else 'disabled')
        self.first.set('');self.second.set('');self.output.set('')
    def choose(self,i):
        if i==1:
            val=filedialog.askopenfilename()
            if val:self.first.set(val)
        elif i==2:
            val=filedialog.askdirectory()
            if val and self.mode.get()=='split':
                name=simpledialog.askstring('New directory','Name of new output directory:',parent=self.root)
                if name and Path(name).name==name and name not in ('.','..'):self.second.set(str(Path(val)/name))
            elif val:self.second.set(val)
        else:
            val=filedialog.asksaveasfilename()
            if val:self.output.set(val)
    def show(self,text):
        self.log.configure(state='normal');self.log.delete('1.0','end');self.log.insert('1.0',text);self.log.configure(state='disabled')
    def run(self):
        if self.thread:return
        mode=self.mode.get();a,b,c=self.first.get(),self.second.get(),self.output.get()
        if not a or not b or (mode=='rejoin' and not c):self.status.set('Select all required paths.');return
        try:size=int(self.size.get()) if mode=='split' else None
        except ValueError:self.status.set('Part size must be an integer byte count.');return
        self.cancel=threading.Event();self.progress['value']=0;self.show('Working locally…')
        def work():
            try:
                progress=lambda x,y:self.events.put(('progress',(x,y)))
                result=core.split(a,b,size,self.cancel,progress) if mode=='split' else core.rejoin(a,b,c,self.cancel,progress)
                self.events.put(('done',result))
            except (OSError,core.SplitError) as e:self.events.put(('error',str(e) if isinstance(e,core.SplitError) else 'Unable to read or create selected path (existing outputs are never overwritten).'))
        self.thread=threading.Thread(target=work,daemon=False);self.thread.start();self.run_button.configure(state='disabled');self.cancel_button.configure(state='normal')
    def stop(self):
        if self.cancel:self.cancel.set()
    def poll(self):
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=='progress':x,y=data;self.progress['value']=100*x/max(y,1);self.status.set(f'Processed {x:,} / {y:,} bytes…')
            else:
                self.thread=None;self.run_button.configure(state='normal');self.cancel_button.configure(state='disabled')
                if kind=='error':self.status.set(data);self.show(data)
                else:self.progress['value']=100;self.status.set('Operation complete.');self.show(json.dumps(data,indent=2))
        self.root.after(80,self.poll)
    def close(self):
        if self.thread:self.stop();self.status.set('Cancelling; close again after cleanup.');return
        self.root.destroy()
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
