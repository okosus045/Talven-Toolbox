"""Native desktop service status monitor; polling starts only by user action."""
from __future__ import annotations
from pathlib import Path
from collections import deque
from queue import Queue,Empty
import threading
import platform
import sys
from .core import History,monitor,normalize_names,validate_monitor
from .labels import state_text,detail_text,snapshot_text


def parse_lines(value,system=None):
    return normalize_names([line.strip() for line in value.splitlines() if line.strip() and not line.lstrip().startswith('#')],system)


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber,red='#121923','#1c2837','#314559','#eff5fc','#aabbcc','#7bd6e7','#f2c07c','#f29e9e'
    root.title('ServicePulse • 0.1.0');root.geometry('1020x740');root.minsize(800,620);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2b3d51',foreground=fg,padding=(11,9),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#39536b'),('disabled','#222d39')],foreground=[('disabled','#778293')]);style.configure('Accent.TButton',background=accent,foreground='#12364b',bordercolor=accent);style.map('Accent.TButton',background=[('active','#96e0ee'),('disabled','#2c4655')],foreground=[('disabled','#7895a5')]);style.configure('TSpinbox',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=4,arrowcolor=fg);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=32,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293a4f',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#34455b',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12));label(mast,'SERVICEPULSE',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w');label(mast,tr('Watch selected local services','Наблюдайте за выбранными службами'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2));label(mast,tr('Status snapshots only · no restart · no service logs','Только снимки статусов · без перезапуска · без журналов служб'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));controls.columnconfigure(0,weight=1);controls.columnconfigure(1,weight=0)
    label(controls,tr('EXACT SERVICE NAMES · ONE PER LINE','ТОЧНЫЕ ИМЕНА СЛУЖБ · ПО ОДНОЙ НА СТРОКУ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=14,pady=(10,4));label(controls,tr('POLLING','ОПРОС'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=1,sticky='w',padx=14,pady=(10,4))
    names=tk.Text(controls,height=4,bg=bg,fg=fg,insertbackground=fg,relief='flat',highlightbackground=border,highlightthickness=1,padx=9,pady=5,wrap='none',font=('Consolas',10));names.grid(row=1,column=0,sticky='nsew',padx=(14,6),pady=(0,4));names.insert('end','# Spooler\n# wuauserv' if platform.system()=='Windows' else '# ssh.service\n# nginx.service')
    polling=tk.Frame(controls,bg=card);polling.grid(row=1,column=1,sticky='nsew',padx=14,pady=(0,4));interval=tk.StringVar(value='10');samples=tk.StringVar(value='60')
    label(polling,tr('Interval (sec)','Интервал (сек)'),fg=muted).grid(row=0,column=0,sticky='w',padx=(0,7),pady=4);interval_entry=ttk.Spinbox(polling,from_=5,to=3600,textvariable=interval,width=6);interval_entry.grid(row=0,column=1,pady=4)
    label(polling,tr('Snapshots','Снимков'),fg=muted).grid(row=1,column=0,sticky='w',padx=(0,7),pady=4);samples_entry=ttk.Spinbox(polling,from_=1,to=240,textvariable=samples,width=6);samples_entry.grid(row=1,column=1,pady=4)
    label(controls,tr('Remove # from a service line to enable it. No monitoring starts until you click.','Удалите # перед нужной службой. Опрос начнётся только после нажатия кнопки.'),fg=muted,font=('Segoe UI',9)).grid(row=2,column=0,columnspan=2,sticky='w',padx=14,pady=(0,4))
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=3,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,6))
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=4,column=0,columnspan=2,sticky='w',padx=14,pady=(0,3));message=label(controls,tr('Choose an explicit list of up to 16 local services.','Введите точные имена до 16 локальных служб.'),fg=muted,wraplength=950,justify='left');message.grid(row=5,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,4));progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=6,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,11))
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=panel(body);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
    label(left,tr('LATEST SNAPSHOT','ПОСЛЕДНИЙ СНИМОК'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    table=tk.Frame(left,bg=card);table.pack(fill='both',expand=True,padx=12,pady=(0,8));table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
    tree=ttk.Treeview(table,columns=('name','status','detail'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('name',tr('Service','Служба'),150,True),('status',tr('State','Статус'),145,False),('detail',tr('Evidence','Подробности'),180,True)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('okay',foreground='#9ce7c7');tree.tag_configure('warn',foreground=amber);tree.tag_configure('error',foreground=red)
    yscroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);xscroll=ttk.Scrollbar(table,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set);tree.grid(row=0,column=0,sticky='nsew');yscroll.grid(row=0,column=1,sticky='ns');xscroll.grid(row=1,column=0,sticky='ew')
    selected=label(left,tr('Select a service for its exact status.','Выберите службу для просмотра точного статуса.'),fg=muted,wraplength=500,justify='left');selected.pack(fill='x',padx=12,pady=(0,9))
    label(right,tr('OBSERVED STATE CHANGES','НАБЛЮДАЕМЫЕ ИЗМЕНЕНИЯ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    detail=tk.Text(right,wrap='word',bg=card,fg=fg,relief='flat',highlightthickness=0,padx=12,pady=4,state='disabled',font=('Segoe UI',10),spacing3=6);dscroll=ttk.Scrollbar(right,orient='vertical',command=detail.yview);detail.configure(yscrollcommand=dscroll.set);dscroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));detail.pack(fill='both',expand=True,pady=(0,8));detail.tag_configure('timestamp',foreground=muted);detail.tag_configure('change',foreground=accent,font=('Segoe UI',10,'bold'))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(10,0));label(footer,tr('An active/running service is not proof of application health.','Активная служба не гарантирует исправность приложения.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')
    history=History();change_history=deque(maxlen=240);events=Queue();stop_event=threading.Event();active=False
    def render_changes():
        detail.configure(state='normal');detail.delete('1.0','end')
        if not change_history:detail.insert('end',tr('No status transitions observed yet.','Изменения статусов пока не наблюдались.'))
        for c in reversed(change_history):
            detail.insert('end',c.captured_utc[:19]+' UTC\n','timestamp');detail.insert('end',c.name+'\n','change');detail.insert('end',state_text(c.before,language)+' → '+state_text(c.after,language)+'\n')
            if c.previous_detail!=c.detail:detail.insert('end',detail_text(c.previous_detail,language)+' → '+detail_text(c.detail,language)+'\n')
            detail.insert('end','\n')
        detail.configure(state='disabled')
    render_changes()
    def populate(snapshot):
        change_history.extend(history.add(snapshot));render_changes()
        for item in tree.get_children():tree.delete(item)
        for i,s in enumerate(snapshot.services):
            tags=('okay',) if s.status in ('running','active') else ('error',) if s.status in ('failed','permission_denied') else ('warn',) if s.status in ('missing','unknown','unavailable') else ()
            tree.insert('','end',iid=str(i),values=(s.name,state_text(s.status,language),detail_text(s.detail,language)),tags=tags)
        message.configure(text=snapshot.captured_utc+' · '+snapshot.backend+' · '+str(len(history.snapshots))+tr(' snapshots retained',' снимков сохранено'))
        save_button.configure(state='normal');copy_button.configure(state='normal')
    def selected_row(_=None):
        if history.snapshots and tree.selection():
            s=history.snapshots[-1].services[int(tree.selection()[0])];selected.configure(text=s.name+' · '+s.status+' · '+s.detail)
    tree.bind('<<TreeviewSelect>>',selected_row)
    def finish():
        nonlocal active
        active=False;progress.stop();start_button.configure(state='normal');single_button.configure(state='normal');stop_button.configure(state='disabled');names.configure(state='normal');interval_entry.configure(state='normal');samples_entry.configure(state='normal');clear_button.configure(state='normal')
    def poll():
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='snapshot':populate(data)
                else:
                    finish();status.configure(text=tr('STOPPED','ОСТАНОВЛЕНО') if stop_event.is_set() else tr('MONITORING FINISHED','ОПРОС ЗАВЕРШЁН') if kind=='done' else tr('ERROR','ОШИБКА'),fg=amber if kind=='error' else accent)
                    if kind=='error':message.configure(text=tr('Could not complete the status session.','Не удалось завершить сеанс опроса.'))
        except Empty:pass
        if active:root.after(100,poll)
    def start(single=False):
        nonlocal active
        if active:return
        try:
            selected_names=parse_lines(names.get('1.0','end'));interval_value=float(interval.get());count=1 if single else int(samples.get());validate_monitor(interval_value,count)
        except ValueError as exc:messagebox.showerror('ServicePulse',str(exc));return
        active=True;stop_event.clear();start_button.configure(state='disabled');single_button.configure(state='disabled');stop_button.configure(state='normal');names.configure(state='disabled');interval_entry.configure(state='disabled');samples_entry.configure(state='disabled');clear_button.configure(state='disabled');status.configure(text=tr('READING STATUS','ЧИТАЕМ СТАТУСЫ') if single else tr('MONITORING','НАБЛЮДАЕМ'),fg=accent);message.configure(text=tr('Waiting for local service manager response…','Ожидаем ответ локального диспетчера служб…'));progress.start(12)
        def worker():
            try:monitor(selected_names,interval_value,count,stop_event,lambda s:events.put(('snapshot',s)));events.put(('done',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active:stop_event.set();stop_button.configure(state='disabled');status.configure(text=tr('STOPPING','ОСТАНАВЛИВАЕМ ОПРОС'),fg=amber);message.configure(text=tr('No further queries; waiting for current bounded query.','Новых запросов не будет; ожидаем текущий ограниченный запрос.'))
    def save():
        if not history.snapshots:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Redacted JSON','*.json')],initialfile='service-pulse-report.json')
        if not path:return
        try:
            with Path(path).open('x',encoding='utf-8') as output:output.write(history.to_json()+'\n')
        except OSError:messagebox.showerror('ServicePulse',tr('Choose a new report filename. Existing files are not overwritten.','Выберите новое имя отчёта. Существующие файлы не перезаписываются.'))
    def copy():
        if history.snapshots:root.clipboard_clear();root.clipboard_append(snapshot_text(history.snapshots[-1],language,False));status.configure(text=tr('REDACTED SNAPSHOT COPIED','СНИМОК СКОПИРОВАН'),fg=accent)
    def clear():
        if active:return
        history.snapshots.clear();change_history.clear();render_changes()
        for i in tree.get_children():tree.delete(i)
        save_button.configure(state='disabled');copy_button.configure(state='disabled');message.configure(text=tr('In-memory history cleared.','История в памяти очищена.'));status.configure(text=tr('READY','ГОТОВО'),fg=accent)
    single_button=ttk.Button(toolbar,text=tr('Check once','Проверить раз'),command=lambda:start(True));single_button.pack(side='left')
    start_button=ttk.Button(toolbar,text=tr('Start monitor','Начать опрос'),style='Accent.TButton',command=start);start_button.pack(side='left',padx=6)
    stop_button=ttk.Button(toolbar,text=tr('Stop monitor','Остановить опрос'),command=stop,state='disabled');stop_button.pack(side='left')
    clear_button=ttk.Button(toolbar,text=tr('Clear history','Очистить историю'),command=clear);clear_button.pack(side='right')
    save_button=ttk.Button(footer,text=tr('Save redacted JSON','Сохранить отчёт'),state='disabled',command=save);save_button.pack(side='right')
    copy_button=ttk.Button(footer,text=tr('Copy latest','Копировать снимок'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(420,event.width-82));selected.configure(wraplength=max(300,int(event.width*.55)-60))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(stop_event.set(),root.destroy()));root.mainloop();return 0
