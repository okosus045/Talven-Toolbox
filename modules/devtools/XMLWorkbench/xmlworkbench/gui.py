"""Native local XML tree and structural evidence viewer."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .core import inspect,pretty,read_document,save_new

BG="#131a22"; PANEL="#1b2834"; FG="#dce8f3"; ACCENT="#8fdad2"
def run():
    root=tk.Tk(); root.title("XMLWorkbench — Local XML review"); root.geometry("1000x700"); root.minsize(720,550); root.configure(bg=BG)
    style=ttk.Style(root); style.theme_use("clam")
    style.configure("TFrame",background=BG); style.configure("TLabel",background=BG,foreground=FG,font=("Segoe UI",10))
    style.configure("TButton",background=PANEL,foreground=FG,padding=(11,7),font=("Segoe UI",10),borderwidth=0)
    style.map("TButton",background=[("active","#31485b")])
    style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=27,borderwidth=0)
    style.configure("Treeview.Heading",background="#283c4c",foreground=FG,font=("Segoe UI",10,"bold"),padding=5)
    style.map("Treeview",background=[("selected","#355465")])
    body=ttk.Frame(root,padding=18); body.pack(fill="both",expand=True)
    tk.Label(body,text="XMLWorkbench",bg=BG,fg=FG,font=("Segoe UI",24,"bold")).pack(anchor="w")
    tk.Label(body,text="LOCAL  /  BOUNDED XML INSPECTION",bg=BG,fg=ACCENT,font=("Segoe UI",10,"bold")).pack(anchor="w",pady=(0,12))
    ttk.Label(body,text="Open a UTF-8 XML document; view structure, duplicate ID evidence and safe pretty-copy options.").pack(anchor="w")
    toolbar=ttk.Frame(body); toolbar.pack(fill="x",pady=12)
    status=tk.StringVar(value="Select an XML document")
    tk.Label(body,textvariable=status,bg=BG,fg=ACCENT,font=("Segoe UI",12,"bold")).pack(anchor="w",pady=(0,9))
    split=ttk.Panedwindow(body,orient="horizontal"); split.pack(fill="both",expand=True)
    left=ttk.Frame(split); right=ttk.Frame(split); split.add(left,weight=3); split.add(right,weight=2)
    tree=ttk.Treeview(left,columns=("line","attrs"),show="tree headings")
    tree.heading("#0",text="Element (local display)"); tree.column("#0",width=270,minwidth=150)
    tree.heading("line",text="Line"); tree.column("line",width=60,stretch=False)
    tree.heading("attrs",text="Attributes"); tree.column("attrs",width=75,stretch=False)
    tree.pack(side="left",fill="both",expand=True)
    sb=ttk.Scrollbar(left,command=tree.yview); sb.pack(side="right",fill="y"); tree.configure(yscrollcommand=sb.set)
    ttk.Label(right,text="Structural evidence (no ID values)").pack(anchor="w",pady=(0,4))
    evidence=tk.Text(right,bg=PANEL,fg=FG,relief="flat",wrap="word",height=14,padx=10,pady=10,state="disabled")
    evidence.pack(fill="both",expand=True)
    detail=tk.StringVar(value="Select a node for line/attribute metadata.")
    tk.Label(body,textvariable=detail,bg=BG,fg=FG,wraplength=650,justify="left").pack(anchor="w",pady=(9,4))
    ttk.Label(body,text="No DTD, external resources, schema fetching or XPath execution. Pretty output may alter whitespace.").pack(anchor="w")
    data=None; result=None; q=queue.Queue(); generation=0
    def clear():
        nonlocal data,result
        data=None; result=None; tree.delete(*tree.get_children())
        evidence.configure(state="normal"); evidence.delete("1.0","end"); evidence.configure(state="disabled")
        copybtn.state(["disabled"]); prettybtn.state(["disabled"])
    def load():
        nonlocal generation
        path=filedialog.askopenfilename(title="Open local XML",filetypes=[("XML documents","*.xml"),("All files","*.*")])
        if not path:return
        clear(); generation+=1; tag=generation; status.set("Inspecting XML…"); openbtn.state(["disabled"])
        def worker():
            try:
                raw=read_document(path); q.put((tag,raw,inspect(raw),None))
            except ValueError as exc:q.put((tag,None,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def fill(nodes,index=0):
        # Chunk native insertion to keep the event loop responsive for large trees.
        if result is None or nodes is not result.nodes:return
        end=min(index+250,len(nodes))
        for node in nodes[index:end]:
            name=node.name if len(node.name)<=170 else node.name[:169]+"…"
            tree.insert("" if node.parent is None else str(node.parent),"end",iid=str(node.number),text=name,values=(node.line,node.attribute_count),open=node.parent is None)
        if end<len(nodes):root.after(1,lambda:fill(nodes,end))
    def poll():
        nonlocal data,result
        try:
            while True:
                tag,raw,inspection,error=q.get_nowait()
                if tag!=generation:continue
                openbtn.state(["!disabled"])
                if error:status.set("Rejected / malformed");detail.set(error);continue
                data=raw;result=inspection;r=result.report
                status.set(f"{r['element_count']} elements • depth {r['max_depth']} • {r['attribute_count']} attributes • {r['duplicate_id_groups']} duplicate ID groups")
                evidence.configure(state="normal"); evidence.insert("end",json.dumps(r,ensure_ascii=True,indent=2));evidence.configure(state="disabled")
                detail.set("Select a node for its source line and attribute count.")
                copybtn.state(["!disabled"]);prettybtn.state(["!disabled"]);fill(result.nodes)
        except queue.Empty:pass
        root.after(100,poll)
    def selection(_=None):
        if result and tree.selection():
            node=result.nodes[int(tree.selection()[0])]
            detail.set(f"Node #{node.number+1} • source line {node.line} • {node.attribute_count} attributes (values hidden)")
    def copy_report():
        if result:
            root.clipboard_clear();root.clipboard_append(json.dumps(result.report,ensure_ascii=True,indent=2))
    def export():
        if result is None:return
        if not messagebox.askyesno("Pretty XML copy","Formatting can alter significant whitespace and mixed content. Create a separate pretty copy?"):return
        path=filedialog.asksaveasfilename(title="Save new XML copy",defaultextension=".xml",filetypes=[("XML","*.xml")])
        if not path:return
        if not path.lower().endswith(".xml"):messagebox.showwarning("XMLWorkbench","Choose a .xml filename");return
        try:save_new(path,pretty(data))
        except ValueError as exc:messagebox.showwarning("XMLWorkbench",str(exc));return
        messagebox.showinfo("XMLWorkbench","Saved new copy. Original unchanged.")
    openbtn=ttk.Button(toolbar,text="Open XML…",command=load);openbtn.pack(side="left")
    prettybtn=ttk.Button(toolbar,text="Pretty copy…",command=export);prettybtn.pack(side="right");prettybtn.state(["disabled"])
    copybtn=ttk.Button(toolbar,text="Copy metadata",command=copy_report);copybtn.pack(side="right",padx=6);copybtn.state(["disabled"])
    tree.bind("<<TreeviewSelect>>",selection);root.after(100,poll);root.mainloop()
