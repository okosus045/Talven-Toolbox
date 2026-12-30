"""Native desktop interface. All inventory is local; output-only test tone on demand."""
from __future__ import annotations

from queue import Queue,Empty
from pathlib import Path
import sys
import threading
from .core import Cancelled,diagnose,safe_label
from .labels import FINDINGS,STATE,ROLES,TONE,local_report
from .tone import play_test_tone


def launch(language='en'):
    try:
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
    except ImportError:
        print('Tk unavailable; use CLI instead.',file=sys.stderr);return 2
    ru=int(language=='ru')
    def tr(en,rus):return rus if ru else en
    try:root=tk.Tk()
    except tk.TclError:print('No graphical display; use CLI instead.',file=sys.stderr);return 2
    bg,card,border,fg,muted,accent,amber='#111720','#1b2532','#314052','#f0f4fc','#aabbcc','#65c9f8','#f4bd73'
    root.title('AudioDoctor • 0.1.0');root.geometry('990x700');root.minsize(760,590);root.configure(bg=bg)
    root.option_add('*Font',('Segoe UI',10));style=ttk.Style(root);style.theme_use('clam')
    style.configure('TButton',background='#2b3a4b',foreground=fg,padding=(11,9),bordercolor=border,font=('Segoe UI',10,'bold'))
    style.map('TButton',background=[('active','#395067'),('disabled','#222d39')],foreground=[('disabled','#778293')])
    style.configure('Accent.TButton',background=accent,foreground='#12364b',bordercolor=accent)
    style.map('Accent.TButton',background=[('active','#95ddff'),('disabled','#2e4554')],foreground=[('disabled','#7895a5')])
    style.configure('Treeview',background=card,fieldbackground=card,foreground=fg,borderwidth=0,rowheight=34,font=('Segoe UI',10))
    style.configure('Treeview.Heading',background='#263749',foreground=muted,borderwidth=0,padding=7,font=('Segoe UI',9,'bold'))
    style.map('Treeview',background=[('selected','#345466')],foreground=[('selected',fg)])
    style.configure('Horizontal.TProgressbar',troughcolor='#34455b',background=accent,borderwidth=0,lightcolor=accent,darkcolor=accent)
    def label(parent,text='',**kw):return tk.Label(parent,text=text,bg=kw.pop('bg',card),fg=kw.pop('fg',fg),anchor='w',**kw)
    def panel(parent):return tk.Frame(parent,bg=card,highlightbackground=border,highlightthickness=1)
    shell=tk.Frame(root,bg=bg,padx=22,pady=16);shell.pack(fill='both',expand=True)
    mast=tk.Frame(shell,bg=bg);mast.pack(fill='x',pady=(0,12))
    label(mast,'AUDIODOCTOR',bg=bg,fg=accent,font=('Segoe UI',11,'bold')).pack(anchor='w')
    label(mast,tr('Check your audio path','Проверьте путь звука'),bg=bg,font=('Segoe UI',20,'bold')).pack(anchor='w',pady=(3,2))
    label(mast,tr('Read-only device inventory · virtual cable hints · output-only test','Устройства без изменения настроек · виртуальные кабели · тест выхода'),bg=bg,fg=muted).pack(anchor='w')
    controls=panel(shell);controls.pack(fill='x',pady=(0,10));toolbar=tk.Frame(controls,bg=card);toolbar.pack(fill='x',padx=13,pady=(11,6))
    status=label(controls,tr('READY','ГОТОВО'),fg=accent,font=('Segoe UI',10,'bold'));status.pack(anchor='w',padx=14,pady=(1,3))
    message=label(controls,tr('Select Scan devices. No microphone audio is recorded.','Нажмите «Проверить устройства». Микрофон не записывается.'),fg=muted,wraplength=870,justify='left');message.pack(fill='x',padx=14,pady=(0,6))
    progress=ttk.Progressbar(controls,mode='indeterminate');progress.pack(fill='x',padx=14,pady=(0,11))
    body=tk.Frame(shell,bg=bg);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
    left=panel(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,6));right=panel(body);right.grid(row=0,column=1,sticky='nsew',padx=(6,0))
    label(left,tr('DEVICES · LOCAL LABELS','УСТРОЙСТВА · ЛОКАЛЬНЫЕ ИМЕНА'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=10)
    tree=ttk.Treeview(left,columns=('name','flow','state','role'),show='headings',selectmode='browse')
    for key,title,width,stretch in [('name',tr('Device','Устройство'),160,True),('flow',tr('Type','Тип'),65,False),('state',tr('State','Статус'),90,False),('role',tr('Default','Основное'),95,True)]:
        tree.heading(key,text=title);tree.column(key,width=width,minwidth=60,stretch=stretch)
    tree.tag_configure('default',foreground='#8fe1ff');tree.tag_configure('unavailable',foreground='#f4bd73')
    scroll=ttk.Scrollbar(left,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));tree.pack(fill='both',expand=True,padx=(12,0),pady=(0,8))
    label(right,tr('WHAT TO CHECK','ЧТО ПРОВЕРИТЬ'),fg=muted,font=('Segoe UI',9,'bold')).pack(anchor='w',padx=12,pady=10)
    report=tk.Text(right,wrap='word',bg=card,fg=fg,insertbackground=fg,relief='flat',highlightthickness=0,padx=12,pady=4,state='disabled',font=('Segoe UI',10),spacing3=7)
    rscroll=ttk.Scrollbar(right,orient='vertical',command=report.yview);report.configure(yscrollcommand=rscroll.set);rscroll.pack(side='right',fill='y',padx=(0,6),pady=(0,8));report.pack(fill='both',expand=True,pady=(0,8))
    report.tag_configure('bullet',foreground=accent,font=('Segoe UI',10,'bold'))
    footer=tk.Frame(shell,bg=bg);footer.pack(fill='x',pady=(10,0))
    label(footer,tr('Shared reports omit device names and identifiers.','В общих отчётах скрыты имена и идентификаторы устройств.'),bg=bg,fg=muted,font=('Segoe UI',9)).pack(side='left')

    current=[];events=Queue();cancel=threading.Event();active=None
    def set_report(lines):
        report.configure(state='normal');report.delete('1.0','end')
        for line in lines:report.insert('end','•  ','bullet');report.insert('end',line+'\n\n')
        report.configure(state='disabled')
    set_report([tr('Scan to see the endpoint inventory. Default roles can differ between system sounds and calls.','Начните проверку, чтобы увидеть устройства. Основные устройства для звуков системы и звонков могут отличаться.')])
    def populate(value):
        for item in tree.get_children():tree.delete(item)
        for d in value.inventory.endpoints:
            name=safe_label(d.name)+('  ◇' if d.virtual else '')+('  ↻' if d.monitor else '')
            flow=tr('Output','Выход') if d.flow=='render' else tr('Input','Вход')
            state=STATE[d.state][ru]
            if d.state=='suspended':state=tr('Sleeping','Спит')
            roles=', '.join(ROLES.get(role,(role,role))[ru] for role in d.roles) or '—'
            tags=('default',) if d.roles else ('unavailable',) if d.state in ('unplugged','disabled','not_present') else ()
            tree.insert('','end',values=(name,flow,state,roles),tags=tags)
        set_report([FINDINGS[f][ru] for f in value.findings])
    def finish():
        nonlocal active
        active=None;progress.stop();scan_button.configure(state='normal');tone_button.configure(state='normal');cancel_button.configure(state='disabled')
    def poll():
        try:
            while True:
                kind,value=events.get_nowait();finish()
                if kind=='inventory' and not cancel.is_set():
                    current[:]=[value];populate(value)
                    status.configure(text=tr('SCAN COMPLETE','ПРОВЕРКА ЗАВЕРШЕНА') if value.inventory.complete else tr('PARTIAL INVENTORY','НЕПОЛНАЯ ПРОВЕРКА'),fg=accent if value.inventory.complete else amber)
                    message.configure(text=tr('Backend','Источник')+f': {value.inventory.backend} · '+str(len(value.inventory.endpoints))+tr(' endpoints',' устройств'))
                    save_button.configure(state='normal');copy_button.configure(state='normal')
                elif kind=='cancelled' or kind=='inventory' and cancel.is_set():
                    status.configure(text=tr('CANCELLED','ОТМЕНЕНО'),fg=muted);message.configure(text=tr('Scan stopped.','Проверка остановлена.'))
                elif kind=='tone':
                    status.configure(text=tr('OUTPUT TEST','ТЕСТ ВЫХОДА'),fg=accent if value=='playback_command_completed' else amber);message.configure(text=TONE[value][ru])
                    if value=='playback_command_completed':
                        heard=messagebox.askyesno('AudioDoctor',tr('Did you hear the gentle tone?','Вы услышали короткий тон?'))
                        message.configure(text=tr('Tone confirmed audible by you.','Вы подтвердили, что тон был слышен.') if heard else tr('Tone not heard. Check default output, mute and volume.','Тон не слышен. Проверьте выход, отключение звука и громкость.'))
                else:
                    status.configure(text=tr('ERROR','ОШИБКА'),fg=amber);message.configure(text=tr('Could not complete operation.','Не удалось завершить операцию.'))
        except Empty:pass
        if active:root.after(100,poll)
    def scan():
        nonlocal active
        if active:return
        active='scan';cancel.clear();current.clear();scan_button.configure(state='disabled');tone_button.configure(state='disabled');cancel_button.configure(state='normal');copy_button.configure(state='disabled');save_button.configure(state='disabled')
        for i in tree.get_children():tree.delete(i)
        set_report([]);status.configure(text=tr('SCANNING','ПРОВЕРЯЕМ'),fg=accent);message.configure(text=tr('Reading audio endpoint status…','Читаем состояние аудиоустройств…'));progress.start(12)
        def worker():
            try:events.put(('inventory',diagnose(cancel.is_set)))
            except Cancelled:events.put(('cancelled',None))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def stop():
        if active=='scan':cancel.set();cancel_button.configure(state='disabled');status.configure(text=tr('CANCELLING','ОТМЕНА'),fg=amber);message.configure(text=tr('Waiting for current device query.','Ожидаем текущий запрос устройств.'))
    def tone():
        nonlocal active
        if active:return
        if not messagebox.askokcancel('AudioDoctor',tr('Play a quiet 0.65-second tone on the default output? Lower your device volume first if necessary. No microphone will be used.','Воспроизвести тихий тон длиной 0,65 с на основном выходе? При необходимости сначала уменьшите громкость. Микрофон не используется.')):return
        active='tone';scan_button.configure(state='disabled');tone_button.configure(state='disabled');status.configure(text=tr('PLAYING TEST TONE','ВОСПРОИЗВОДИМ ТОН'),fg=accent);progress.start(12)
        def worker():
            try:events.put(('tone',play_test_tone()))
            except Exception:events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start();root.after(100,poll)
    def save():
        if not current:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON report','*.json')],initialfile='audio-doctor-report.json')
        if not path:return
        try:Path(path).write_text(current[0].to_json()+'\n',encoding='utf-8')
        except OSError:messagebox.showerror('AudioDoctor',tr('Could not save report.','Не удалось сохранить.'))
    def copy():
        if not current:return
        root.clipboard_clear();root.clipboard_append(local_report(current[0],language));status.configure(text=tr('REPORT COPIED (REDACTED)','ОТЧЁТ СКОПИРОВАН'),fg=accent)
    scan_button=ttk.Button(toolbar,text=tr('Scan devices','Проверить устройства'),style='Accent.TButton',command=scan);scan_button.pack(side='left')
    cancel_button=ttk.Button(toolbar,text=tr('Cancel','Отмена'),state='disabled',command=stop);cancel_button.pack(side='left',padx=6)
    tone_button=ttk.Button(toolbar,text=tr('Test output','Тест выхода'),command=tone);tone_button.pack(side='left')
    save_button=ttk.Button(toolbar,text=tr('Save JSON','Сохранить JSON'),state='disabled',command=save);save_button.pack(side='right')
    copy_button=ttk.Button(toolbar,text=tr('Copy report','Копировать отчёт'),state='disabled',command=copy);copy_button.pack(side='right',padx=6)
    def resize(event):
        if event.widget==root:message.configure(wraplength=max(400,event.width-82))
    root.bind('<Configure>',resize);root.protocol('WM_DELETE_WINDOW',lambda:(cancel.set(),root.destroy()));root.mainloop();return 0
