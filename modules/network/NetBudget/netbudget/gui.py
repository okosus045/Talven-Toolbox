"""Native desktop interface for local byte counter sessions and manual CSV."""
from __future__ import annotations
from pathlib import Path
from queue import Queue,Empty
import threading
import sys
from .backends import get_backend,safe_label
from .core import Session,monitor,import_csv,validate_session
from .labels import format_report,interval_text,mib,mbps,status_text


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber,txcolor='#121923','#1d2b3a','#33475b','#eff5fc','#b1c2d3','#69cce7','#f2bf75','#b7abff'
    root.title('NetBudget • 0.1.0');root.geometry('1060x770');root.minsize(850,650);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2b4157',foreground=fg,padding=(11,9),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#395a75'),('disabled','#243541')],foreground=[('disabled','#78929e')]);style.configure('Accent.TButton',background=accent,foreground='#12364b',bordercolor=accent);style.map('Accent.TButton',background=[('active','#9ae3f6'),('disabled','#304c58')],foreground=[('disabled','#789caa')]);style.configure('TSpinbox',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=4,arrowcolor=fg);style.configure('TCombobox',fieldbackground=bg,foreground=fg,background='#293e4e',arrowcolor=fg,padding=4);style.map('TCombobox',fieldbackground=[('readonly',bg)],foreground=[('readonly',fg)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=32,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e50',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e60',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12));label(mast,'NETBUDGET',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w');label(mast,tr('Measure bytes during a local session','Измерьте трафик за локальный сеанс'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2));label(mast,tr('Interface counters only · no packets · no remote addresses · no process tracking','Только счётчики интерфейса · без пакетов · без удалённых адресов · без процессов'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));controls.columnconfigure(1,weight=1)
    backend_choice=tk.StringVar(value='auto');interface=tk.StringVar();interval=tk.StringVar(value='5');samples=tk.StringVar(value='60');bits=tk.StringVar(value='unknown')
    label(controls,tr('BACKEND','ИСТОЧНИК'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=14,pady=(10,4));label(controls,tr('EXACT LOCAL INTERFACE','ТОЧНЫЙ ЛОКАЛЬНЫЙ ИНТЕРФЕЙС'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=1,sticky='w',padx=8,pady=(10,4));label(controls,tr('SESSION','СЕАНС'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=2,sticky='w',padx=14,pady=(10,4))
    backend_box=ttk.Combobox(controls,textvariable=backend_choice,values=('auto','sysfs','windows','psutil'),state='readonly',width=12);backend_box.grid(row=1,column=0,sticky='ew',padx=(14,6),pady=(0,5));interface_box=ttk.Combobox(controls,textvariable=interface,values=(),state='readonly');interface_box.grid(row=1,column=1,sticky='ew',padx=8,pady=(0,5))
    params=tk.Frame(controls,bg=card);params.grid(row=1,column=2,sticky='w',padx=14,pady=(0,5));label(params,tr('Sec','Сек'),fg=muted).pack(side='left');interval_entry=ttk.Spinbox(params,from_=1,to=3600,textvariable=interval,width=5);interval_entry.pack(side='left',padx=(4,9));label(params,tr('Samples','Замеров'),fg=muted).pack(side='left');samples_entry=ttk.Spinbox(params,from_=1,to=240,textvariable=samples,width=5);samples_entry.pack(side='left',padx=(4,0))
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=2,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,7));label(toolbar,tr('Manual counter width','Разрядность CSV'),fg=muted).pack(side='right',padx=(4,5));bits_box=ttk.Combobox(toolbar,textvariable=bits,state='readonly',values=('unknown','32','64'),width=8);bits_box.pack(side='right')
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=3,column=0,columnspan=3,sticky='w',padx=14,pady=(0,3));message=label(controls,tr('List interfaces, choose one and begin a session; or import manual CSV offline.','Покажите интерфейсы, выберите один и начните сеанс; либо загрузите CSV офлайн.'),fg=muted,wraplength=950,justify='left');message.grid(row=4,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,4));progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=5,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,11))
    metrics=tk.Frame(shell,bg=bg);metrics.pack(fill='x',pady=(0,10));metric_labels=[]
    for i,title in enumerate([tr('OBSERVED RX','ПОЛУЧЕНО'),tr('OBSERVED TX','ОТПРАВЛЕНО'),tr('VALID INTERVALS','УЧТЕНО ИНТЕРВАЛОВ'),tr('EXCLUDED','ИСКЛЮЧЕНО')]):
        box=panel(metrics);box.grid(row=0,column=i,sticky='ew',padx=(0 if i==0 else 4,0));metrics.columnconfigure(i,weight=1);label(box,title,fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=10,pady=(8,0));value=label(box,'—',fg=accent if i!=1 and i!=3 else txcolor if i==1 else amber,font=('Segoe UI',17,'bold'));value.pack(anchor='w',padx=10,pady=(0,7));metric_labels.append(value)
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=panel(body);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
    label(left,tr('INTERVALS · OBSERVED DIFFERENCES','ИНТЕРВАЛЫ · НАБЛЮДАЕМЫЕ РАЗНИЦЫ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    table=tk.Frame(left,bg=card);table.pack(fill='both',expand=True,padx=12,pady=(0,6));table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1);tree=ttk.Treeview(table,columns=('time','rx','tx','status'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('time',tr('Seconds','Секунды'),80,False),('rx','RX Δ',92,False),('tx','TX Δ',92,False),('status',tr('Evidence','Результат'),220,True)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('okay',foreground=accent);tree.tag_configure('warn',foreground=amber)
    yscroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);xscroll=ttk.Scrollbar(table,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set);tree.grid(row=0,column=0,sticky='nsew');yscroll.grid(row=0,column=1,sticky='ns');xscroll.grid(row=1,column=0,sticky='ew');detail=label(left,tr('Select an interval for details. First sample is a baseline.','Выберите интервал для подробностей. Первый замер — точка отсчёта.'),fg=muted,wraplength=500,justify='left');detail.pack(fill='x',padx=12,pady=(0,9))
    label(right,tr('OBSERVED RATES · Mb/s','НАБЛЮДАЕМЫЕ СКОРОСТИ · Мбит/с'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=(9,4));legend=tk.Frame(right,bg=card);legend.pack(fill='x',padx=12);label(legend,'● RX',fg=accent).pack(side='left');label(legend,'● TX',fg=txcolor).pack(side='left',padx=10);chart=tk.Canvas(right,bg=card,highlightthickness=0,height=150);chart.pack(fill='both',expand=True,padx=5,pady=(2,7))
    note=label(right,tr('Intervals with resets, possible wraps, missing evidence or identity changes are excluded. Totals are not provider billing.','Интервалы со сбросами, возможными переполнениями, пропусками или изменением ID исключаются. Это не счёт провайдера.'),fg=muted,wraplength=350,justify='left');note.pack(fill='x',padx=12,pady=(0,9))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(9,0));label(footer,tr('Shared reports omit interface name and identity.','В общем отчёте скрыты имя и ID интерфейса.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')
    backend=None;session=None;active=None;events=Queue();stop_event=threading.Event()
    def draw_chart(*_):
        chart.delete('all');width=max(chart.winfo_width(),260);height=max(chart.winfo_height(),100);lx=58;rx=width-15;ty=14;by=height-25
        if not session or not session.intervals:chart.create_text(width/2,height/2,text=tr('No interval rates yet','Нет скоростей интервалов'),fill=muted);return
        intervals=session.intervals
        if not any(i.rx_bps is not None or i.tx_bps is not None for i in intervals):chart.create_text(width/2,height/2,text=tr('No valid rate intervals','Нет действительных интервалов скорости'),fill=muted);return
        maximum=max((r*8/1e6 for i in intervals for r in (i.rx_bps,i.tx_bps) if r is not None),default=0)
        maximum=max(maximum,0.001)
        for f in (0,.25,.5,.75,1):
            y=by-f*(by-ty);chart.create_line(lx,y,rx,y,fill=border);chart.create_text(lx-6,y,text=f'{maximum*f:.3g}',anchor='e',fill=muted,font=('Segoe UI',9))
        first=session.samples[0].seconds;last=session.samples[-1].seconds;duration=max(.00001,last-first)
        for field,color in [('rx_bps',accent),('tx_bps',txcolor)]:
            previous=None
            for i in intervals:
                value=getattr(i,field)
                if value is None:previous=None;continue
                x=lx+(i.seconds-first)/duration*(rx-lx);y=by-(value*8/1e6)/maximum*(by-ty)
                if previous is not None:chart.create_line(previous[0],previous[1],x,y,fill=color,width=2)
                chart.create_oval(x-3,y-3,x+3,y+3,fill=color,outline='');previous=(x,y)
        chart.create_text(lx,by+12,text=f'{first:.1f}s',anchor='w',fill=muted);chart.create_text(rx,by+12,text=f'{last:.1f}s',anchor='e',fill=muted)
    chart.bind('<Configure>',draw_chart)
    def render():
        for item in tree.get_children():tree.delete(item)
        if not session:return
        totals=session.totals()
        for w,value in zip(metric_labels,(mib(totals['observed_rx_bytes']),mib(totals['observed_tx_bytes']),str(totals['observed_intervals']),str(totals['excluded_intervals']))):w.configure(text=value)
        for idx,i in enumerate(session.intervals):tree.insert('','end',iid=str(idx),values=(f'{i.seconds:.3f}',mib(i.rx_bytes),mib(i.tx_bytes),status_text(i.status,language)),tags=('okay',) if i.status.startswith('observed') else ('warn',))
        if session.samples:
            sample=session.samples[-1];message.configure(text=f'{session.backend} · '+str(len(session.samples))+tr(' samples · latest: ',' замеров · последний: ')+status_text(sample.counter.status,language));save_button.configure(state='normal');copy_button.configure(state='normal')
        draw_chart()
    def selected(_=None):
        if session and tree.selection():detail.configure(text=interval_text(session.intervals[int(tree.selection()[0])],language))
    tree.bind('<<TreeviewSelect>>',selected)
    def controls_state(enabled):
        state='normal' if enabled else 'disabled';refresh_button.configure(state=state);manual_button.configure(state=state);backend_box.configure(state='readonly' if enabled else 'disabled');interface_box.configure(state='readonly' if enabled else 'disabled');interval_entry.configure(state=state);samples_entry.configure(state=state);bits_box.configure(state='readonly' if enabled else 'disabled');start_button.configure(state='normal' if enabled and backend and interface.get() else 'disabled')
    def finish():
        nonlocal active
        active=None;progress.stop();stop_button.configure(state='disabled');controls_state(True)
    def poll():
        nonlocal backend,session
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='sample' and session:
                    session.add(data);render()
                elif kind=='interfaces':
                    backend,names=data;interface_box.configure(values=names);interface.set(names[0] if names else '');finish();status.configure(text=tr('INTERFACES LISTED','ИНТЕРФЕЙСЫ ПОЛУЧЕНЫ'),fg=accent);message.configure(text=backend.label+' · '+str(len(names))+tr(' interfaces; select one.',' интерфейсов; выберите один.'))
                elif kind=='manual':
                    session=data;finish();status.configure(text=tr('CSV ANALYZED OFFLINE','CSV РАЗОБРАН ОФЛАЙН'),fg=accent);render()
                elif kind=='done':
                    session=data;finish();status.configure(text=tr('STOPPED','ОСТАНОВЛЕНО') if stop_event.is_set() else tr('SESSION FINISHED','СЕАНС ЗАВЕРШЁН'),fg=accent);render()
                elif kind=='error':
                    finish();status.configure(text=tr('UNAVAILABLE / ERROR','НЕДОСТУПНО / ОШИБКА'),fg=amber);message.configure(text=tr('Backend or CSV unavailable/invalid. Try another backend or check CLI.','Источник или CSV недоступен/некорректен. Попробуйте другой источник или CLI.'))
        except Empty:pass
        if active:root.after(100,poll)
    def begin(kind):
        nonlocal active
        active=kind;stop_event.clear();controls_state(False);progress.start(12);status.configure(text=tr('READING','ЧИТАЕМ'),fg=accent)
    def refresh():
        nonlocal backend
        if active:return
        backend=None;interface.set('');interface_box.configure(values=());selection=backend_choice.get();begin('list')
        def worker():
            try:value=get_backend(selection);events.put(('interfaces',(value,value.interfaces())))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def backend_changed(_=None):
        nonlocal backend
        backend=None;interface.set('');interface_box.configure(values=());start_button.configure(state='disabled')
    backend_box.bind('<<ComboboxSelected>>',backend_changed);interface_box.bind('<<ComboboxSelected>>',lambda _:start_button.configure(state='normal' if backend else 'disabled'))
    def start():
        nonlocal session
        if active or not backend or not interface.get():return
        try:ival=float(interval.get());count=int(samples.get());validate_session(ival,count)
        except ValueError as exc:messagebox.showerror('NetBudget',str(exc));return
        selected=interface.get();source=backend
        if session and session.samples and not messagebox.askokcancel('NetBudget',tr('Start a new session? The previous in-memory report is replaced.','Начать новый сеанс? Предыдущий отчёт в памяти будет заменён.')):return
        session=Session(source.label,selected);begin('monitor');stop_button.configure(state='normal');save_button.configure(state='disabled');copy_button.configure(state='disabled');render();message.configure(text=tr('Sampling selected interface counters. First sample is baseline.','Снимаем счётчики выбранного интерфейса. Первый замер — точка отсчёта.'))
        def worker():
            try:result=monitor(source,selected,ival,count,stop_event,lambda s:events.put(('sample',s)));events.put(('done',result))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active=='monitor':stop_event.set();stop_button.configure(state='disabled');status.configure(text=tr('STOPPING','ОСТАНАВЛИВАЕМ'),fg=amber);message.configure(text=tr('No further samples; current bounded query may finish.','Новых замеров не будет; текущий ограниченный запрос может завершиться позже.'))
    def manual():
        if active:return
        path=filedialog.askopenfilename(filetypes=[('Manual counter CSV','*.csv')]);
        if not path:return
        if session and session.samples and not messagebox.askokcancel('NetBudget',tr('Replace previous in-memory session with manual data?','Заменить прошлый сеанс в памяти данными CSV?')):return
        width=None if bits.get()=='unknown' else int(bits.get());begin('manual')
        def worker():
            try:events.put(('manual',import_csv(path,width)))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def save():
        if not session or not session.samples:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Redacted JSON','*.json')],initialfile='net-budget-report.json')
        if not path:return
        try:
            with Path(path).open('x',encoding='utf-8') as output:output.write(session.to_json()+'\n')
        except OSError:messagebox.showerror('NetBudget',tr('Choose a new report filename. Existing files are not overwritten.','Выберите новое имя отчёта. Существующие файлы не перезаписываются.'))
    def copy():
        if session and session.samples:root.clipboard_clear();root.clipboard_append(format_report(session,language));status.configure(text=tr('REPORT COPIED','ОТЧЁТ СКОПИРОВАН'),fg=accent)
    refresh_button=ttk.Button(toolbar,text=tr('List interfaces','Интерфейсы'),command=refresh);refresh_button.pack(side='left');start_button=ttk.Button(toolbar,text=tr('Start session','Начать сеанс'),style='Accent.TButton',command=start,state='disabled');start_button.pack(side='left',padx=6);stop_button=ttk.Button(toolbar,text=tr('Stop','Стоп'),state='disabled',command=stop);stop_button.pack(side='left');manual_button=ttk.Button(toolbar,text=tr('Import CSV','Импорт CSV'),command=manual);manual_button.pack(side='left',padx=6);save_button=ttk.Button(footer,text=tr('Save redacted JSON','Сохранить отчёт'),state='disabled',command=save);save_button.pack(side='right');copy_button=ttk.Button(footer,text=tr('Copy summary','Копировать сводку'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(420,event.width-82));detail.configure(wraplength=max(300,int(event.width*.55)-60));note.configure(wraplength=max(230,int(event.width*.40)-50))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(stop_event.set(),root.destroy()));root.mainloop();return 0
