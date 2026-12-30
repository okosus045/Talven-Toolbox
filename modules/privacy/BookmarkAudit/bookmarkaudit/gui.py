"""Native bookmark-audit UI. HTML is parsed, never rendered, and links never launch."""
import sys,threading
from queue import Queue,Empty
from .core import audit_file,export_new,terminal_text
def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
        root=tk.Tk()
    except Exception:print('No Tk graphical display; use CLI.',file=sys.stderr);return 2
    def tr(en,ru):return ru if language=='ru' else en
    bg,card,border,fg,muted,accent,amber='#111b28','#1d2b3d','#33475d','#f1f5ff','#b3c2d7','#9bdddb','#f0c47e'
    root.title('BookmarkAudit • 0.1.0');root.geometry('1110x750');root.minsize(890,650);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2e405b',foreground=fg,padding=(11,6),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#405e7e'),('disabled','#273143')],foreground=[('disabled','#8290a4')]);style.configure('Accent.TButton',background=accent,foreground='#15334d',bordercolor=accent);style.map('Accent.TButton',background=[('active','#b0ecea'),('disabled','#3d5065')],foreground=[('disabled','#929fb2')]);style.configure('TEntry',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=7);style.configure('TCheckbutton',background=card,foreground=fg);style.map('TCheckbutton',background=[('active',card)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=29,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e50',foreground=muted,borderwidth=0,padding=7,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e60',background=accent,borderwidth=0)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor=kw.pop('anchor','w'),**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=14);shell.pack(fill='both',expand=True)
    label(shell,'BOOKMARKAUDIT',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w')
    label(shell,tr('Understand your exported bookmarks','Разберите экспорт закладок'),bg=bg,font=('Segoe UI',24,'bold')).pack(anchor='w',pady=(4,2))
    label(shell,tr('Local exported HTML only · no page rendering · no URL requests','Только локальный HTML-экспорт · без отображения страниц и сетевых запросов'),bg=bg,fg=muted).pack(anchor='w',pady=(0,12))
    controls=panel(shell);controls.pack(fill='x',pady=(0,12));controls.columnconfigure(0,weight=1)
    label(controls,tr('EXPORTED NETSCAPE HTML FILE','ЭКСПОРТИРОВАННЫЙ ФАЙЛ NETSCAPE HTML'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=14,pady=(10,3))
    selected=tk.StringVar();entry=ttk.Entry(controls,textvariable=selected);entry.grid(row=1,column=0,sticky='ew',padx=(14,4))
    browse=ttk.Button(controls,text=tr('Browse','Выбрать'),command=lambda:pick());browse.grid(row=1,column=1,padx=(4,14))
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=2,column=0,columnspan=2,sticky='ew',padx=14,pady=10)
    go=ttk.Button(toolbar,text=tr('Audit','Проверить'),style='Accent.TButton',command=lambda:start());go.pack(side='left')
    stop=ttk.Button(toolbar,text=tr('Stop','Стоп'),state='disabled',command=lambda:cancel.set());stop.pack(side='left',padx=8)
    reveal=tk.BooleanVar(value=False);dupes=tk.BooleanVar(value=False);hintsonly=tk.BooleanVar(value=False)
    ttk.Checkbutton(toolbar,text=tr('Reveal private rows','Показать личные записи'),variable=reveal,command=lambda:render()).pack(side='left',padx=(5,8))
    ttk.Checkbutton(toolbar,text=tr('Duplicates only','Только дубли'),variable=dupes,command=lambda:render()).pack(side='left')
    ttk.Checkbutton(toolbar,text=tr('Hints only','Только признаки'),variable=hintsonly,command=lambda:render()).pack(side='left',padx=8)
    save=ttk.Button(toolbar,text=tr('Export aggregate report','Экспорт сводки'),command=lambda:export(),state='disabled');save.pack(side='right')
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=3,column=0,columnspan=2,sticky='w',padx=14,pady=(0,3))
    summary=label(controls,tr('Limits: 4 MiB · 5,000 bookmarks · 64 folder blocks deep','Лимиты: 4 МиБ · 5000 закладок · 64 уровня блоков папок'),fg=muted,wraplength=1000,justify='left');summary.grid(row=4,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,5))
    progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=5,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,10))
    metrics=panel(shell);metrics.pack(fill='x',pady=(0,11));values=[]
    for col,text in enumerate((tr('BOOKMARKS','ЗАКЛАДКИ'),tr('FOLDERS','ПАПКИ'),tr('DUPLICATE GROUPS','ГРУППЫ ДУБЛЕЙ'),tr('ROWS WITH HINTS','СТРОКИ С ПРИЗНАКАМИ'))):
        metrics.columnconfigure(col,weight=1);label(metrics,text,fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=col,sticky='w',padx=14,pady=(10,2));v=label(metrics,'—',fg=accent,font=('Segoe UI',19,'bold'));v.grid(row=1,column=col,sticky='w',padx=14,pady=(0,10));values.append(v)
    body=panel(shell);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=1);body.rowconfigure(1,weight=1)
    table_label=label(body,tr('PRIVATE DETAILS HIDDEN','ЛИЧНЫЕ ЗАПИСИ СКРЫТЫ'),fg=muted,font=('Segoe UI',9,'bold'));table_label.grid(row=0,column=0,sticky='w',padx=12,pady=9)
    tree=ttk.Treeview(body,columns=('title','folder','url','dup','hints'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('title',tr('Title','Заголовок'),205,True),('folder',tr('Folder','Папка'),165,True),('url','URL',320,True),('dup',tr('Group','Группа'),65,False),('hints',tr('Structural hints','Признаки'),240,True)]:
        tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    ys=ttk.Scrollbar(body,orient='vertical',command=tree.yview);xs=ttk.Scrollbar(body,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);tree.grid(row=1,column=0,sticky='nsew',padx=(12,0));ys.grid(row=1,column=1,sticky='ns',padx=(0,10));xs.grid(row=2,column=0,sticky='ew',padx=(12,0),pady=(0,9))
    label(shell,tr('Structure hints are not safety verdicts. Export always omits URLs, titles, folder names and file paths.','Признаки структуры не доказывают опасность. Экспорт всегда без URL, заголовков, названий папок и путей.'),bg=bg,fg=amber,wraplength=1040,justify='left').pack(fill='x',pady=(8,0))
    events=Queue();cancel=threading.Event();active=False;current=None
    def busy(on):
        nonlocal active
        active=on
        for w in (entry,browse,go):w.configure(state='disabled' if on else 'normal')
        stop.configure(state='normal' if on else 'disabled');save.configure(state='normal' if not on and current else 'disabled')
        if on:progress.start(12)
        else:progress.stop()
    def pick():
        p=filedialog.askopenfilename(parent=root,filetypes=[('Bookmark HTML','*.html *.htm'),('All files','*')])
        if p:selected.set(p)
    def render():
        tree.delete(*tree.get_children())
        if not current:return
        report=current.report()
        for v,n in zip(values,(report['bookmark_count'],report['folder_count'],report['duplicate_url_groups'],sum(bool(b.hints) for b in current.bookmarks))):v.configure(text=str(n))
        summary.configure(text=f'{tr("Unique titles","Уникальные заголовки")}: {report["unique_nonempty_titles"]}  ·  {tr("Missing titles","Без заголовка")}: {report["missing_titles"]}  ·  {tr("Extra duplicate rows","Лишние дубли")}: {report["duplicate_url_extra_rows"]}  ·  {tr("Skipped / malformed","Пропущено/ошибки")}: {sum(report["skipped"].values())}  ·  {tr("Structure hints","Признаки")}: '+', '.join(f'{k}={v}' for k,v in report['structure_hints'].items()))
        if not reveal.get():table_label.configure(text=tr('PRIVATE DETAILS HIDDEN','ЛИЧНЫЕ ЗАПИСИ СКРЫТЫ'));return
        table_label.configure(text=tr('LOCAL PRIVATE DETAILS · NEVER OPENED','ЛИЧНЫЕ ЗАПИСИ · ССЫЛКИ НЕ ОТКРЫВАЮТСЯ'));counts=current.duplicate_counts
        for b in current.bookmarks:
            n=counts[b.duplicate_key] if b.duplicate_key else 0
            if dupes.get() and n<2 or hintsonly.get() and not b.hints:continue
            tree.insert('','end',values=(terminal_text(b.title),terminal_text(' / '.join(b.folders)),terminal_text(b.url),str(n) if n>1 else '—',', '.join(b.hints)))
    def start():
        nonlocal current
        if active:return
        if not selected.get():messagebox.showwarning('BookmarkAudit',tr('Select an exported HTML file.','Выберите экспортированный HTML.'),parent=root);return
        p=selected.get();cancel.clear();current=None;reveal.set(False);tree.delete(*tree.get_children())
        for v in values:v.configure(text='—')
        busy(True);status.configure(text=tr('AUDITING','ПРОВЕРКА'));summary.configure(text=tr('Parsing selected data locally…','Локальный разбор выбранных данных…'))
        def task():
            try:events.put(('ok',audit_file(p,cancel)))
            except (OSError,ValueError) as e:events.put(('error',terminal_text(str(e))))
        threading.Thread(target=task,daemon=True).start()
    def poll():
        nonlocal current
        try:
            kind,value=events.get_nowait()
            if kind=='ok':current=value;status.configure(text=value.status.upper());render()
            else:status.configure(text=tr('ERROR','ОШИБКА'));summary.configure(text=value)
            busy(False)
        except Empty:pass
        root.after(100,poll)
    def export():
        if not current:return
        p=filedialog.asksaveasfilename(parent=root,defaultextension='.json',filetypes=[('JSON','*.json')])
        if p:
            try:export_new(current,p)
            except OSError as e:messagebox.showerror('BookmarkAudit',terminal_text(str(e)),parent=root)
    root.protocol('WM_DELETE_WINDOW',lambda:(cancel.set(),root.destroy()));root.after(100,poll);root.mainloop();return 0
