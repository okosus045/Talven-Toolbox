"""Native Tk routing table viewer, never changes host networking."""
import sys,threading
from queue import Queue,Empty
from .core import load_snapshot,compare,public_snapshot,public_comparison,export_new
from .backends import capture
def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
        root=tk.Tk()
    except Exception:print('No Tk graphical display; use CLI.',file=sys.stderr);return 2
    def tr(en,ru):return ru if language=='ru' else en
    bg,card,border,fg,muted,accent,amber='#111b28','#1d2b3d','#33475d','#f1f5ff','#b3c2d7','#9bdddb','#f0c47e'
    root.title('RouteView • 0.1.0');root.geometry('1110x750');root.minsize(1000,650);root.configure(bg=bg);root.option_add('*Font',('Segoe UI',10))
    style=ttk.Style(root);style.theme_use('clam');style.configure('TButton',background='#2e405b',foreground=fg,padding=(11,6),bordercolor=border,font=('Segoe UI',10,'bold'));style.map('TButton',background=[('active','#405e7e'),('disabled','#273143')],foreground=[('disabled','#8290a4')]);style.configure('Accent.TButton',background=accent,foreground='#15334d',bordercolor=accent);style.map('Accent.TButton',background=[('active','#b0ecea'),('disabled','#3d5065')],foreground=[('disabled','#929fb2')]);style.configure('TCheckbutton',background=card,foreground=fg);style.map('TCheckbutton',background=[('active',card)]);style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=29,font=('Segoe UI',10));style.configure('Treeview.Heading',background='#293e50',foreground=muted,borderwidth=0,padding=7,font=('Segoe UI',9,'bold'));style.map('Treeview',background=[('selected','#36596d')],foreground=[('selected',fg)]);style.configure('Horizontal.TProgressbar',troughcolor='#344e60',background=accent,borderwidth=0)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor=kw.pop('anchor','w'),**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=14);shell.pack(fill='both',expand=True)
    label(shell,'ROUTEVIEW',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w')
    label(shell,tr('Local routing table','Локальная таблица маршрутов'),bg=bg,font=('Segoe UI',24,'bold')).pack(anchor='w',pady=(4,2))
    label(shell,tr('Capture · compare · no network requests or configuration changes','Снимок · сравнение · без сетевых запросов и изменения настроек'),bg=bg,fg=muted).pack(anchor='w',pady=(0,12))
    controls=panel(shell);controls.pack(fill='x',pady=(0,12))
    buttons=tk.Frame(controls,bg=card);buttons.pack(fill='x',padx=14,pady=(12,8))
    widgets=[]
    def button(text,command,side='left',accented=False):
        w=ttk.Button(buttons,text=text,command=command,style='Accent.TButton' if accented else 'TButton');w.pack(side=side,padx=(0,7));widgets.append(w);return w
    capture_btn=button(tr('Capture current','Снимок сейчас'),lambda:start(),accented=True)
    stop_btn=ttk.Button(buttons,text=tr('Stop','Стоп'),command=lambda:cancel.set(),state='disabled');stop_btn.pack(side='left',padx=(0,7))
    base_btn=button(tr('Use current as baseline','Текущий → базовый'),lambda:use_base())
    load_base=button(tr('Load baseline','Открыть базовый'),lambda:load(True))
    load_current=button(tr('Load current','Открыть текущий'),lambda:load(False))
    compare_btn=button(tr('Compare','Сравнить'),lambda:compare_now())
    second=tk.Frame(controls,bg=card);second.pack(fill='x',padx=14,pady=(0,7));local_ids=tk.BooleanVar(value=True);raw_export=tk.BooleanVar(value=False);defaults_only=tk.BooleanVar(value=False)
    ttk.Checkbutton(second,text=tr('Show local identifiers','Показать локальные адреса'),variable=local_ids,command=lambda:render()).pack(side='left')
    ttk.Checkbutton(second,text=tr('Default routes only','Только маршруты по умолчанию'),variable=defaults_only,command=lambda:render()).pack(side='left',padx=12)
    ttk.Checkbutton(second,text=tr('Export raw identifiers','Экспорт с адресами'),variable=raw_export).pack(side='left')
    save=ttk.Button(second,text=tr('Export view','Экспорт'),command=lambda:export(),state='disabled');save.pack(side='right')
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.pack(fill='x',padx=14,pady=(0,3))
    meta=label(controls,tr('No snapshot yet. Select a current route table or load saved snapshots.','Снимков пока нет. Снимите текущую таблицу или загрузите сохранённые снимки.'),fg=muted,wraplength=1000,justify='left');meta.pack(fill='x',padx=14,pady=(0,5))
    progress=ttk.Progressbar(controls,mode='indeterminate');progress.pack(fill='x',padx=14,pady=(0,10))
    body=panel(shell);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=1);body.rowconfigure(1,weight=1)
    label(body,tr('ROUTES AND CHANGES','МАРШРУТЫ И ИЗМЕНЕНИЯ'),fg=muted,font=('Segoe UI',9,'bold')).grid(row=0,column=0,sticky='w',padx=12,pady=9)
    tree=ttk.Treeview(body,columns=('change','destination','gateway','interface','metric','ifmetric','table','kind'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('change',tr('Change','Изм.'),65,False),('destination',tr('Destination','Назначение'),190,True),('gateway',tr('Gateway','Шлюз'),160,True),('interface',tr('Interface','Интерфейс'),145,True),('metric',tr('Metric','Метрика'),70,False),('ifmetric',tr('If metric','Мет. инт.'),80,False),('table',tr('Table','Таблица'),90,False),('kind',tr('Type','Тип'),95,False)]:
        tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('added',foreground='#9bdddb');tree.tag_configure('removed',foreground='#f0c47e')
    ys=ttk.Scrollbar(body,orient='vertical',command=tree.yview);xs=ttk.Scrollbar(body,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);tree.grid(row=1,column=0,sticky='nsew',padx=(12,0));ys.grid(row=1,column=1,sticky='ns',padx=(0,10));xs.grid(row=2,column=0,sticky='ew',padx=(12,0),pady=(0,9))
    label(shell,tr('Metrics do not identify the active route by themselves. Redacted snapshots cannot be compared separately.','Метрики сами по себе не определяют активный маршрут. Отдельные обезличенные снимки не сравниваются.'),bg=bg,fg=amber,wraplength=1040,justify='left').pack(fill='x',pady=(8,0))
    events=Queue();cancel=threading.Event();active=False;baseline=None;current=None;comparison=None
    def busy(on):
        nonlocal active
        active=on
        for w in widgets:w.configure(state='disabled' if on else 'normal')
        stop_btn.configure(state='normal' if on else 'disabled')
        if on:progress.start(12)
        else:progress.stop()
        save.configure(state='normal' if not on and current else 'disabled')
    def render():
        tree.delete(*tree.get_children())
        if not current:return
        if comparison:
            doc=public_comparison(comparison,identifiers=local_ids.get())
            groups=[('added',doc['added']),('removed',doc['removed'])]
            title=tr('COMPARISON','СРАВНЕНИЕ');text=f'+{len(comparison.added)} / −{len(comparison.removed)}  ·  {tr("Exact common","Совпало")}: {comparison.common}  ·  '+(tr('same backend and full coverage','одинаковый источник и полный охват') if comparison.comparable else tr('coverage/status differs or partial; interpret cautiously','разный/неполный охват или статус; сравнивайте осторожно'))
        else:
            doc=public_snapshot(current,identifiers=local_ids.get());groups=[('',doc['routes'])];title=current.status.upper();text=f'{current.backend}  ·  {"/".join(current.coverage) or "—"}  ·  {len(current.routes)} {tr("routes","маршрутов")}  ·  {sum(r.is_default for r in current.routes)} {tr("defaults","по умолчанию")}  ·  {current.captured}  ·  '+', '.join(current.notes)
        if baseline:text+='  ·  '+tr('Baseline: ','Базовый: ')+baseline.captured
        status.configure(text=title);meta.configure(text=text)
        for tag,rows in groups:
            for r in rows:
                default=r.get('default',r['destination'].endswith('/0'))
                if defaults_only.get() and not default:continue
                vals=(('+' if tag=='added' else '−' if tag=='removed' else ''),r['destination'],r['gateway'] if r['gateway'] is not None else '—',r['interface'] if r['interface'] is not None else '—',r['metric'] if r['metric'] is not None else '—',r['interface_metric'] if r['interface_metric'] is not None else '—',r['table'] if r['table'] is not None else '—',r['kind'] if r['kind'] is not None else '—')
                tree.insert('','end',values=vals,tags=(tag,))
    def start():
        if active:return
        cancel.clear();busy(True);status.configure(text=tr('CAPTURING','СНИМОК'));meta.configure(text=tr('Reading local route table…','Чтение локальной таблицы…'))
        def task():
            try:events.put(('ok',capture(cancel)))
            except Exception as e:events.put(('error',str(e)))
        threading.Thread(target=task,daemon=True).start()
    def poll():
        nonlocal current,comparison
        try:
            kind,value=events.get_nowait();busy(False)
            if kind=='ok':current=value;comparison=None;render();busy(False)
            else:status.configure(text=tr('ERROR','ОШИБКА'));meta.configure(text=value)
        except Empty:pass
        root.after(100,poll)
    def use_base():
        nonlocal baseline,comparison
        if current:baseline=current;comparison=None;render()
    def load(is_base):
        nonlocal baseline,current,comparison
        p=filedialog.askopenfilename(parent=root,filetypes=[('JSON','*.json')])
        if not p:return
        try:snap=load_snapshot(p)
        except (OSError,ValueError) as e:messagebox.showerror('RouteView',str(e),parent=root);return
        if is_base:baseline=snap
        else:current=snap
        comparison=None;render();busy(False)
        if is_base and not current:meta.configure(text=tr('Baseline loaded. Capture or load current snapshot.','Базовый снимок загружен. Снимите или откройте текущий.'))
    def compare_now():
        nonlocal comparison
        if not baseline or not current:messagebox.showwarning('RouteView',tr('Select both snapshots.','Выберите оба снимка.'),parent=root);return
        comparison=compare(baseline,current);render()
    def export():
        if not current:return
        raw=raw_export.get()
        if raw and not messagebox.askyesno('RouteView',tr('Include local IP addresses and interface aliases in this private file?','Включить локальные IP и имена интерфейсов в закрытый файл?'),parent=root):return
        p=filedialog.asksaveasfilename(parent=root,defaultextension='.json',filetypes=[('JSON','*.json')])
        if p:
            try:export_new(public_comparison(comparison,identifiers=raw) if comparison else public_snapshot(current,identifiers=raw),p)
            except OSError as e:messagebox.showerror('RouteView',str(e),parent=root)
    root.protocol('WM_DELETE_WINDOW',lambda:(cancel.set(),root.destroy()));root.after(100,poll);root.mainloop();return 0
