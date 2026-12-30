import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path, PureWindowsPath
import os, shutil, tempfile, uuid, zipfile, stat, threading, queue

root=tk.Tk()
root.title("GamePassport")
root.configure(bg="#101c24",padx=30,pady=30)
status=tk.StringVar(value="Закрой игру и приостанови облачную синхронизацию")
results=queue.Queue()
marker=b"GamePassport 1"
def check(path):
    if path == Path.home().resolve() or path.parent==path or path in Path.home().resolve().parents:
        raise ValueError("Выбери отдельную папку игры")
    info=path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&1024:
        raise ValueError("Ссылки и точки соединения не поддерживаются")

def export(source,out):
    if source in out.resolve().parents:
        raise ValueError("Сохрани архив вне папки игры")
    tmp=tempfile.NamedTemporaryFile(dir=out.parent,delete=False)
    tmp.close()
    try:
        with zipfile.ZipFile(tmp.name,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("format",marker)
            def fail(err):
                raise err
            for folder,dirs,files in os.walk(source,onerror=fail):
                for name in dirs+files:
                    p=Path(folder)/name
                    check(p)
                    if not (p.is_dir() or p.is_file()):
                        raise ValueError("Специальные файлы не поддерживаются")
                    z.write(p,"data/"+p.relative_to(source).as_posix())
        os.replace(tmp.name,out)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return "Архив создан · "+str(out)

def restore(archive,target):
    if target in archive.resolve().parents:
        raise ValueError("Перенеси архив за пределы папки назначения")
    backup=target.with_name(target.name+".backup-"+uuid.uuid4().hex[:10])
    stage=Path(tempfile.mkdtemp(dir=target.parent))
    try:
        with zipfile.ZipFile(archive) as z:
            if z.getinfo("format").file_size!=len(marker) or z.read("format")!=marker:
                raise ValueError("Неверный формат")
            if sum(i.file_size for i in z.infolist())>min(32*1024**3,shutil.disk_usage(stage).free):
                raise ValueError("Недостаточно места или объём больше 32 ГБ")
            count=0
            for item in z.infolist():
                if item.filename=="format":
                    continue
                prefix,*parts=item.filename.removesuffix("/").split("/")
                if prefix!="data" or not parts or any(not p or p.endswith((" ",".")) or
                    ":" in p or chr(92) in p or PureWindowsPath(p).is_reserved() for p in parts):
                    raise ValueError("Недопустимый путь в архиве")
                dest=stage.joinpath(*parts)
                if item.is_dir():
                    dest.mkdir(parents=True,exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(item) as src,dest.open("xb") as dst:
                        shutil.copyfileobj(src,dst)
                    count+=1
            if not count:
                raise ValueError("Архив пуст")
        target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            backup.rename(target)
            raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return "Восстановлено. Прежняя папка: "+str(backup)

def begin(load):
    archive=filedialog.askopenfilename(filetypes=[("GamePassport","*.zip")]) if load else None
    if load and not archive:
        return
    folder=filedialog.askdirectory(title="Папка игры для замены" if load else "Папка сохранений или настроек",mustexist=True)
    if not folder:
        return
    path=Path(folder)
    try:
        check(path)
    except Exception as err:
        return messagebox.showerror("GamePassport",str(err))
    if load:
        if not messagebox.askyesno("Замена папки",f"Заменить {path} целиком содержимым {archive}? Прежняя папка останется рядом."):
            return
    else:
        archive=filedialog.asksaveasfilename(defaultextension=".zip",initialfile=path.name+".zip")
        if not archive:
            return
    def worker():
        try:
            results.put(restore(Path(archive),path) if load else export(path,Path(archive)))
        except Exception as err:
            results.put("Ошибка: "+str(err))
    for btn in buttons:
        btn.configure(state="disabled")
    root.protocol("WM_DELETE_WINDOW",lambda:None)
    status.set("Обработка файлов…")
    threading.Thread(target=worker).start()
    poll()

def poll():
    if results.empty():
        return root.after(100,poll)
    status.set(results.get())
    root.protocol("WM_DELETE_WINDOW",root.destroy)
    for btn in buttons:
        btn.configure(state="normal")

tk.Label(root,text="◈  GamePassport",fg="#72e4ba",bg="#101c24",font=("Arial",24,"bold")).pack(anchor="w")
tk.Label(root,text="СОХРАНЕНИЯ    /    НАСТРОЙКИ",fg="white",bg="#101c24").pack(anchor="w",pady=14)
buttons=[]
for load,title in enumerate(["Упаковать папку игры","Восстановить из архива"]):
    btn=tk.Button(root,text=title,bg=["#72e4ba","#bedbff"][load],fg="#112332",relief="flat",pady=14,font=("Arial",13,"bold"),command=lambda mode=load:begin(mode))
    btn.pack(fill="x",pady=5)
    buttons.append(btn)
tk.Label(root,textvariable=status,wraplength=430,width=52,bg="#101c24",fg="white").pack(pady=18)
root.mainloop()
