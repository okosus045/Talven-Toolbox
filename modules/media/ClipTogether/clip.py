import tkinter as tk
from tkinter import messagebox
import socket, threading, secrets, time, hmac, queue, uuid
import obsws_python as obs

ui = tk.Tk()
ui.title("ClipTogether")
ui.configure(bg="#141322",padx=28,pady=24)
def field(name,hidden=False):
    tk.Label(ui,text=name,bg="#141322",fg="#ccc5fb").pack(anchor="w",pady=5)
    item=tk.Entry(ui,width=46,show="*" if hidden else "",font=("Arial",12))
    item.pack(fill="x",ipady=5)
    return item

tk.Label(ui,text="●  ClipTogether",font=("Arial",24,"bold"),bg="#141322",fg="#ab94ff").pack(anchor="w")
password=field("Пароль OBS WebSocket · localhost:4455",True)
key=field("Общий ключ команды · передай друзьям лично")
key.insert(0,secrets.token_hex(16))
peers=field("IPv4 друзей через запятую · LAN или VPN")
status=tk.StringVar(value="Сохранение отключено")
messages=queue.Queue()
sock=None
last=0
busy=False

def listen(s,secret):
    while True:
        try:
            data,addr=s.recvfrom(256)
            body,signature=data.rsplit(b".",1)
            if not hmac.compare_digest(hmac.digest(secret,body,"sha256").hex().encode(),signature):
                continue
            stamp,nonce=body.split(b":")
            if abs(time.time()-float(stamp))<8:
                messages.put(("clip",nonce))
        except ValueError:
            continue
        except OSError:
            return

def connect():
    global sock,secret,hosts
    try:
        secret=bytes.fromhex(key.get().strip())
        if len(secret)!=16:
            raise ValueError("Нужен ключ из 32 шестнадцатеричных символов")
        hosts=[str(__import__("ipaddress").IPv4Address(x.strip())) for x in peers.get().split(",") if x.strip()]
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        s.bind(("",41826))
    except (OSError,ValueError) as err:
        return messagebox.showerror("ClipTogether",str(err))
    sock=s
    for item in (key,peers,join):
        item.configure(state="disabled")
    threading.Thread(target=listen,args=(s,secret),daemon=True).start()
    status.set("Приём включён · для отключения закрой окно")
    save.configure(state="normal")

def broadcast():
    if not sock or busy or time.monotonic()-last<3:
        return
    nonce=uuid.uuid4().hex.encode()
    body=str(int(time.time())).encode()+b":"+nonce
    packet=body+b"."+hmac.digest(secret,body,"sha256").hex().encode()
    messages.put(("clip",nonce))
    for host in hosts:
        try:
            sock.sendto(packet,(host,41826))
        except OSError:
            messagebox.showwarning("ClipTogether","Не удалось отправить сигнал "+host)

def record(pwd):
    client=None
    try:
        client=obs.ReqClient(host="127.0.0.1",port=4455,password=pwd,timeout=4)
        client.save_replay_buffer()
        result="OBS принял локальную команду · "+time.strftime("%H:%M:%S")
    except Exception:
        result="Проверь пароль, WebSocket и буфер повтора OBS"
    finally:
        messages.put(("done",result))
        if client:
            client.disconnect()

seen={}
def poll():
    global last,busy
    while not messages.empty():
        kind,value=messages.get()
        if kind=="done":
            busy=False
            status.set(value)
            continue
        now=time.monotonic()
        for token in list(seen):
            if now-seen[token]>20:
                del seen[token]
        if value in seen or busy or now-last<3:
            continue
        seen[value]=last=now
        busy=True
        status.set("Запрос локальному OBS…")
        threading.Thread(target=record,args=(password.get(),),daemon=True).start()
    ui.after(80,poll)

join=tk.Button(ui,text="Разрешить сохранение повторов командой",command=connect)
join.pack(fill="x",pady=14)
save=tk.Button(ui,text="Сохранить момент   ·   F8",bg="#ad9aff",font=("Arial",14,"bold"),pady=12,command=broadcast,state="disabled")
save.pack(fill="x")
tk.Label(ui,textvariable=status,bg="#141322",fg="white").pack(pady=12)
ui.bind("<F8>",lambda e:broadcast())
poll()
ui.mainloop()
