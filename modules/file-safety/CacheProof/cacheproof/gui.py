"""Desktop cache audit tool, with explicit scope and read-only worker."""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import inventory, human_size, Inventory

BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#101b22", "#1a2a33", "#0c171e", "#eef6f8", "#a0b7bc", "#69dbc2", "#2d4650"
WARN = "#ffd08a"
FONT = "Segoe UI"


class CacheProofWindow:
    def __init__(self, window, initial=None):
        self.window = window
        self.window.title("CacheProof")
        self.window.geometry("1120x735")
        self.window.minsize(770, 580)
        self.window.configure(bg=BG)
        self.queue = SimpleQueue()
        self.stop = Event()
        self.report: Inventory | None = None
        self.running = False
        self.rows = {}
        self.root_path = tk.StringVar(value=str(initial or ""))
        self.status = tk.StringVar(value="Select a project or workspace to inventory.")
        self.total_size = tk.StringVar(value="—")
        self.total_count = tk.StringVar(value="—")
        self.strong_count = tk.StringVar(value="—")
        self.filter = tk.StringVar(value="")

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
        style.map("TButton", background=[("active", "#42606a"), ("disabled", PANEL)],
                  foreground=[("disabled", "#748d96")])
        style.configure("Primary.TButton", background=ACCENT, foreground="#10232b", font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#9be9d8"), ("disabled", LINE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                        bordercolor=LINE, rowheight=31, font=(FONT, 10))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, padding=(8, 8),
                        font=(FONT, 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#28535a")])
        style.configure("Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT, bordercolor=LINE)

        main = ttk.Frame(window, padding=(22, 18))
        main.pack(fill="both", expand=True)
        heading = ttk.Frame(main)
        heading.pack(fill="x")
        ttk.Label(heading, text="CacheProof", font=(FONT, 25, "bold")).pack(side="left")
        ttk.Label(heading, text="STORAGE EVIDENCE  /  0.1", style="Muted.TLabel", font=(FONT, 9, "bold")).pack(side="right", pady=(9, 0))
        ttk.Label(main, text="See the size and evidence behind build-cache candidates.",
                  style="Muted.TLabel", font=(FONT, 11)).pack(anchor="w", pady=(0, 15))

        controls = ttk.Frame(main, style="Card.TFrame", padding=(12, 11))
        controls.pack(fill="x")
        self.entry = ttk.Entry(controls, textvariable=self.root_path)
        self.entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(controls, text="Browse…", command=self.browse)
        self.browse_button.pack(side="left", padx=8)
        self.start_button = ttk.Button(controls, text="Inventory", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(controls, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=12)
        for col, (label, variable) in enumerate([("LOGICAL SIZE", self.total_size), ("CANDIDATES", self.total_count),
                                                 ("MANIFEST + LOCK", self.strong_count)]):
            card = ttk.Frame(cards, style="Card.TFrame", padding=(14, 8))
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
            cards.columnconfigure(col, weight=1)
            ttk.Label(card, text=label, style="CardMuted.TLabel", font=(FONT, 9, "bold")).pack(anchor="w")
            ttk.Label(card, textvariable=variable, style="Card.TLabel", font=(FONT, 19, "bold")).pack(anchor="w")

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=(0, 8))
        ttk.Label(actions, text="Cache candidates", font=(FONT, 14, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=90)
        self.progress.pack(side="right")
        self.export_button = ttk.Button(actions, text="Export JSON", command=self.export, state="disabled")
        self.export_button.pack(side="right", padx=8)
        ttk.Entry(actions, width=19, textvariable=self.filter).pack(side="right")
        ttk.Label(actions, text="Filter", style="Muted.TLabel").pack(side="right", padx=6)

        panes = ttk.Panedwindow(main, orient="vertical")
        panes.pack(fill="both", expand=True)
        table_frame = ttk.Frame(panes)
        panes.add(table_frame, weight=3)
        self.table = ttk.Treeview(table_frame, show="headings", columns=("path", "size", "evidence", "kind"), selectmode="browse")
        for key, caption, width in [("path", "Folder", 390), ("size", "Logical size", 115),
                                    ("evidence", "Evidence", 145), ("kind", "Category", 190)]:
            self.table.heading(key, text=caption)
            self.table.column(key, width=width, minwidth=85, stretch=(key == "path"))
        scroll_y = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        scroll_x = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.tag_configure("strong", foreground=ACCENT)
        self.table.tag_configure("name", foreground=WARN)
        self.table.bind("<<TreeviewSelect>>", self.inspect)
        self.table.bind("<Control-c>", self.copy_path)

        detail_frame = ttk.Frame(panes, style="Card.TFrame")
        panes.add(detail_frame, weight=2)
        self.detail = tk.Text(detail_frame, background=FIELD, foreground=TEXT, font=(FONT, 10),
                              borderwidth=0, highlightthickness=0, wrap="word", padx=12, pady=10,
                              spacing3=3, height=8)
        self.detail.tag_configure("heading", foreground=ACCENT, font=(FONT, 11, "bold"), spacing1=5)
        self.detail.tag_configure("warn", foreground=WARN)
        s = ttk.Scrollbar(detail_frame, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=s.set)
        s.pack(side="right", fill="y")
        self.detail.pack(fill="both", expand=True)
        self.write([("", "Select a candidate to see local evidence and regeneration prerequisites.")])
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", wraplength=950).pack(anchor="w", pady=(8, 0))
        self.filter.trace_add("write", lambda *_: self.render_rows())
        window.bind("<Escape>", lambda _: self.cancel())
        window.protocol("WM_DELETE_WINDOW", self.close)
        if initial:
            window.after(50, self.start)

    def write(self, rows):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for tag, text in rows:
            self.detail.insert("end", text + "\n", tag)
        self.detail.configure(state="disabled")

    def browse(self):
        chosen = filedialog.askdirectory(parent=self.window)
        if chosen:
            self.root_path.set(chosen)

    def start(self):
        root = self.root_path.get().strip()
        if not root or self.running:
            return
        self.running = True
        self.stop.clear()
        self.report = None
        self.render_rows()
        self.write([("", "Collecting evidence and logical sizes…")])
        self.total_size.set("—")
        self.total_count.set("—")
        self.strong_count.set("—")
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.export_button.configure(state="disabled")
        self.entry.configure(state="disabled")
        self.browse_button.configure(state="disabled")
        self.progress.start(14)
        self.status.set("Inspecting selected workspace metadata…")

        def worker():
            try:
                result = inventory(Path(root), cancelled=self.stop.is_set,
                                   progress=lambda value: self.queue.put(("progress", value)))
                self.queue.put(("done", result))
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
            self.start_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            self.entry.configure(state="normal")
            self.browse_button.configure(state="normal")
            if event == "error":
                self.status.set(str(value))
                self.write([("warn", str(value))])
            else:
                self.report = value
                self.total_size.set(human_size(sum(c.size_bytes for c in value.candidates)))
                self.total_count.set(str(len(value.candidates)))
                self.strong_count.set(str(sum(c.evidence == "MANIFEST + LOCK" for c in value.candidates)))
                self.render_rows()
                self.export_button.configure(state="normal")
                partial = "Partial results · " if value.truncated or value.cancelled else ""
                self.status.set(f"{partial}{value.visited:,} visits · {value.skipped:,} excluded/unreadable · "
                                "Regeneration and downloadability unverified.")
                self.write([("", "Select a candidate to see local evidence and regeneration prerequisites."),
                            ("warn", "No automatic deletion. Logical size does not promise that amount of freed disk space.")])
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
        query = self.filter.get().casefold().strip()
        selected = [c for c in self.report.candidates if not query or query in
                    (c.path + " " + c.kind + " " + c.evidence).casefold()]
        for candidate in selected[:3000]:
            try:
                display = str(Path(candidate.path).relative_to(self.report.root))
            except ValueError:
                display = candidate.path
            tag = "strong" if candidate.evidence == "MANIFEST + LOCK" else "name" if candidate.evidence == "NAME ONLY" else ""
            row = self.table.insert("", "end", values=(display, human_size(candidate.size_bytes) + ("" if candidate.complete else " +"), candidate.evidence, candidate.kind), tags=(tag,))
            self.rows[row] = candidate

    def inspect(self, _event=None):
        selection = self.table.selection()
        if not selection or selection[0] not in self.rows:
            return
        c = self.rows[selection[0]]
        lines = [("heading", c.path), ("", f"{c.file_count:,} files · {human_size(c.size_bytes)} logical size"),
                 ("", f"Evidence: {c.evidence}"), ("warn", c.regeneration), ("warn", c.downloadable)]
        if c.manifest_paths:
            lines.append(("heading", "Nearby local metadata"))
            lines.extend(("", "• " + p) for p in c.manifest_paths)
        lines.append(("heading", "Regeneration prerequisites"))
        lines.extend(("", "• " + p) for p in c.prerequisites)
        lines.extend(("warn", warning) for warning in c.warnings)
        self.write(lines)

    def copy_path(self, _event=None):
        selection = self.table.selection()
        if selection and selection[0] in self.rows:
            self.window.clipboard_clear()
            self.window.clipboard_append(self.rows[selection[0]].path)

    def export(self):
        if self.report is None:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json",
                                              filetypes=[("JSON report", "*.json")])
        if chosen:
            try:
                Path(chosen).write_text(json.dumps(self.report.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
                self.status.set("JSON inventory exported.")
            except OSError as error:
                messagebox.showerror("CacheProof", str(error), parent=self.window)

    def close(self):
        self.stop.set()
        self.window.destroy()


def run(initial=None):
    root = tk.Tk()
    CacheProofWindow(root, initial)
    root.mainloop()
