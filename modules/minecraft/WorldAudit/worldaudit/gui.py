"""Native desktop interface for one user-selected world folder."""
from __future__ import annotations
from pathlib import Path
from queue import Queue,Empty
import threading
import sys
from .core import Cancelled,audit_world
from .labels import CODES,LOCK,SEVERITY,format_report,issue_text


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber,red='#141c1a','#202d29','#354842','#edf6ef','#aec3b8','#88d3a2','#f1bf79','#f39a9a'
    root.title('WorldAudit • 0.1.0');root.geometry('1040x720');root.minsize(800,620);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam')
    style.configure('TButton',background='#30443c',foreground=fg,padding=(11,9),bordercolor=border,font=('Segoe UI',10,'bold'))
    style.map('TButton',background=[('active','#405e50'),('disabled','#24342d')],foreground=[('disabled','#788c7e')])
    style.configure('Accent.TButton',background=accent,foreground='#183d2c',bordercolor=accent);style.map('Accent.TButton',background=[('active','#a4e7b6'),('disabled','#385244')],foreground=[('disabled','#7d9a89')])
    style.configure('TEntry',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=6)
    style.configure('TSpinbox',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=4,arrowcolor=fg)
    style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=32,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#2b3d34',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#385e4c')],foreground=[('selected',fg)])
    style.configure('Horizontal.TProgressbar',troughcolor='#34483d',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12));label(mast,'WORLDAUDIT',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w');label(mast,tr('Check your Minecraft world structure','Проверьте структуру мира Minecraft'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2));label(mast,tr('Java Edition · read-only · bounded region headers · no repairs','Java Edition · только чтение · ограниченная проверка заголовков · без ремонта'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));controls.columnconfigure(0,weight=1)
    label(controls,tr('WORLD FOLDER · CLOSE MINECRAFT AND SERVER FIRST','ПАПКА МИРА · СНАЧАЛА ЗАКРОЙТЕ MINECRAFT И СЕРВЕР'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,columnspan=3,sticky='w',padx=14,pady=(10,4))
    world=ttk.Entry(controls);world.grid(row=1,column=0,sticky='ew',padx=(14,6),pady=(0,6))
    def browse():
        path=filedialog.askdirectory(title=tr('Choose one Java world folder','Выберите папку одного Java-мира'))
        if path:world.delete(0,'end');world.insert(0,path)
    browse_button=ttk.Button(controls,text=tr('Browse','Выбрать'),command=browse);browse_button.grid(row=1,column=1,sticky='ew',padx=(0,6),pady=(0,6))
    limit_box=tk.Frame(controls,bg=card);limit_box.grid(row=1,column=2,padx=(0,14),pady=(0,6));label(limit_box,tr('Region limit','Лимит регионов'),fg=muted,font=('Segoe UI',9)).pack(side='left',padx=(0,6));limit=tk.StringVar(value='512');limit_entry=ttk.Spinbox(limit_box,from_=1,to=10000,textvariable=limit,width=6);limit_entry.pack(side='left')
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=2,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,7))
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=3,column=0,columnspan=3,sticky='w',padx=14,pady=(0,3))
    message=label(controls,tr('Choose one closed Java world. The audit never writes to the world.','Выберите один закрытый Java-мир. Данные мира не изменяются.'),fg=muted,wraplength=950,justify='left');message.grid(row=4,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,4))
    progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=5,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,11))
    metrics=tk.Frame(shell,bg=bg);metrics.pack(fill='x',pady=(0,10));metric_labels=[]
    for i,title in enumerate([tr('REGIONS CHECKED','ПРОВЕРЕНО РЕГИОНОВ'),tr('CHUNK ENTRIES','ЗАПИСЕЙ ЧАНКОВ'),tr('ERRORS','ОШИБОК'),tr('WARNINGS','ПРЕДУПРЕЖДЕНИЙ')]):
        box=panel(metrics);box.grid(row=0,column=i,sticky='ew',padx=(0 if i==0 else 4,0));metrics.columnconfigure(i,weight=1)
        label(box,title,fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=10,pady=(8,0));value=label(box,'—',fg=red if i==2 else amber if i==3 else accent,font=('Segoe UI',18,'bold'));value.pack(anchor='w',padx=10,pady=(0,7));metric_labels.append(value)
    body=panel(shell);body.pack(fill='both',expand=True)
    label(body,tr('STRUCTURAL FINDINGS · UP TO 2,000 EXAMPLES','СТРУКТУРНЫЕ РЕЗУЛЬТАТЫ · ДО 2 000 ПРИМЕРОВ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=8)
    table=tk.Frame(body,bg=card);table.pack(fill='both',expand=True,padx=12,pady=(0,6));table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
    tree=ttk.Treeview(table,columns=('severity','file','chunk','finding'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('severity',tr('Level','Уровень'),115,False),('file',tr('Relative file','Файл'),240,True),('chunk',tr('Chunk X/Z','Чанк X/Z'),115,False),('finding',tr('Finding','Результат'),420,True)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('error',foreground=red);tree.tag_configure('warning',foreground=amber)
    yscroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);xscroll=ttk.Scrollbar(table,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set)
    tree.grid(row=0,column=0,sticky='nsew');yscroll.grid(row=0,column=1,sticky='ns');xscroll.grid(row=1,column=0,sticky='ew')
    detail=label(body,tr('Select a finding to view details. Chunk payloads are not decompressed.','Выберите результат для подробностей. Содержимое чанков не распаковывается.'),fg=muted,wraplength=920,justify='left');detail.pack(fill='x',padx=12,pady=(0,10))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(10,0));label(footer,tr('Reports contain only relative world paths; review before sharing.','В отчёте только относительные пути мира; проверьте перед отправкой.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')
    current=[];current_root=None;active=False;cancel_event=threading.Event();events=Queue()
    def populate(value):
        for item in tree.get_children():tree.delete(item)
        for i,issue in enumerate(value.issues):tree.insert('','end',iid=str(i),values=(SEVERITY[issue.severity][ru],issue.file,'—' if issue.chunk_x is None else f'{issue.chunk_x}, {issue.chunk_z}',CODES[issue.code][ru]),tags=(issue.severity,))
        for metric,val in zip(metric_labels,(value.regions_checked,value.chunks_allocated,value.severity_counts.get('error',0),value.severity_counts.get('warning',0))):metric.configure(text=str(val))
        message.configure(text=LOCK[value.lock_state][ru]+' · '+tr('Bytes read: ','Прочитано: ')+str(value.bytes_read)+' · '+tr('Found: ','Найдено: ')+str(value.regions_seen))
        status.configure(text=tr('INCOMPLETE','ПРОВЕРКА НЕПОЛНАЯ') if not value.complete else tr('STRUCTURAL ERRORS FOUND','НАЙДЕНЫ СТРУКТУРНЫЕ ОШИБКИ') if value.severity_counts.get('error',0) else tr('STRUCTURAL INSPECTION COMPLETE','ПРОВЕРКА СТРУКТУРЫ ЗАВЕРШЕНА'),fg=amber if not value.complete or value.severity_counts.get('error',0) else accent)
        detail.configure(text=tr('No structural findings in inspected headers. This does not verify world loading or chunk contents.','В проверенных заголовках нет структурных замечаний. Это не гарантирует загрузку мира или сохранность чанков.') if not value.issues else tr('Select a finding to view details.','Выберите результат для подробностей.'))
    def show_detail(_=None):
        if current and tree.selection():detail.configure(text=issue_text(current[0].issues[int(tree.selection()[0])],language))
    tree.bind('<<TreeviewSelect>>',show_detail)
    def finish():
        nonlocal active
        active=False;progress.stop();start_button.configure(state='normal');cancel_button.configure(state='disabled');browse_button.configure(state='normal');world.configure(state='normal');limit_entry.configure(state='normal')
    def poll():
        nonlocal current_root
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='progress':
                    if not cancel_event.is_set():message.configure(text=f'{data[1]}/{data[2]} · {data[0]}')
                else:
                    finish()
                    if kind=='report' and not cancel_event.is_set():
                        current[:]=[data[0]];current_root=data[1];populate(data[0]);save_button.configure(state='normal');copy_button.configure(state='normal')
                    elif kind in ('report','cancelled'):
                        status.configure(text=tr('CANCELLED','ОТМЕНЕНО'),fg=muted);message.configure(text=tr('Inspection stopped. No files modified.','Проверка остановлена. Файлы не изменялись.'))
                    else:status.configure(text=tr('ERROR','ОШИБКА'),fg=amber);message.configure(text=tr('Could not complete inspection. Check CLI.','Не удалось завершить. Проверьте CLI.'))
        except Empty:pass
        if active:root.after(100,poll)
    def start():
        nonlocal active,current_root
        if active:return
        try:
            path=Path(world.get().strip()).expanduser()
            if not world.get().strip() or not path.is_dir():raise ValueError(tr('Choose an existing folder.','Выберите существующую папку.'))
            maximum=int(limit.get())
            if not 1<=maximum<=10000:raise ValueError(tr('Limit must be 1–10000.','Лимит: 1–10000.'))
        except (ValueError,OSError) as exc:messagebox.showerror('WorldAudit',str(exc));return
        active=True;cancel_event.clear();current.clear();current_root=None;start_button.configure(state='disabled');cancel_button.configure(state='normal');browse_button.configure(state='disabled');world.configure(state='disabled');limit_entry.configure(state='disabled');copy_button.configure(state='disabled');save_button.configure(state='disabled')
        for item in tree.get_children():tree.delete(item)
        for metric in metric_labels:metric.configure(text='—')
        status.configure(text=tr('INSPECTING','ПРОВЕРЯЕМ'),fg=accent);message.configure(text=tr('Checking lock and region headers…','Проверяем блокировку и заголовки…'));progress.start(12)
        def worker():
            try:value=audit_world(path,maximum,cancel_event.is_set,lambda a,b,c:events.put(('progress',(a,b,c))));events.put(('report',(value,path.resolve())))
            except Cancelled:events.put(('cancelled',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active:cancel_event.set();cancel_button.configure(state='disabled');status.configure(text=tr('CANCELLING','ОТМЕНА'),fg=muted);message.configure(text=tr('Stopping at next bounded checkpoint.','Остановка на ближайшей контрольной точке.'))
    def save():
        if not current:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON report','*.json')],initialfile='world-audit-report.json')
        if not path:return
        try:
            target=Path(path).resolve()
            if current_root and target.is_relative_to(current_root):raise ValueError(tr('Save outside the audited world folder.','Сохраните отчёт вне папки проверяемого мира.'))
            with target.open('x',encoding='utf-8') as output:output.write(current[0].to_json()+'\n')
        except (ValueError,OSError) as exc:messagebox.showerror('WorldAudit',str(exc))
    def copy():
        if current:root.clipboard_clear();root.clipboard_append(format_report(current[0],language));status.configure(text=tr('REPORT COPIED','ОТЧЁТ СКОПИРОВАН'),fg=accent)
    start_button=ttk.Button(toolbar,text=tr('Audit world','Проверить мир'),style='Accent.TButton',command=start);start_button.pack(side='left')
    cancel_button=ttk.Button(toolbar,text=tr('Cancel','Отмена'),state='disabled',command=stop);cancel_button.pack(side='left',padx=6)
    save_button=ttk.Button(footer,text=tr('Save JSON','Сохранить JSON'),state='disabled',command=save);save_button.pack(side='right')
    copy_button=ttk.Button(footer,text=tr('Copy report','Копировать отчёт'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(420,event.width-82));detail.configure(wraplength=max(420,event.width-82))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(cancel_event.set(),root.destroy()));root.mainloop();return 0
