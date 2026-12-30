"""Native migration evidence workspace. No background network checks."""
from __future__ import annotations
from queue import Queue,Empty
import threading
import sys
import json
from pathlib import Path
from .core import Cancelled,capture,compare,load_snapshot,parse_endpoint,save_snapshot,validate_endpoints
from .labels import CODES,DNS,PROBE,snapshot_text,comparison_text


def parse_lines(value):
    endpoints=[]
    for number,line in enumerate(value.splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'):continue
        parts=line.split(maxsplit=1)
        if len(parts)!=2:raise ValueError(f'Line {number}: protocol and alias=host expected')
        endpoints.append(parse_endpoint(parts[0].lower(),parts[1],f'{parts[0].lower()}-{number}'))
    validate_endpoints(endpoints)
    return endpoints


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber='#111821','#1c2736','#304157','#f2f6fc','#aabbcc','#7ccdf0','#f5bd75'
    root.title('ServerPassport • 0.1.0');root.geometry('1060x760');root.minsize(850,640);root.configure(bg=bg)
    root.option_add('*Font',('Segoe UI',10));style=ttk.Style(root);style.theme_use('clam')
    style.configure('TButton',background='#2b3b4e',foreground=fg,padding=(10,8),bordercolor=border,font=('Segoe UI',10,'bold'))
    style.map('TButton',background=[('active','#39536b'),('disabled','#222d39')],foreground=[('disabled','#778293')])
    style.configure('Accent.TButton',background=accent,foreground='#12364b',bordercolor=accent)
    style.map('Accent.TButton',background=[('active','#96deff'),('disabled','#2c4655')],foreground=[('disabled','#7895a5')])
    style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=32,font=('Segoe UI',10))
    style.configure('Treeview.Heading',background='#293a4f',foreground=muted,borderwidth=0,padding=6,font=('Segoe UI',9,'bold'))
    style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)])
    style.configure('Horizontal.TProgressbar',troughcolor='#34455b',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12))
    label(mast,'SERVERPASSPORT',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w')
    label(mast,tr('Evidence before and after a migration','Сравнение до и после миграции'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2))
    label(mast,tr('Read-only observations · no SSH authentication · no network changes','Только наблюдения · без входа по SSH · без изменения сети'),bg=bg,fg=muted).pack(anchor='w')
    top=panel(shell);top.pack(fill='x',pady=(0,10));top.columnconfigure(0,weight=1);top.columnconfigure(1,weight=1)
    label(top,tr('EXPLICIT PUBLIC ENDPOINTS · ONE PER LINE','ПУБЛИЧНЫЕ ТОЧКИ · ПО ОДНОЙ НА СТРОКУ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,columnspan=2,sticky='w',padx=14,pady=(10,4))
    inputs=tk.Text(top,height=4,bg=bg,fg=fg,insertbackground=fg,relief='flat',highlightbackground=border,highlightthickness=1,padx=9,pady=5,wrap='none',font=('Consolas',10))
    inputs.grid(row=1,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,4));inputs.insert('end','# https web=example.com:443\n# ssh node=example.com:22\n# dns site=example.com')
    label(top,tr('Use identical aliases before/after (the host or port may change). Remove # to enable a line.','Используйте одинаковые имена до/после (адрес или порт может меняться). Удалите # для активации строки.'),fg=muted,font=('Segoe UI',9),wraplength=950,justify='left').grid(row=2,column=0,columnspan=2,sticky='w',padx=14,pady=(0,6))
    toolbar=tk.Frame(top,bg=card);toolbar.grid(row=3,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,8))
    baseline_panel=tk.Frame(top,bg=card);baseline_panel.grid(row=4,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,7))
    baseline_text=label(baseline_panel,tr('Baseline: not loaded','До: не загружено'),fg=muted);baseline_text.pack(side='left')
    current_text=label(baseline_panel,tr('Current: not loaded','После: не загружено'),fg=muted);current_text.pack(side='right')
    status=label(top,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.grid(row=5,column=0,columnspan=2,sticky='w',padx=14,pady=(0,3))
    message=label(top,tr('Capture your selected endpoints, or load two saved snapshots offline.','Проверьте выбранные точки или загрузите два сохранённых снимка без сети.'),fg=muted,wraplength=950,justify='left');message.grid(row=6,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,4))
    progress=ttk.Progressbar(top,mode='indeterminate');progress.grid(row=7,column=0,columnspan=2,sticky='ew',padx=14,pady=(0,11))
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=panel(body);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
    label(left,tr('CURRENT EVIDENCE · LOCAL','ТЕКУЩИЕ НАБЛЮДЕНИЯ · ЛОКАЛЬНО'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    tree=ttk.Treeview(left,columns=('name','kind','dns','probe'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('name',tr('Alias','Имя'),95,True),('kind',tr('Protocol','Протокол'),65,False),('dns','DNS',115,True),('probe',tr('Observation','Наблюдение'),175,True)]:tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('okay',foreground='#9ce7c7');tree.tag_configure('warn',foreground=amber)
    scroll=ttk.Scrollbar(left,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));tree.pack(fill='both',expand=True,padx=(12,0),pady=(0,8))
    label(right,tr('DETAILS / COMPARISON','ПОДРОБНОСТИ / СРАВНЕНИЕ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=9)
    detail=tk.Text(right,wrap='word',bg=card,fg=fg,relief='flat',highlightthickness=0,padx=12,pady=4,state='disabled',font=('Segoe UI',10),spacing3=5)
    dscroll=ttk.Scrollbar(right,orient='vertical',command=detail.yview);detail.configure(yscrollcommand=dscroll.set);dscroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));detail.pack(fill='both',expand=True,pady=(0,8))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(10,0))
    label(footer,tr('Full snapshots are private. Shared reports omit aliases, IPs and fingerprints.','Полные снимки приватны. Общие отчёты скрывают имена, IP и отпечатки.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')
    baseline=None;current=None;comparison=None;active=False;cancel_event=threading.Event();events=Queue()
    def display(text):detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',text);detail.configure(state='disabled')
    display(tr('SSH keys obtained by keyscan are unauthenticated observations. Verify changed fingerprints through a trusted provider or console before login.','Ключи SSH из keyscan являются непроверенными наблюдениями. Перед входом сверяйте изменившиеся отпечатки через доверенную консоль или провайдера.'))
    def refresh():
        nonlocal comparison
        comparison=compare(baseline,current) if baseline and current else None
        baseline_text.configure(text=(tr('Baseline: ','До: ')+ baseline.captured_utc[:19] if baseline else tr('Baseline: not loaded','До: не загружено')))
        current_text.configure(text=(tr('Current: ','После: ')+current.captured_utc[:19] if current else tr('Current: not loaded','После: не загружено')))
        for item in tree.get_children():tree.delete(item)
        if current:
            for i,o in enumerate(current.observations):
                probe=PROBE[o.probe_state][ru]+(f' · {o.http_status}' if o.http_status is not None else '')
                tree.insert('','end',iid=str(i),values=(o.endpoint.alias,o.endpoint.kind,DNS[o.dns_state][ru],probe),tags=('okay',) if o.probe_state in ('https_response','dns_only','ssh_keys_observed_unverified') and o.addresses else ('warn',))
            display(comparison_text(comparison,language,True) if comparison else snapshot_text(current,language,True))
        save_button.configure(state='normal' if current and not active else 'disabled');as_base_button.configure(state='normal' if current and not active else 'disabled');copy_button.configure(state='normal' if current and not active else 'disabled');report_button.configure(state='normal' if current and not active else 'disabled')
        if comparison:
            changed=any('ssh_observed_keys_changed_verify_out_of_band' in c.codes for c in comparison.changes)
            status.configure(text=tr('SSH KEYS CHANGED — VERIFY','SSH-КЛЮЧИ ИЗМЕНИЛИСЬ — ПРОВЕРЬТЕ') if changed else tr('COMPARISON READY','СРАВНЕНИЕ ГОТОВО'),fg=amber if changed else accent)
    def selected(_=None):
        if current and tree.selection():
            index=int(tree.selection()[0]);o=current.observations[index]
            matches=[c for c in comparison.changes if c.endpoint==o.endpoint.alias] if comparison else []
            text=snapshot_text(type(current)(current.captured_utc,(o,)),language,True)
            if matches:text+='\n\n'+'\n'.join('• '+CODES[code][ru] for code in matches[0].codes)
            display(text)
    tree.bind('<<TreeviewSelect>>',selected)
    def finish():
        nonlocal active
        active=False;progress.stop();capture_button.configure(state='normal');cancel_button.configure(state='disabled');inputs.configure(state='normal');load_base_button.configure(state='normal');load_current_button.configure(state='normal')
    def poll():
        nonlocal current
        try:
            while True:
                kind,data=events.get_nowait()
                if kind=='progress':
                    if not cancel_event.is_set():message.configure(text=tr('Checking: ','Проверяем: ')+data[0]+' · '+data[1].upper())
                else:
                    finish()
                    if kind=='capture' and not cancel_event.is_set():
                        current=data;status.configure(text=tr('SNAPSHOT READY','СНИМОК ГОТОВ'),fg=accent);message.configure(text=tr('Observations captured. Save a private snapshot or compare with a baseline.','Наблюдения получены. Сохраните приватный снимок или сравните с исходным.'))
                    elif kind in ('capture','cancelled'):
                        status.configure(text=tr('CANCELLED','ОТМЕНЕНО'),fg=muted);message.configure(text=tr('No further stages started. Previous snapshot retained.','Новые этапы не запускались. Предыдущий снимок сохранён.'))
                    else:status.configure(text=tr('ERROR','ОШИБКА'),fg=amber);message.configure(text=tr('Capture failed. Check CLI.','Не удалось получить снимок. Проверьте CLI.'))
                    refresh()
        except Empty:pass
        if active:root.after(100,poll)
    def start():
        nonlocal active
        if active:return
        try:endpoints=parse_lines(inputs.get('1.0','end'))
        except ValueError as exc:messagebox.showerror('ServerPassport',str(exc));return
        active=True;cancel_event.clear();capture_button.configure(state='disabled');cancel_button.configure(state='normal');inputs.configure(state='disabled');load_base_button.configure(state='disabled');load_current_button.configure(state='disabled')
        for button in (as_base_button,save_button,copy_button,report_button):button.configure(state='disabled')
        status.configure(text=tr('CAPTURING','ПРОВЕРКА'),fg=accent);progress.start(12)
        def worker():
            try:events.put(('capture',capture(endpoints,cancelled=cancel_event.is_set,progress=lambda a,b:events.put(('progress',(a,b))))))
            except Cancelled:events.put(('cancelled',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active:cancel_event.set();cancel_button.configure(state='disabled');status.configure(text=tr('CANCELLING','ОТМЕНА'),fg=amber);message.configure(text=tr('Waiting for current bounded request.','Ожидаем текущий ограниченный запрос.'))
    def load(which):
        nonlocal baseline,current
        if active:return
        path=filedialog.askopenfilename(filetypes=[('JSON snapshot','*.json')]);
        if not path:return
        try:value=load_snapshot(path)
        except (ValueError,OSError) as exc:messagebox.showerror('ServerPassport',str(exc));return
        if which=='baseline':baseline=value
        else:current=value
        status.configure(text=tr('LOADED','ЗАГРУЖЕНО'),fg=accent);message.configure(text=tr('Snapshot loaded locally without network requests.','Снимок загружен локально без запросов к сети.'));refresh()
    def as_baseline():
        nonlocal baseline
        if current and not active:baseline=current;refresh()
    def save():
        if not current:return
        if not messagebox.askokcancel('ServerPassport',tr('Private snapshot contains hostnames, public addresses and fingerprints. Keep it private.','Приватный снимок содержит имена, публичные IP и отпечатки. Не публикуйте его.')):return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Private JSON snapshot','*.json')],initialfile='server-snapshot.json')
        if not path:return
        try:save_snapshot(path,current)
        except OSError as exc:messagebox.showerror('ServerPassport',tr('Choose a new filename; snapshots never overwrite existing files.','Выберите новое имя; снимки не перезаписывают существующие файлы.'))
    def shared_text():return comparison_text(comparison,language) if comparison else snapshot_text(current,language)
    def copy():
        if current:root.clipboard_clear();root.clipboard_append(shared_text());status.configure(text=tr('REDACTED REPORT COPIED','ОТЧЁТ СКОПИРОВАН'),fg=accent)
    def export():
        if not current:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Redacted JSON','*.json')],initialfile='server-report.json')
        if not path:return
        try:Path(path).write_text((comparison.to_json() if comparison else json.dumps(current.redacted(),indent=2))+'\n',encoding='utf-8')
        except OSError:messagebox.showerror('ServerPassport',tr('Could not save report.','Не удалось сохранить.'))
    capture_button=ttk.Button(toolbar,text=tr('Capture','Проверить'),style='Accent.TButton',command=start);capture_button.pack(side='left')
    cancel_button=ttk.Button(toolbar,text=tr('Cancel','Отмена'),command=stop,state='disabled');cancel_button.pack(side='left',padx=5)
    load_base_button=ttk.Button(toolbar,text=tr('Load before','Загрузить до'),command=lambda:load('baseline'));load_base_button.pack(side='left',padx=3)
    load_current_button=ttk.Button(toolbar,text=tr('Load after','Загрузить после'),command=lambda:load('current'));load_current_button.pack(side='left',padx=3)
    as_base_button=ttk.Button(toolbar,text=tr('Use as before','Взять за «до»'),command=as_baseline,state='disabled');as_base_button.pack(side='left',padx=3)
    save_button=ttk.Button(toolbar,text=tr('Save snapshot','Снимок'),command=save,state='disabled');save_button.pack(side='right')
    report_button=ttk.Button(footer,text=tr('Save redacted JSON','Сохранить отчёт'),command=export,state='disabled');report_button.pack(side='right')
    copy_button=ttk.Button(footer,text=tr('Copy report','Копировать отчёт'),command=copy,state='disabled');copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(400,event.width-82))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(cancel_event.set(),root.destroy()));root.mainloop();return 0
