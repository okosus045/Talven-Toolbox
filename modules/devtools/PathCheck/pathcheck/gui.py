"""Desktop delivery-path preflight, with suggestions only."""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import audit, Report

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#161d26", "#253342", "#131b25", "#edf3f7", "#a9bacb", "#84d9d3", "#3b4e60"
WARN = "#ffd08a"
FONT = "Segoe UI"


class PathCheckWindow:
    def __init__(self, window, initial=None):
        self.window = window
        self.window.title("PathCheck")
        self.window.geometry("1120x735")
        self.window.minsize(760, 570)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.report: Report | None = None
        self.running = False
        self.rows = {}
        self.root_path = tk.StringVar(value=str(initial or ""))
        self.prefix = tk.StringVar(value="12")
        self.status = tk.StringVar(value="Select a delivery folder and an expected destination prefix length.")
        self.entry_count = tk.StringVar(value="—")
        self.issue_count = tk.StringVar(value="—")
        self.collision_count = tk.StringVar(value="—")
        self.suggestion_count = tk.StringVar(value="—")
        self.filter = tk.StringVar(value="")
        self.category = tk.StringVar(value="All findings")
        self.detail = tk.StringVar(value="Select a finding to inspect its cause and suggested basename.")

        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT, fieldbackground=FIELD,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG)
        style.configure("Card.TLabel", foreground=TEXT, background=PANEL)
        style.configure("CardMuted.TLabel", foreground=MUTED, background=PANEL)
        style.configure("TEntry", padding=8, foreground=TEXT, insertcolor=TEXT)
        style.configure("TButton", padding=(12, 9), background=LINE, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#53697b"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748396")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#b7e9e5"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#385469")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text="PathCheck", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(header, text="DELIVERY PREFLIGHT  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="Find cross-platform path hazards before sharing or archiving a folder.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 10))
        controls.pack(fill="x")
        row = ttk.Frame(controls, style="Card.TFrame")
        row.pack(fill="x")
        self.entry = ttk.Entry(row, textvariable=self.root_path)
        self.entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(row, text="Browse…", command=self.browse)
        self.browse_button.pack(side="left", padx=8)
        self.start_button = ttk.Button(row, text="Audit paths", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(row, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))
        prefix_row = ttk.Frame(controls, style="Card.TFrame")
        prefix_row.pack(fill="x", pady=(8, 0))
        ttk.Label(prefix_row, text="Destination prefix length (UTF-16 units, including trailing separator)", style="CardMuted.TLabel").pack(side="left")
        self.prefix_entry = ttk.Entry(prefix_row, width=6, textvariable=self.prefix)
        self.prefix_entry.pack(side="left", padx=8)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=12)
        for col, (title, var) in enumerate([("ENTRIES CHECKED", self.entry_count), ("FINDINGS", self.issue_count),
                                            ("COLLISION GROUPS", self.collision_count), ("SUGGESTIONS", self.suggestion_count)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=title, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=var, style="Card.TLabel", font=(FONT, 19, "bold")).pack(anchor="w")

        tools = ttk.Frame(main)
        tools.pack(fill="x", pady=(0, 8))
        ttk.Label(tools, text="Portability findings", font=(FONT, 14, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(tools, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.export_button = ttk.Button(tools, text="Export JSON", command=self.export, state="disabled")
        self.export_button.pack(side="right", padx=8)
        ttk.Entry(tools, width=19, textvariable=self.filter).pack(side="right")
        ttk.Label(tools, text="Filter", style="Muted.TLabel").pack(side="right", padx=6)
        self.kind_box = ttk.Combobox(tools, state="readonly", textvariable=self.category, values=["All findings"], width=18)
        self.kind_box.pack(side="right", padx=8)

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("path", "issue", "suggestion"), selectmode="browse")
        for key, title, width in [("path", "Relative path", 410), ("issue", "Finding", 200), ("suggestion", "Suggested basename", 260)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=85, stretch=(key != "issue"))
        sy = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        sx = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.tag_configure("collision", foreground=WARN)
        self.table.bind("<<TreeviewSelect>>", self.inspect)
        self.table.bind("<Control-c>", self.copy_path)

        detail_frame = ttk.Frame(main, style="Card.TFrame", padding=(12, 8))
        detail_frame.pack(fill="x", pady=(10, 4))
        label = ttk.Label(detail_frame, textvariable=self.detail, style="CardMuted.TLabel", wraplength=950)
        label.pack(fill="x")
        detail_frame.bind("<Configure>", lambda e: label.configure(wraplength=max(200, e.width - 30)))
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(4, 0))
        for var in (self.filter, self.category):
            var.trace_add("write", lambda *_: self.render_rows())
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)

    def browse(self):
        chosen = filedialog.askdirectory(parent=self.window)
        if chosen:
            self.root_path.set(chosen)

    def start(self):
        if self.running:
            return
        path = self.root_path.get().strip()
        try:
            prefix = int(self.prefix.get())
            if not path or not 0 <= prefix <= 259:
                raise ValueError()
        except ValueError:
            messagebox.showwarning("PathCheck", "Choose a folder and a prefix length from 0 to 259.", parent=self.window)
            return
        self.report = None
        self.render_rows()
        self.running = True
        self.stop.clear()
        for widget in (self.entry, self.prefix_entry, self.browse_button, self.start_button, self.export_button):
            widget.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.start(14)
        self.status.set("Auditing directory metadata without opening files…")
        self.detail.set("Looking for path hazards…")

        def worker():
            try:
                report = audit(Path(path), prefix_units=prefix, cancelled=self.stop.is_set,
                               progress=lambda value: self.queue.put(("progress", value)))
                self.queue.put(("done", report))
            except Exception as error:
                self.queue.put(("error", error))
        Thread(target=worker, daemon=True).start()
        self.window.after(80, self.poll)

    def cancel(self):
        if self.running:
            self.stop.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Stopping…")

    def poll(self):
        while True:
            try:
                event, value = self.queue.get_nowait()
            except Empty:
                break
            if event == "progress":
                self.status.set(f"Inspected {value:,} entries…")
                continue
            self.running = False
            self.progress.stop()
            for widget in (self.entry, self.prefix_entry, self.browse_button, self.start_button):
                widget.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            if event == "error":
                self.status.set(str(value))
                self.detail.set(str(value))
            else:
                self.report = value
                self.entry_count.set(str(value.entries))
                self.issue_count.set(str(len(value.findings)))
                self.collision_count.set(str(value.collisions))
                self.suggestion_count.set(str(len({row.path for row in value.findings if row.suggested_name})))
                self.kind_box.configure(values=["All findings"] + sorted({row.kind for row in value.findings}))
                self.category.set("All findings")
                self.render_rows()
                self.export_button.configure(state="normal")
                partial = "Partial results · " if value.truncated or value.cancelled else ""
                self.status.set(f"{partial}{value.files:,} files · {value.directories:,} directories · {value.excluded:,} unchecked/excluded. No names changed.")
                self.detail.set("Select a finding. Suggested basenames are not a rename plan; review the destination.")
            return
        if self.running:
            self.window.after(80, self.poll)

    def render_rows(self):
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        self.rows.clear()
        if self.report is None:
            return
        query = self.filter.get().strip().casefold()
        category = self.category.get()
        for finding in self.report.findings:
            if query not in (finding.path + " " + finding.kind).casefold():
                continue
            if category != "All findings" and category != finding.kind:
                continue
            row = self.table.insert("", "end", values=(finding.path, finding.kind, finding.suggested_name or "—"), 
                                    tags=("collision",) if "COLLISION" in finding.kind else ())
            self.rows[row] = finding
            if len(self.rows) >= 3000:
                break

    def inspect(self, _event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.rows:
            return
        finding = self.rows[selection[0]]
        text = f"{finding.path}\n{finding.message}\nSuggested basename: {finding.suggested_name or 'No automatic proposal'}"
        if finding.related:
            text += "\nConflicts: " + ", ".join(finding.related[:4])
            if len(finding.related) > 4:
                text += " … (see JSON report)"
        self.detail.set(text)

    def copy_path(self, _event=None):
        selection = self.table.selection()
        if selection and selection[0] in self.rows:
            finding = self.rows[selection[0]]
            self.window.clipboard_clear()
            self.window.clipboard_append(finding.path)

    def export(self):
        if self.report is None:
            return
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json", filetypes=[("JSON report", "*.json")])
        if path:
            try:
                with Path(path).open("x", encoding="utf-8") as output:
                    json.dump(self.report.as_dict(), output, ensure_ascii=True, indent=2)
                self.status.set("Report exported. No files moved or renamed.")
            except OSError as error:
                messagebox.showerror("PathCheck", str(error), parent=self.window)

    def close(self):
        self.stop.set()
        self.window.destroy()


def run(initial=None):
    root = tk.Tk()
    PathCheckWindow(root, initial)
    root.mainloop()
