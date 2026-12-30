"""Native Tk desktop search UI. No automatic scanning."""
import sys,threading
from queue import Queue,Empty
from .core import Limits,search,export_new,clean_display

def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
        root=tk.Tk()
    except (ImportError,RuntimeError) as exc:print('Tk unavailable; use CLI.',file=sys.stderr);return 2
    except Exception:print('No graphical display; use CLI.',file=sys.stderr);return 2
    def tr(en,ru):return ru if language=='ru' else en
    bg,card,border,fg,muted,accent,amber='#111b28','#1d2b3d','#33475d','#f1f5ff','#b3c2d7','#9bdddb','#f0c47e'
    root.title('TextSearchDesk • 0.1.0');root.geometry('1040x740');root.minsize(800,590);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2e405b',foreground=fg,padding=(11,6),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#405e7e'),('disabled','#273143')],foreground=[('disabled','#8290a4')]);style.configure('Accent.TButton',background=accent,foreground='#15334d',bordercolor=accent);style.map('Accent.TButton',background=[('active','#b0ecea'),('disabled','#3d5065')],foreground=[('disabled','#929fb2')]);style.configure('TEntry',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=7);style.configure('TCheckbutton',background=card,foreground=fg);style.map('TCheckbutton',background=[('active',card)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=29,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e50',foreground=muted,borderwidth=0,padding=7,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e60',background=accent,borderwidth=0)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor=kw.pop('anchor','w'),**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=14);shell.pack(fill='both',expand=True)
    label(shell,'TEXTSEARCHDESK',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w')
    label(shell,tr('Find text in local files','Найдите текст в локальных файлах'),bg=bg,font=('Segoe UI',24,'bold')).pack(anchor='w',pady=(4,2))
    label(shell,tr('Explicit folder · literal search · no persistent index or uploads','Выбранная папка · буквальный поиск · без индекса и отправки'),bg=bg,fg=muted).pack(anchor='w',pady=(0,12))
    controls=panel(shell);controls.pack(fill='x',pady=(0,12));controls.columnconfigure(0,weight=1)
    label(controls,tr('SELECTED FOLDER','ВЫБРАННАЯ ПАПКА'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=14,pady=(10,3))
    folder=tk.StringVar();folder_entry=ttk.Entry(controls,textvariable=folder);folder_entry.grid(row=1,column=0,sticky='ew',padx=(14,4))
    browse=ttk.Button(controls,text=tr('Browse','Выбрать'),command=lambda:pick());browse.grid(row=1,column=1,padx=(4,14))
    label(controls,tr('LITERAL QUERY','БУКВАЛЬНЫЙ ЗАПРОС'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=2,column=0,sticky='w',padx=14,pady=(11,3))
    query=tk.StringVar();query_entry=ttk.Entry(controls,textvariable=query);query_entry.grid(row=3,column=0,columnspan=2,sticky='ew',padx=14)
    options=tk.Frame(controls,bg=card);options.grid(row=4,column=0,columnspan=2,sticky='ew',padx=14,pady=8)
    ignore=tk.BooleanVar();snippets=tk.BooleanVar()
    case_box=ttk.Checkbutton(options,text=tr('Ignore case','Без учёта регистра'),variable=ignore);case_box.pack(side='left')
    snip_box=ttk.Checkbutton(options,text=tr('Show local snippets (may contain sensitive text)','Локальные фрагменты (могут содержать личное)'),variable=snippets);snip_box.pack(side='left',padx=12)
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=5,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,8))
    go=ttk.Button(toolbar,text=tr('Search','Поиск'),style='Accent.TButton',command=lambda:start());go.pack(side='left')
    stop=ttk.Button(toolbar,text=tr('Stop','Стоп'),state='disabled',command=lambda:cancel.set());stop.pack(side='left',padx=8)
    save=ttk.Button(toolbar,text=tr('Export metadata','Экспорт метаданных'),state='disabled',command=lambda:export());save.pack(side='right')
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=6,column=0,columnspan=2,sticky='w',padx=14,pady=(0,3))
    summary=label(controls,tr('Limits: 1 MiB/file · 32 MiB/scan · 500 matching lines · 20,000 entries','Лимиты: 1 МиБ/файл · 32 МиБ/поиск · 500 строк · 20 000 объектов'),fg=muted,wraplength=950,justify='left');summary.grid(row=7,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,5))
    progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=8,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,10))
    body=panel(shell);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=1);body.rowconfigure(1,weight=1)
    label(body,tr('MATCHING LINES','НАЙДЕННЫЕ СТРОКИ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=12,pady=9)
    tree=ttk.Treeview(body,columns=('path','line','preview'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('path',tr('Relative file','Относительный файл'),350,True),('line',tr('Line','Строка'),75,False),('preview',tr('Local excerpt (optional)','Фрагмент (необязательно)'),500,True)]:
        tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    ys=ttk.Scrollbar(body,orient='vertical',command=tree.yview);xs=ttk.Scrollbar(body,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);tree.grid(row=1,column=0,sticky='nsew',padx=(12,0));ys.grid(row=1,column=1,sticky='ns',padx=(0,10));xs.grid(row=2,column=0,sticky='ew',padx=(12,0),pady=(0,9))
    label(shell,tr('Exports omit query and text, but relative filenames may still be sensitive. Review before sharing.','В экспорте нет запроса и текста, но имена файлов могут быть личными. Проверьте перед отправкой.'),bg=bg,fg=amber,wraplength=960,justify='left').pack(fill='x',pady=(8,0))
    events=Queue();cancel=threading.Event();active=False;current=None
    def pick():
        v=filedialog.askdirectory(parent=root,mustexist=True)
        if v:folder.set(v)
    def busy(on):
        nonlocal active
        active=on
        for w in (folder_entry,browse,query_entry,case_box,snip_box,go):w.configure(state='disabled' if on else 'normal')
        stop.configure(state='normal' if on else 'disabled')
        save.configure(state='normal' if not on and current else 'disabled')
        if on:progress.start(12)
        else:progress.stop()
    def start():
        nonlocal current
        if active:return
        if not folder.get().strip() or not query.get():
            messagebox.showwarning('TextSearchDesk',tr('Select a folder and enter a query.','Выберите папку и введите запрос.'),parent=root);return
        args=(folder.get(),query.get(),ignore.get(),snippets.get(),Limits(),cancel);current=None;cancel.clear();tree.delete(*tree.get_children());busy(True);status.configure(text=tr('SEARCHING','ПОИСК'));summary.configure(text=tr('Reading eligible files only…','Чтение подходящих файлов…'))
        def worker():
            try:events.put(('ok',search(*args)))
            except Exception as e:events.put(('error',clean_display(str(e))))
        threading.Thread(target=worker,daemon=True).start()
    def poll():
        nonlocal current
        try:
            kind,value=events.get_nowait()
            if kind=='ok':
                current=value
                for m in value.results:tree.insert('', 'end',values=(m.path,m.line,m.snippet or ''))
                labels={'complete':tr('COMPLETE','ГОТОВО'),'cancelled':tr('CANCELLED','ОСТАНОВЛЕНО'),'row_limit':tr('ROW LIMIT','ЛИМИТ СТРОК'),'entry_limit':tr('ENTRY LIMIT','ЛИМИТ ОБЪЕКТОВ'),'byte_limit':tr('BYTE LIMIT','ЛИМИТ БАЙТОВ')}
                status.configure(text=labels[value.stop])
                summary.configure(text=f'{tr("Matches","Совпадения")}: {len(value.results)}  ·  {tr("Text files","Файлы")}: {value.scanned}  ·  {value.bytes_read:,} {tr("bytes","байт")}  ·  {tr("Skipped","Пропущено")}: {sum(value.skip.values())}')
            else:status.configure(text=tr('ERROR','ОШИБКА'));summary.configure(text=value)
            busy(False)
        except Empty:pass
        root.after(100,poll)
    def export():
        if not current:return
        p=filedialog.asksaveasfilename(parent=root,defaultextension='.json',filetypes=[('JSON','*.json')])
        if p:
            try:export_new(current,p)
            except OSError as e:messagebox.showerror('TextSearchDesk',clean_display(str(e)),parent=root)
    root.bind('<Return>',lambda e:start());root.protocol('WM_DELETE_WINDOW',lambda:(cancel.set(),root.destroy()));query_entry.focus_set();root.after(100,poll);root.mainloop();return 0
