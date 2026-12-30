"""Native exact timecode calculator."""
from .core import RATES,rate_of,parse,result,from_seconds,offset,duration
def launch():
    import tkinter as tk
    from tkinter import ttk
    bg="#10161e";panel="#1a2634";line="#314353";fg="#e7edf5";muted="#a2afbf";teal="#64d8c6";amber="#f4bd78"
    app=tk.Tk();app.title("TimecodeDesk");app.geometry("840x640");app.minsize(630,550);app.configure(bg=bg)
    sty=ttk.Style(app);sty.theme_use("clam");sty.configure(".",background=bg,foreground=fg,font=("Segoe UI",10))
    sty.configure("TButton",background=panel,padding=(11,9),relief="flat");sty.map("TButton",background=[("active",line),("disabled",bg)],foreground=[("disabled",muted)])
    sty.configure("Primary.TButton",background=teal,foreground=bg,font=("Segoe UI",10,"bold"));sty.map("Primary.TButton",background=[("active","#93eadc"),("disabled",panel)])
    sty.configure("TEntry",fieldbackground=panel,foreground=fg);sty.configure("TCombobox",fieldbackground=panel,foreground=fg)
    sty.configure("Panel.TFrame",background=panel);sty.configure("TCheckbutton",background=bg,foreground=fg)
    root=ttk.Frame(app,padding=22);root.pack(fill="both",expand=True)
    head=ttk.Frame(root);head.pack(fill="x")
    ttk.Label(head,text="TimecodeDesk",font=("Segoe UI",24,"bold")).pack(side="left")
    status=tk.StringVar(value="●  EXACT ARITHMETIC");ttk.Label(head,textvariable=status,foreground=teal).pack(side="right")
    ttk.Label(root,text="Frame and timecode conversion • no media files or playback",foreground=muted).pack(anchor="w",pady=(0,12))
    settings=ttk.Frame(root);settings.pack(fill="x")
    rat=tk.StringVar(value="29.97");drop=tk.BooleanVar(value=True);mode=tk.StringVar(value="Timecode → frame")
    ratebox=ttk.Combobox(settings,textvariable=rat,values=tuple(RATES),state="readonly",width=9);ratebox.pack(side="left")
    ratebox.bind("<<ComboboxSelected>>",lambda _:update_rate())
    d=ttk.Checkbutton(settings,text="Drop-frame",variable=drop,command=lambda:update_mode());d.pack(side="left",padx=8)
    exact=tk.StringVar();ttk.Label(settings,textvariable=exact,foreground=muted).pack(side="left")
    ttk.Label(root,text="OPERATION",foreground=muted).pack(anchor="w",pady=(15,5))
    modes=("Timecode → frame","Frame → timecode","Seconds → timecode","Frame offset","Duration")
    m=ttk.Combobox(root,textvariable=mode,values=modes,state="readonly");m.pack(fill="x");m.bind("<<ComboboxSelected>>",lambda _:update_mode())
    fields=ttk.Frame(root);fields.pack(fill="x",pady=12);fields.columnconfigure(1,weight=1)
    first=tk.StringVar();second=tk.StringVar();first_label=tk.StringVar();second_label=tk.StringVar();rounding=tk.StringVar(value="exact");inclusive=tk.BooleanVar()
    ttk.Label(fields,textvariable=first_label).grid(row=0,column=0,padx=(0,14),sticky="w")
    ent=ttk.Entry(fields,textvariable=first,font=("Consolas",14));ent.grid(row=0,column=1,sticky="ew",pady=4)
    lab2=ttk.Label(fields,textvariable=second_label);lab2.grid(row=1,column=0,sticky="w")
    ent2=ttk.Entry(fields,textvariable=second,font=("Consolas",14));ent2.grid(row=1,column=1,sticky="ew",pady=4)
    roundingbox=ttk.Combobox(fields,textvariable=rounding,values=("exact","floor","ceil","nearest"),state="readonly");roundingbox.grid(row=1,column=1,sticky="ew",pady=4)
    incl=ttk.Checkbutton(fields,text="Inclusive both endpoints",variable=inclusive);incl.grid(row=2,column=1,sticky="w",pady=4)
    btn=ttk.Frame(root);btn.pack(fill="x")
    ttk.Button(btn,text="Calculate",style="Primary.TButton",command=lambda:calc()).pack(side="left")
    hint=tk.StringVar();ttk.Label(btn,textvariable=hint,foreground=muted).pack(side="left",padx=10)
    output=ttk.Frame(root,style="Panel.TFrame",padding=(16,14));output.pack(fill="both",expand=True,pady=14)
    outtc=tk.StringVar(value="—");outframe=tk.StringVar(value="—");outseconds=tk.StringVar(value="—");outapprox=tk.StringVar(value="—")
    for title,var in (("TIMECODE",outtc),("FRAME NUMBER / COUNT",outframe),("EXACT SECONDS",outseconds),("DECIMAL SECONDS (APPROX.)",outapprox)):
        tk.Label(output,text=title,bg=panel,fg=muted,font=("Segoe UI",9)).pack(anchor="w")
        tk.Label(output,textvariable=var,bg=panel,fg=teal if title=="TIMECODE" else fg,font=("Consolas",17,"bold")).pack(anchor="w",pady=(0,5))
    note=tk.StringVar(value="Elapsed timecode: no 24-hour wrap. Frame zero is 00:00:00:00 (NDF) or 00:00:00;00 (DF).")
    ttk.Label(root,textvariable=note,foreground=muted,wraplength=790).pack(anchor="w")
    def update_rate():
        r=RATES[rat.get()]
        if not r.drop:drop.set(False)
        d.configure(state="normal" if r.drop else "disabled")
        exact.set(f"{r.exact} FPS / nominal {r.nominal}")
        update_mode()
    def update_mode():
        op=mode.get();sep=";" if drop.get() else ":"
        lab2.grid_remove();ent2.grid_remove();roundingbox.grid_remove();incl.grid_remove()
        if op==modes[1]:first_label.set("Frame integer");first.set("1800")
        elif op==modes[2]:
            first_label.set("Exact seconds");first.set("60");second_label.set("Rounding");lab2.grid();roundingbox.grid()
        else:
            first_label.set("Timecode" if op!=modes[4] else "Start timecode");first.set(f"00:00:00{sep}00")
            if op==modes[3]:second_label.set("Signed frame offset");second.set("1800");lab2.grid();ent2.grid()
            elif op==modes[4]:second_label.set("End timecode");second.set(f"00:00:10{sep}00");lab2.grid();ent2.grid();incl.grid()
        hint.set("Drop labels skip frame numbers, never actual frames." if drop.get() else "Non-drop labels follow nominal count.")
    def calc():
        op=mode.get();r=rat.get();df=drop.get()
        try:
            if op==modes[0]:res=result(parse(first.get(),r,df),r,df)
            elif op==modes[1]:res=result(int(first.get()),r,df)
            elif op==modes[2]:res=result(from_seconds(first.get(),r,rounding.get()),r,df)
            elif op==modes[3]:res=offset(first.get(),int(second.get()),r,df)
            else:res=duration(first.get(),second.get(),r,df,inclusive.get())
            outtc.set(res["timecode"]);outframe.set(str(res["frame"]));outseconds.set(res["seconds_exact"]);outapprox.set(res["seconds_decimal"]);status.set("●  CALCULATED")
            note.set(res.get("range_method","Elapsed timecode; no 24-hour wrap. Exact rational seconds shown above."))
        except (ValueError,TypeError) as e:
            status.set("●  INVALID INPUT");note.set(str(e));outtc.set("—");outframe.set("—");outseconds.set("—");outapprox.set("—")
    ent.bind("<Return>",lambda _:calc());ent2.bind("<Return>",lambda _:calc());update_rate();app.mainloop()
