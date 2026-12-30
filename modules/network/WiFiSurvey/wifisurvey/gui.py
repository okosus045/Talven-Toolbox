"""Native desktop view of current Wi-Fi link observations and sampled signal chart."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
from collections import deque
from queue import Queue,Empty
import threading
import sys
from .core import History,monitor,safe_label,validate_monitor
from .labels import STATUS,STATE,WARN,CHANGES,metric,finding,snapshot_text


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber='#111b24','#1c2b38','#324858','#eef8fa','#adc6d0','#72dccb','#f2bf75'
    root.title('WiFiSurvey • 0.1.0');root.geometry('1060x760');root.minsize(850,650);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2b4151',foreground=fg,padding=(11,9),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#395a6b'),('disabled','#243541')],foreground=[('disabled','#78929e')]);style.configure('Accent.TButton',background=accent,foreground='#123b36',bordercolor=accent);style.map('Accent.TButton',background=[('active','#9aeadd'),('disabled','#304c4d')],foreground=[('disabled','#789c99')]);style.configure('TSpinbox',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=4,arrowcolor=fg);style.configure('TCheckbutton',background=card,foreground=fg);style.map('TCheckbutton',background=[('active',card)]);style.configure('TRadiobutton',background=card,foreground=fg);style.map('TRadiobutton',background=[('active',card)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=32,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e4e',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#365b63')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e59',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12));label(mast,'WIFISURVEY',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w');label(mast,tr('Observe your current Wi-Fi link','Смотрите состояние текущего Wi-Fi'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2));label(mast,tr('No network scans · no profiles · no setting changes','Без сканирования сетей · без профилей · без изменения настроек'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));toolbar=tk.Frame(controls,bg=card);toolbar.pack(fill='x',padx=14,pady=(11,6));interval=tk.StringVar(value='10');samples=tk.StringVar(value='60');private=tk.BooleanVar(value=False)
    polling=tk.Frame(controls,bg=card);polling.pack(fill='x',padx=14,pady=(0,6));label(polling,tr('Interval (sec)','Интервал (сек)'),fg=muted).pack(side='left');interval_entry=ttk.Spinbox(polling,from_=5,to=3600,textvariable=interval,width=6);interval_entry.pack(side='left',padx=7);label(polling,tr('Samples','Замеров'),fg=muted).pack(side='left');samples_entry=ttk.Spinbox(polling,from_=1,to=240,textvariable=samples,width=6);samples_entry.pack(side='left',padx=7);identifier_check=ttk.Checkbutton(polling,text=tr('Show identifiers locally','Показывать имена локально'),variable=private);identifier_check.pack(side='right')
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.pack(anchor='w',padx=14,pady=(2,3));message=label(controls,tr('Read existing connection status only. No observation starts until you click.','Только текущий статус соединения. Наблюдение начнётся по кнопке.'),fg=muted,wraplength=950,justify='left');message.pack(fill='x',padx=14,pady=(0,4));progress=ttk.Progressbar(controls,mode='indeterminate');progress.pack(fill='x',padx=14,pady=(0,11))
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=tk.Frame(body,bg=bg);right.grid(row=0,column=1,sticky='nsew',padx=(6,0));right.columnconfigure(0,weight=1);right.rowconfigure(0,weight=3);right.rowconfigure(1,weight=2)
    label(left,tr('LATEST SAMPLE','ПОСЛЕДНИЙ ЗАМЕР'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    table=tk.Frame(left,bg=card);table.pack(fill='both',expand=True,padx=12,pady=(0,6));table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
    tree=ttk.Treeview(table,columns=('adapter','state','rssi','signal','channel','txrx'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('adapter',tr('Adapter','Адаптер'),115,True),('state',tr('State','Статус'),105,False),('rssi','dBm',62,False),('signal','%',53,False),('channel',tr('CH','Канал'),58,False),('txrx','TX/RX Mb/s',100,True)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=45,stretch=stretch)
    tree.tag_configure('okay',foreground=accent);tree.tag_configure('warn',foreground=amber)
    yscroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);xscroll=ttk.Scrollbar(table,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set);tree.grid(row=0,column=0,sticky='nsew');yscroll.grid(row=0,column=1,sticky='ns');xscroll.grid(row=1,column=0,sticky='ew')
    detail=label(left,tr('Select an adapter for evidence.','Выберите адаптер для подробностей.'),fg=muted,wraplength=500,justify='left');detail.pack(fill='x',padx=12,pady=(0,9))
    chart_panel=panel(right);chart_panel.grid(row=0,column=0,sticky='nsew',pady=(0,6));label(chart_panel,tr('SIGNAL HISTORY · SELECT ADAPTER','ИСТОРИЯ СИГНАЛА · ВЫБЕРИТЕ АДАПТЕР'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=(9,3));axis=tk.StringVar(value='rssi');radio=tk.Frame(chart_panel,bg=card);radio.pack(fill='x',padx=12);ttk.Radiobutton(radio,text='RSSI dBm',variable=axis,value='rssi').pack(side='left');ttk.Radiobutton(radio,text=tr('Signal %','Сигнал %'),variable=axis,value='percent').pack(side='left',padx=8)
    chart=tk.Canvas(chart_panel,bg=card,highlightthickness=0,height=150);chart.pack(fill='both',expand=True,padx=5,pady=(2,7))
    change_panel=panel(right);change_panel.grid(row=1,column=0,sticky='nsew',pady=(6,0));label(change_panel,tr('OBSERVED CHANGES','НАБЛЮДАЕМЫЕ ИЗМЕНЕНИЯ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    changes_box=tk.Text(change_panel,wrap='word',bg=card,fg=fg,relief='flat',highlightthickness=0,padx=12,pady=4,state='disabled',font=('Segoe UI',10),spacing3=5);change_scroll=ttk.Scrollbar(change_panel,orient='vertical',command=changes_box.yview);changes_box.configure(yscrollcommand=change_scroll.set);change_scroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));changes_box.pack(fill='both',expand=True,pady=(0,8));changes_box.tag_configure('time',foreground=muted);changes_box.tag_configure('change',foreground=accent,font=('Segoe UI',10,'bold'))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(9,0));label(footer,tr('Link rate ≠ speed test. Shared reports always hide interface, SSID and BSSID.','Скорость линии ≠ скорость интернета. В отчёте скрыты имена, SSID и BSSID.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')
    history=History();change_history=deque(maxlen=240);names={};selected_name=None;active=False;stop_event=threading.Event();events=Queue()
    def local_name(name):
        if name not in names:names[name]=f'adapter-{len(names)+1}'
        return safe_label(name) if private.get() else names[name]
    def render_changes():
        changes_box.configure(state='normal');changes_box.delete('1.0','end')
        if not change_history:changes_box.insert('end',tr('No qualifying changes observed.','Значимых изменений пока не наблюдалось.'))
        for c in reversed(change_history):
            changes_box.insert('end',c.captured_utc[:19]+' UTC\n','time');changes_box.insert('end',local_name(c.adapter)+' · '+CHANGES[c.code][ru]+'\n','change')
            if c.old is not None and c.new is not None:changes_box.insert('end',f'{c.old} → {c.new}\n')
            changes_box.insert('end','\n')
        changes_box.configure(state='disabled')
    def draw_chart(*_):
        chart.delete('all');width=max(chart.winfo_width(),260);height=max(chart.winfo_height(),100);left_x=44;right_x=width-15;top_y=12;bottom_y=height-25
        if not selected_name or not history.snapshots:
            chart.create_text(width/2,height/2,text=tr('No selected signal history','Нет истории сигнала адаптера'),fill=muted);return
        field='rssi_dbm' if axis.get()=='rssi' else 'signal_percent';lo,hi=(-127,0) if field=='rssi_dbm' else (0,100);ticks=(-120,-90,-60,-30,0) if field=='rssi_dbm' else (0,25,50,75,100)
        values=[];times=[]
        for s in history.snapshots:
            adapter=next((a for a in s.adapters if a.name==selected_name),None);values.append(getattr(adapter,field) if adapter else None);times.append(s.captured_utc)
        for tick in ticks:
            y=bottom_y-(tick-lo)/(hi-lo)*(bottom_y-top_y);chart.create_line(left_x,y,right_x,y,fill=border);chart.create_text(left_x-7,y,text=str(tick),anchor='e',fill=muted,font=('Segoe UI',9))
        try:
            stamps=[datetime.fromisoformat(v).timestamp() for v in times]
            duration=stamps[-1]-stamps[0]
            x_values=[(v-stamps[0])/duration for v in stamps] if duration>0 and all(a<=b for a,b in zip(stamps,stamps[1:])) else None
        except (ValueError,OverflowError,OSError):x_values=None
        previous=None;points=0
        for i,value in enumerate(values):
            if value is None:previous=None;continue
            x=(left_x+right_x)/2 if len(values)==1 else left_x+(x_values[i] if x_values else i/(len(values)-1))*(right_x-left_x);y=bottom_y-(value-lo)/(hi-lo)*(bottom_y-top_y)
            if previous is not None:chart.create_line(previous[0],previous[1],x,y,fill=accent,width=2)
            chart.create_oval(x-3,y-3,x+3,y+3,fill=accent,outline='',tags='point');previous=(x,y);points+=1
        if not points:chart.create_text((left_x+right_x)/2,(top_y+bottom_y)/2,text=tr('Metric not exposed','Показатель недоступен'),fill=muted)
        else:
            chart.create_text(left_x,bottom_y+12,text=times[0][11:19],anchor='w',fill=muted,font=('Segoe UI',9));chart.create_text(right_x,bottom_y+12,text=times[-1][11:19]+' UTC',anchor='e',fill=muted,font=('Segoe UI',9))
    def select(_=None):
        nonlocal selected_name
        if history.snapshots and tree.selection():
            a=history.snapshots[-1].adapters[int(tree.selection()[0])];selected_name=a.name
            text=local_name(a.name)+' · '+metric(a.band)+' · '+metric(a.frequency_mhz,' MHz')+'\n'+finding(a,language)
            if private.get():text+='\nSSID: '+(safe_label(a.ssid) if a.ssid else '—')+' · BSSID: '+(a.bssid or '—')
            detail.configure(text=text)
        draw_chart()
    tree.bind('<<TreeviewSelect>>',select);chart.bind('<Configure>',draw_chart);axis.trace_add('write',draw_chart)
    def render_latest():
        nonlocal selected_name
        if not history.snapshots:return
        s=history.snapshots[-1]
        for item in tree.get_children():tree.delete(item)
        chosen=None
        for i,a in enumerate(s.adapters):
            tree.insert('','end',iid=str(i),values=(local_name(a.name),STATE[a.state][ru],metric(a.rssi_dbm),metric(a.signal_percent),metric(a.channel),metric(a.tx_mbps)+'/'+metric(a.rx_mbps)),tags=('okay',) if a.state=='connected' else ('warn',))
            if a.name==selected_name:chosen=str(i)
        if s.adapters:
            tree.selection_set(chosen or '0');select()
        else:selected_name=None;detail.configure(text=' '.join(WARN.get(w,(w,w))[ru] for w in s.warnings) or STATUS[s.status][ru]);draw_chart()
        render_changes()
    private.trace_add('write',lambda *_:render_latest());render_changes()
    def populate(s):
        change_history.extend(history.add(s));render_latest();status.configure(text=STATUS[s.status][ru],fg=accent if s.status=='ok' else amber);message.configure(text=s.captured_utc+' · '+s.backend+' · '+str(len(history.snapshots))+tr(' samples retained',' замеров сохранено')+(' · '+ ' '.join(WARN.get(w,(w,w))[ru] for w in s.warnings) if s.warnings else ''));save_button.configure(state='normal');copy_button.configure(state='normal')
    def finish():
        nonlocal active
        active=False;progress.stop();start_button.configure(state='normal');single_button.configure(state='normal');stop_button.configure(state='disabled');interval_entry.configure(state='normal');samples_entry.configure(state='normal');clear_button.configure(state='normal')
    def poll():
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='sample':populate(data)
                else:
                    finish()
                    if stop_event.is_set():status.configure(text=tr('STOPPED','ОСТАНОВЛЕНО'),fg=muted)
                    elif kind=='error':status.configure(text=tr('ERROR','ОШИБКА'),fg=amber);message.configure(text=tr('Could not complete local status session.','Не удалось завершить сеанс опроса.'))
                    elif history.snapshots:status.configure(text=STATUS[history.snapshots[-1].status][ru],fg=accent if history.snapshots[-1].status=='ok' else amber)
        except Empty:pass
        if active:root.after(100,poll)
    def start(single=False):
        nonlocal active
        if active:return
        try:ival=float(interval.get());count=1 if single else int(samples.get());validate_monitor(ival,count)
        except ValueError as exc:messagebox.showerror('WiFiSurvey',str(exc));return
        active=True;stop_event.clear();start_button.configure(state='disabled');single_button.configure(state='disabled');stop_button.configure(state='normal');interval_entry.configure(state='disabled');samples_entry.configure(state='disabled');clear_button.configure(state='disabled');status.configure(text=tr('READING STATUS','ЧИТАЕМ СТАТУС') if single else tr('MONITORING','НАБЛЮДАЕМ'),fg=accent);message.configure(text=tr('Reading local link status…','Читаем локальный статус соединения…'));progress.start(12)
        def worker():
            try:monitor(ival,count,stop_event,lambda s:events.put(('sample',s)));events.put(('done',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active:stop_event.set();stop_button.configure(state='disabled');status.configure(text=tr('STOPPING','ОСТАНАВЛИВАЕМ'),fg=amber);message.configure(text=tr('No new status query; waiting for current bounded request.','Новых запросов не будет; ожидаем текущий ограниченный запрос.'))
    def save():
        if not history.snapshots:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Redacted JSON','*.json')],initialfile='wifi-survey-report.json')
        if not path:return
        try:
            with Path(path).open('x',encoding='utf-8') as output:output.write(history.to_json()+'\n')
        except OSError:messagebox.showerror('WiFiSurvey',tr('Choose a new report filename. Existing files are not overwritten.','Выберите новое имя отчёта. Существующие файлы не перезаписываются.'))
    def copy():
        if history.snapshots:root.clipboard_clear();root.clipboard_append(snapshot_text(history.snapshots[-1],language));status.configure(text=tr('REDACTED SAMPLE COPIED','СНИМОК СКОПИРОВАН'),fg=accent)
    def clear():
        nonlocal selected_name
        if active:return
        history.snapshots.clear();change_history.clear();names.clear();selected_name=None
        for item in tree.get_children():tree.delete(item)
        draw_chart();render_changes();detail.configure(text=tr('Select an adapter for evidence.','Выберите адаптер для подробностей.'));save_button.configure(state='disabled');copy_button.configure(state='disabled');status.configure(text=tr('READY','ГОТОВО'),fg=accent);message.configure(text=tr('In-memory history cleared.','История в памяти очищена.'))
    single_button=ttk.Button(toolbar,text=tr('Check once','Проверить раз'),command=lambda:start(True));single_button.pack(side='left');start_button=ttk.Button(toolbar,text=tr('Start monitor','Начать опрос'),style='Accent.TButton',command=start);start_button.pack(side='left',padx=6);stop_button=ttk.Button(toolbar,text=tr('Stop monitor','Остановить опрос'),command=stop,state='disabled');stop_button.pack(side='left');clear_button=ttk.Button(toolbar,text=tr('Clear history','Очистить историю'),command=clear);clear_button.pack(side='right');save_button=ttk.Button(footer,text=tr('Save redacted JSON','Сохранить отчёт'),state='disabled',command=save);save_button.pack(side='right');copy_button=ttk.Button(footer,text=tr('Copy latest','Копировать снимок'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(420,event.width-82));detail.configure(wraplength=max(300,int(event.width*.55)-60))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(stop_event.set(),root.destroy()));root.mainloop();return 0
