"""Native desktop cron expression calculator. Never writes scheduler state."""
from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
from queue import Queue,Empty
import threading
import sys
from .core import Cancelled,export_new,find_next,load_zone,parse_cron,parse_start
from .labels import DST_NOTE,describe,result_text


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber='#141a27','#202a3d','#37465d','#f1f5ff','#b3c2d7','#98c5ff','#f0c47e'
    root.title('CronDesk • 0.1.0');root.geometry('1060x770');root.minsize(850,650);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2e405b',foreground=fg,padding=(11,5),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#405e7e'),('disabled','#273143')],foreground=[('disabled','#8290a4')]);style.configure('Accent.TButton',background=accent,foreground='#15334d',bordercolor=accent);style.map('Accent.TButton',background=[('active','#b0dcff'),('disabled','#3d5065')],foreground=[('disabled','#929fb2')]);style.configure('TEntry',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=6);style.configure('TSpinbox',fieldbackground=bg,foreground=fg,insertcolor=fg,bordercolor=border,padding=4,arrowcolor=fg);style.configure('TCombobox',fieldbackground=bg,foreground=fg,background='#293e4f',arrowcolor=fg,padding=4);style.map('TCombobox',fieldbackground=[('readonly',bg)],foreground=[('readonly',fg)]);style.configure('TCheckbutton',background=card,foreground=fg);style.map('TCheckbutton',background=[('active',card)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=27,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e50',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e60',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor=kw.pop('anchor','w'),**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=10);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,7));label(mast,'CRONDESK',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w');label(mast,tr('Understand your cron schedule','Разберите расписание cron'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2));label(mast,tr('Five fields · explicit IANA timezone · offline calculation · no jobs created','Пять полей · явный пояс IANA · локальный расчёт · без запуска задач'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));controls.columnconfigure(0,weight=1);controls.columnconfigure(1,weight=1);controls.columnconfigure(2,weight=1)
    label(controls,tr('EXPRESSION · MIN HOUR DOM MONTH DOW','ВЫРАЖЕНИЕ · МИН ЧАС ЧИСЛО МЕСЯЦ ДЕНЬ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,columnspan=3,sticky='w',padx=14,pady=(10,4));expression=tk.StringVar(value='0 9 * * MON-FRI');expression_entry=ttk.Entry(controls,textvariable=expression,font=('Consolas',13));expression_entry.grid(row=1,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,7))
    label(controls,tr('IANA TIMEZONE','ЧАСОВОЙ ПОЯС IANA'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=2,column=0,sticky='w',padx=14,pady=(0,3));label(controls,tr('START ISO DATE/TIME','НАЧАЛО ISO ДАТА/ВРЕМЯ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=2,column=1,sticky='w',padx=8,pady=(0,3));label(controls,tr('AMBIGUOUS LOCAL START','НЕОДНОЗНАЧНОЕ НАЧАЛО'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=2,column=2,sticky='w',padx=14,pady=(0,3))
    tz=tk.StringVar(value='UTC');start=tk.StringVar(value=datetime.now(timezone.utc).isoformat(timespec='seconds'));fold_values=[tr('Reject ambiguity','Отклонить неоднозначность'),tr('Earlier (fold 0)','Ранний (fold 0)'),tr('Later (fold 1)','Поздний (fold 1)')];fold=tk.StringVar(value=fold_values[0]);fold_map={fold_values[0]:None,fold_values[1]:0,fold_values[2]:1}
    tz_box=ttk.Combobox(controls,textvariable=tz,values=('UTC','Europe/Berlin','Europe/Moscow','America/New_York','Asia/Tokyo','Australia/Lord_Howe'));tz_box.grid(row=3,column=0,sticky='ew',padx=(14,6),pady=(0,6));start_entry=ttk.Entry(controls,textvariable=start);start_entry.grid(row=3,column=1,sticky='ew',padx=8,pady=(0,6));fold_box=ttk.Combobox(controls,textvariable=fold,values=fold_values,state='readonly',width=22);fold_box.grid(row=3,column=2,sticky='ew',padx=(6,14),pady=(0,6))
    options=tk.Frame(controls,bg=card);options.grid(row=4,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,6));count=tk.StringVar(value='10');horizon=tk.StringVar(value='366');inclusive=tk.BooleanVar(value=False);label(options,tr('Occurrences','Моментов'),fg=muted).pack(side='left');count_entry=ttk.Spinbox(options,from_=1,to=1000,textvariable=count,width=6);count_entry.pack(side='left',padx=(4,12));label(options,tr('Horizon (elapsed days)','Горизонт (суток)'),fg=muted).pack(side='left');horizon_entry=ttk.Spinbox(options,from_=1,to=3660,textvariable=horizon,width=6);horizon_entry.pack(side='left',padx=(4,12));include_check=ttk.Checkbutton(options,text=tr('Include exact start match','Включить точное начало'),variable=inclusive);include_check.pack(side='left')
    toolbar=tk.Frame(controls,bg=card);toolbar.grid(row=5,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,6));status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=6,column=0,columnspan=3,sticky='w',padx=14,pady=(0,3));message=label(controls,tr('Explain the expression or calculate exact wall-minute instants. Nothing is scheduled.','Разберите выражение или вычислите точные моменты локальных минут. Задачи не создаются.'),fg=muted,wraplength=950,justify='left');message.grid(row=7,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,4));progress=ttk.Progressbar(controls,mode='indeterminate');progress.grid(row=8,column=0,columnspan=3,sticky='ew',padx=14,pady=(0,11))
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=2);body.columnconfigure(1,weight=3);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=panel(body);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
    label(left,tr('INTERPRETATION · VIXIE-STYLE','ИНТЕРПРЕТАЦИЯ · VIXIE'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    explanation=tk.Text(left,width=30,height=6,wrap='word',bg=card,fg=fg,relief='flat',highlightthickness=0,padx=12,pady=4,state='disabled',font=('Segoe UI',10),spacing3=5);ex_scroll=ttk.Scrollbar(left,orient='vertical',command=explanation.yview);explanation.configure(yscrollcommand=ex_scroll.set);ex_scroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));explanation.pack(fill='both',expand=True,pady=(0,8))
    label(right,tr('NEXT EXACT OCCURRENCES','СЛЕДУЮЩИЕ ТОЧНЫЕ МОМЕНТЫ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    table=tk.Frame(right,bg=card);table.pack(fill='both',expand=True,padx=12,pady=(0,6));table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1);tree=ttk.Treeview(table,height=4,columns=('local','utc','fold','abbr'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('local',tr('Local time + offset','Местное время + пояс'),230,True),('utc','UTC',205,True),('fold','Fold',55,False),('abbr','TZ',64,False)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=50,stretch=stretch)
    tree.tag_configure('fold',foreground=amber)
    yscroll=ttk.Scrollbar(table,orient='vertical',command=tree.yview);xscroll=ttk.Scrollbar(table,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set);tree.grid(row=0,column=0,sticky='nsew');yscroll.grid(row=0,column=1,sticky='ns');xscroll.grid(row=1,column=0,sticky='ew')
    evidence=label(right,tr('Fold 0/1 marks the earlier/later distinct repeated local instant.','Fold 0/1 отмечает ранний/поздний момент повторяющегося локального времени.'),fg=muted,wraplength=570,justify='left');evidence.pack(fill='x',padx=12,pady=(0,9))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(9,0));label(footer,DST_NOTE[ru],bg=bg,fg=muted,font=('Segoe UI',9),wraplength=760,justify='left').pack(side='left')
    current=None;active=False;cancel_event=threading.Event();events=Queue()
    def show_text(value):explanation.configure(state='normal');explanation.delete('1.0','end');explanation.insert('end',value);explanation.configure(state='disabled')
    def clear_result():
        nonlocal current
        current=None
        for i in tree.get_children():tree.delete(i)
        save_button.configure(state='disabled');copy_button.configure(state='disabled')
    def explain():
        if active:return
        clear_result()
        try:cron=parse_cron(expression.get());show_text(describe(cron,language));status.configure(text=tr('EXPRESSION PARSED','ВЫРАЖЕНИЕ РАЗОБРАНО'),fg=accent)
        except ValueError as exc:show_text(str(exc));status.configure(text=tr('INVALID EXPRESSION','НЕВЕРНОЕ ВЫРАЖЕНИЕ'),fg=amber)
    def finish():
        nonlocal active
        active=False;progress.stop();calculate_button.configure(state='normal');explain_button.configure(state='normal');cancel_button.configure(state='disabled');expression_entry.configure(state='normal');tz_box.configure(state='normal');start_entry.configure(state='normal');fold_box.configure(state='readonly');count_entry.configure(state='normal');horizon_entry.configure(state='normal');include_check.configure(state='normal')
    def populate(result):
        nonlocal current
        current=result;show_text(describe(result.cron,language)+'\n\n'+tr('Timezone: ','Часовой пояс: ')+result.zone+'\n'+tr('Start: ','Начало: ')+result.start_local+'\n\n'+DST_NOTE[ru])
        for i in tree.get_children():tree.delete(i)
        for o in result.occurrences:tree.insert('','end',values=(o.local,o.utc,str(o.fold) if o.ambiguous_wall_time else '—',o.abbreviation or '—'),tags=('fold',) if o.ambiguous_wall_time else ())
        status.configure(text=tr('HORIZON EXHAUSTED','ГОРИЗОНТ ИСЧЕРПАН') if result.search_exhausted else tr('OCCURRENCES CALCULATED','МОМЕНТЫ РАССЧИТАНЫ'),fg=amber if result.search_exhausted else accent);message.configure(text=tr('Found: ','Найдено: ')+f'{len(result.occurrences)}/{result.requested_count} · '+tr('checked local dates: ','проверено дат: ')+str(result.examined_dates));evidence.configure(text=tr('Skipped / ambiguous wall minutes among checked dates: ','Пропущенные / неоднозначные минуты среди проверенных дат: ')+f'{result.skipped_wall_minutes_checked} / {result.ambiguous_wall_minutes_checked}');save_button.configure(state='normal');copy_button.configure(state='normal')
    def poll():
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='progress':
                    if not cancel_event.is_set():message.configure(text=tr('Examined local dates: ','Проверено локальных дат: ')+f'{data[0]}/{data[1]}')
                else:
                    finish()
                    if kind=='result' and not cancel_event.is_set():populate(data)
                    elif kind in ('result','cancelled'):status.configure(text=tr('CANCELLED','ОТМЕНЕНО'),fg=muted);message.configure(text=tr('Calculation cancelled.','Расчёт отменён.'))
                    else:status.configure(text=tr('ERROR','ОШИБКА'),fg=amber);message.configure(text=tr('Calculation failed. Check input or CLI.','Не удалось рассчитать. Проверьте ввод или CLI.'))
        except Empty:pass
        if active:root.after(100,poll)
    def calculate():
        nonlocal active
        if active:return
        clear_result()
        try:
            cron=parse_cron(expression.get());zone=load_zone(tz.get().strip());start_point=parse_start(start.get().strip(),zone,fold_map[fold.get()]);wanted=int(count.get());days=int(horizon.get())
            if not 1<=wanted<=1000 or not 1<=days<=3660:raise ValueError(tr('Count 1–1000; horizon 1–3660 days.','Число 1–1000; горизонт 1–3660 суток.'))
        except (ValueError,KeyError) as exc:status.configure(text=tr('INVALID INPUT','НЕВЕРНЫЙ ВВОД'),fg=amber);show_text(str(exc));return
        active=True;cancel_event.clear();include=inclusive.get();calculate_button.configure(state='disabled');explain_button.configure(state='disabled');cancel_button.configure(state='normal');expression_entry.configure(state='disabled');tz_box.configure(state='disabled');start_entry.configure(state='disabled');fold_box.configure(state='disabled');count_entry.configure(state='disabled');horizon_entry.configure(state='disabled');include_check.configure(state='disabled');status.configure(text=tr('CALCULATING','РАССЧИТЫВАЕМ'),fg=accent);show_text(describe(cron,language));progress.start(12)
        def worker():
            try:value=find_next(cron,zone,start_point,wanted,days,include,cancel_event.is_set,lambda a,b:events.put(('progress',(a,b))));events.put(('result',value))
            except Cancelled:events.put(('cancelled',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def cancel():
        if active:cancel_event.set();cancel_button.configure(state='disabled');status.configure(text=tr('CANCELLING','ОТМЕНА'),fg=muted);message.configure(text=tr('Stopping at the next search checkpoint.','Остановка на ближайшей контрольной точке.'))
    def save():
        if current is None:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON report','*.json')],initialfile='cron-desk-report.json')
        if not path:return
        try:export_new(path,current)
        except OSError:messagebox.showerror('CronDesk',tr('Choose a new report filename. Existing files are not overwritten.','Выберите новое имя отчёта. Существующие файлы не перезаписываются.'))
    def copy():
        if current is None:return
        root.clipboard_clear();root.clipboard_append(result_text(current,language));status.configure(text=tr('REPORT COPIED','ОТЧЁТ СКОПИРОВАН'),fg=accent)
    explain_button=ttk.Button(toolbar,text=tr('Explain','Объяснить'),command=explain);explain_button.pack(side='left');calculate_button=ttk.Button(toolbar,text=tr('Calculate next','Рассчитать'),style='Accent.TButton',command=calculate);calculate_button.pack(side='left',padx=6);cancel_button=ttk.Button(toolbar,text=tr('Cancel','Отмена'),state='disabled',command=cancel);cancel_button.pack(side='left');save_button=ttk.Button(footer,text=tr('Save JSON','Сохранить JSON'),state='disabled',command=save);save_button.pack(side='right');copy_button=ttk.Button(footer,text=tr('Copy report','Копировать отчёт'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(420,event.width-82));evidence.configure(wraplength=max(350,int(event.width*.55)-60))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(cancel_event.set(),root.destroy()));explain();root.mainloop();return 0
