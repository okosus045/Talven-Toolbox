"""Local native certificate viewer; name fields hidden until explicitly revealed."""
import json
from datetime import datetime,timezone
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .core import inspect,read_certificate
BG="#111820"; PANEL="#1b2834"; FG="#dce8f3"; ACCENT="#8fdad2"

def run():
    root=tk.Tk(); root.title("CertPeek | X.509 certificate"); root.geometry("900x690"); root.minsize(680,580); root.configure(bg=BG)
    style=ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame",background=BG); style.configure("TLabel",background=BG,foreground=FG,font=("Segoe UI",10))
    style.configure("TButton",background=PANEL,foreground=FG,padding=(11,7),font=("Segoe UI",10),borderwidth=0)
    style.map("TButton",background=[("active","#31485b")])
    style.configure("TEntry",fieldbackground=PANEL,foreground=FG,insertcolor=FG,padding=7)
    body=ttk.Frame(root,padding=20); body.pack(fill="both",expand=True)
    tk.Label(body,text="CertPeek",bg=BG,fg=FG,font=("Segoe UI",24,"bold")).pack(anchor="w")
    tk.Label(body,text="X.509  /  LOCAL CERTIFICATE REVIEW",bg=BG,fg=ACCENT,font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(0,12))
    ttk.Label(body,text="Inspect one PEM or DER certificate. Validity dates are not a trust verdict.").pack(anchor="w")
    toolbar=ttk.Frame(body); toolbar.pack(fill="x",pady=12)
    datestr=tk.StringVar(value=datetime.now(timezone.utc).date().isoformat())
    ttk.Label(toolbar,text="Date (UTC)").pack(side="left",padx=(8,5))
    entry=ttk.Entry(toolbar,textvariable=datestr,width=12); entry.pack(side="left")
    status=tk.StringVar(value="Select a certificate")
    tk.Label(body,textvariable=status,bg=BG,fg=ACCENT,font=("Segoe UI",14,"bold")).pack(anchor="w",pady=(4,9))
    output=tk.Text(body,bg=PANEL,fg=FG,wrap="word",relief="flat",padx=14,pady=14,height=12,font=("Cascadia Mono",10),state="disabled")
    output.pack(fill="both",expand=True)
    privacy=tk.StringVar(value="Subject, issuer and SANs are hidden.")
    ttk.Label(body,textvariable=privacy).pack(anchor="w",pady=(9,4))
    tk.Label(body,text="No network, chain verification, private key parsing, or certificate import.",bg=BG,fg=FG,wraplength=620).pack(anchor="w",pady=(4,0))
    data=None; report=None; revealed=False
    def render():
        output.configure(state="normal"); output.delete("1.0","end")
        if report is not None:
            for field,value in report.items():
                if field=="notice": continue
                output.insert("end",field.replace("_"," ").upper()+"\n")
                output.insert("end",(json.dumps(value,ensure_ascii=True,indent=2) if isinstance(value,dict) else str(value))+"\n\n")
        output.configure(state="disabled")
    def update():
        nonlocal report,revealed
        if data is None: return
        revealed=False
        try: report=inspect(data,datestr.get(),False)
        except ValueError as exc:
            report=None; render(); status.set("Unable to inspect"); copybtn.state(["disabled"]); revealbtn.state(["disabled"]); messagebox.showwarning("CertPeek",str(exc)); return
        status.set(report["validity_status"].replace("-"," ").upper())
        privacy.set("Subject, issuer and SANs are hidden.")
        revealbtn.configure(text="Reveal names"); revealbtn.state(["!disabled"]); copybtn.state(["!disabled"]); render()
    def load():
        nonlocal data,report,revealed
        path=filedialog.askopenfilename(title="Open certificate",filetypes=[("Certificates","*.cer *.crt *.pem *.der"),("All files","*.*")])
        if not path: return
        data=None; report=None; revealed=False; render(); copybtn.state(["disabled"]); revealbtn.state(["disabled"]); privacy.set("Subject, issuer and SANs are hidden.")
        try:
            candidate=read_certificate(path)
            inspect(candidate)  # Reject non-certificates before retaining input for date changes.
            data=candidate
        except ValueError as exc: status.set("Unable to inspect"); messagebox.showwarning("CertPeek",str(exc)); return
        update()
    def reveal():
        nonlocal report,revealed
        if report is None: return
        if revealed: update(); return
        try: report=inspect(data,datestr.get(),True)
        except ValueError as exc: messagebox.showwarning("CertPeek",str(exc)); return
        revealed=True; revealbtn.configure(text="Hide names"); privacy.set("Names are visible locally. Copy report still excludes them."); render()
    def copy_report():
        if report is None: return
        safe={k:v for k,v in report.items() if k!="local_reveal"}
        root.clipboard_clear(); root.clipboard_append(json.dumps(safe,ensure_ascii=True,indent=2))
    ttk.Button(toolbar,text="Open certificate…",command=load).pack(side="left",before=toolbar.winfo_children()[0])
    ttk.Button(toolbar,text="Check date",command=update).pack(side="left",padx=8)
    copybtn=ttk.Button(toolbar,text="Copy report",command=copy_report); copybtn.pack(side="right"); copybtn.state(["disabled"])
    revealbtn=ttk.Button(toolbar,text="Reveal names",command=reveal); revealbtn.pack(side="right",padx=6); revealbtn.state(["disabled"])
    root.mainloop()
